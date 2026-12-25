"""Stage 4 Athlete Evolution, Performance Intelligence & Digital Twin service layer."""
from datetime import datetime, timedelta, timezone
import uuid
from fastapi import HTTPException
from app.api.deps import CurrentUser
from app.evolution import ai_insights, analytics_engine as engine
from app.repositories import evolution_repository as repo
from app.services import access_control, auth_service, profile_service
from app.schemas.evolution import (
    AIInsightRequest,
    DevelopmentNoteCreate,
    DigitalTwinRecalculateRequest,
    ForecastGenerateRequest,
    GoalCreate,
    GoalUpdate,
    RecoveryObservationCreate,
    ReportGenerateRequest,
)

RANGE_TO_DAYS = {"7d": 7, "30d": 30, "90d": 90, "6m": 180, "1y": 365, "all": 3650}


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _clean(doc: dict | None) -> dict | None:
    if not doc:
        return None
    out = {k: v for k, v in doc.items() if k != "_id"}
    for k, v in list(out.items()):
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
    return out


async def _resolve_target(user: CurrentUser, athlete_id: str | None) -> str:
    if athlete_id and athlete_id != user.id:
        await access_control.require_coach_athlete_access(user, athlete_id)
        return athlete_id
    return user.id


async def _load_athlete_bundle(athlete_id: str) -> dict:
    d = repo.db()
    profile = await profile_service.get_athlete_profile(athlete_id)
    plans = await d.training_plans.find({"athlete_id": athlete_id, "status": "active"}).to_list(5)
    sessions = await d.training_sessions.find({"athlete_id": athlete_id}).to_list(1000)
    sets = await d.training_session_sets.find({"athlete_id": athlete_id}).to_list(2000)
    prs = await d.personal_records.find({"athlete_id": athlete_id}).to_list(500)
    assessments = await d.assessments.find({"athlete_id": athlete_id}).to_list(200)
    recovery_obs = await d.recovery_observations.find({"athlete_id": athlete_id}).to_list(500)
    goals = await d.athlete_goals.find({"athlete_id": athlete_id}).to_list(200)
    return {
        "profile": profile,
        "active_plan": _clean(plans[0]) if plans else None,
        "sessions": [_clean(s) for s in sessions],
        "sets": [_clean(s) for s in sets],
        "prs": [_clean(p) for p in prs],
        "assessments": [_clean(a) for a in assessments],
        "recovery_obs": [_clean(r) for r in recovery_obs],
        "goals": [_clean(g) for g in goals],
    }


def _compute_streak(completed_sessions: list[dict]) -> int:
    dates = sorted({str(s.get("completed_at") or "")[:10] for s in completed_sessions if s.get("completed_at")}, reverse=True)
    if not dates:
        return 0
    streak = 0
    cur = _now().date()
    for ds in dates:
        try:
            d = datetime.fromisoformat(ds).date()
        except ValueError:
            continue
        if (cur - d).days <= 1:
            streak += 1
            cur = d
        else:
            break
    return streak


# =========================================================================
# DIGITAL TWIN & VERSIONED SNAPSHOTS
# =========================================================================

async def _emit_notification(athlete_id: str, ntype: str, title: str, message: str, dedupe_key: str) -> None:
    d = repo.db()
    existing = await d.athlete_notifications.find_one({"athlete_id": athlete_id, "dedupe_key": dedupe_key})
    if existing:
        return
    await d.athlete_notifications.insert_one({
        "notification_id": f"notif-{uuid.uuid4().hex[:10]}",
        "athlete_id": athlete_id,
        "type": ntype,
        "title": title,
        "message": message,
        "dedupe_key": dedupe_key,
        "read": False,
        "created_at": _now_iso(),
    })


async def _sync_milestones(athlete_id: str, bundle: dict) -> list[dict]:
    d = repo.db()
    completed = [s for s in bundle["sessions"] if s.get("status") == "completed"]
    goals_done = sum(1 for g in bundle["goals"] if g.get("status") == "completed")
    candidates = engine.detect_milestones(
        athlete_id=athlete_id,
        completed_sessions=len(completed),
        prs_count=len(bundle["prs"]),
        streak_days=_compute_streak(completed),
        goals_completed=goals_done,
        assessments_count=len(bundle["assessments"]),
    )
    newly_added = []
    for m in candidates:
        existing = await d.athlete_milestones.find_one({"athlete_id": athlete_id, "milestone_key": m["milestone_key"]})
        if not existing:
            await d.athlete_milestones.insert_one(m)
            newly_added.append(m)
            await _emit_notification(
                athlete_id, "milestone", m["title"], m["description"], f"milestone:{m['milestone_key']}"
            )
    return newly_added


async def recalculate_digital_twin(user: CurrentUser, req: DigitalTwinRecalculateRequest, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    d = repo.db()

    # Idempotent event check
    if req.idempotency_key:
        ev = await d.digital_twin_events.find_one({"athlete_id": target_id, "idempotency_key": req.idempotency_key})
        if ev:
            cur = await d.digital_twins.find_one({"athlete_id": target_id})
            return {"idempotent_replay": True, "digital_twin": _clean(cur)}

    bundle = await _load_athlete_bundle(target_id)
    state = engine.build_digital_twin_state(
        athlete_id=target_id,
        profile=bundle["profile"],
        active_plan=bundle["active_plan"],
        sessions=bundle["sessions"],
        sets=bundle["sets"],
        prs=bundle["prs"],
        assessments=bundle["assessments"],
        recovery_obs=bundle["recovery_obs"],
    )

    existing = await d.digital_twins.find_one({"athlete_id": target_id})
    prev_version = int((existing or {}).get("version_number") or 0)
    prev_score = (existing or {}).get("overall_performance_score")
    prev_snap_id = (existing or {}).get("latest_snapshot_id")

    meaningful_change = (
        existing is None
        or req.force_snapshot
        or prev_score != state["overall_performance_score"]
        or (existing.get("observations_counts") != state["observations_counts"])
    )

    ts = _now_iso()
    version_number = prev_version + 1 if meaningful_change else prev_version
    snap_id = prev_snap_id
    change_summary = (
        "Initial Digital Twin snapshot created." if existing is None
        else f"Updated from event '{req.event_type}'; score {prev_score} -> {state['overall_performance_score']}."
    )

    if meaningful_change:
        snap_id = f"dts-{uuid.uuid4().hex[:10]}"
        snap = {
            "snapshot_id": snap_id,
            "athlete_id": target_id,
            "version_number": version_number,
            "previous_snapshot_id": prev_snap_id,
            "change_summary": change_summary,
            "overall_performance_score": state["overall_performance_score"],
            "confidence": state["confidence"],
            "data_sources": state["data_sources"],
            "dimensions": state["dimensions"],
            "observations_counts": state["observations_counts"],
            "created_at": ts,
        }
        await d.digital_twin_snapshots.insert_one(snap)
        if prev_version > 0:
            await _emit_notification(
                target_id, "digital_twin_updated", "Digital Twin Updated",
                change_summary, f"twin:v{version_number}",
            )

    twin_doc = {
        **state,
        "version_number": version_number,
        "latest_snapshot_id": snap_id,
        "change_summary": change_summary,
    }
    if existing:
        await d.digital_twins.update_one({"athlete_id": target_id}, {"$set": twin_doc})
    else:
        await d.digital_twins.insert_one(twin_doc)

    # Record update event
    await d.digital_twin_events.insert_one({
        "event_id": f"dte-{uuid.uuid4().hex[:10]}",
        "athlete_id": target_id,
        "event_type": req.event_type,
        "idempotency_key": req.idempotency_key,
        "snapshot_created": meaningful_change,
        "version_number": version_number,
        "created_at": ts,
    })

    new_milestones = await _sync_milestones(target_id, bundle)
    return {
        "idempotent_replay": False,
        "snapshot_created": meaningful_change,
        "new_milestones": [_clean(m) for m in new_milestones],
        "digital_twin": _clean(twin_doc),
    }


async def get_digital_twin(user: CurrentUser, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    doc = await repo.db().digital_twins.find_one({"athlete_id": target_id})
    if not doc:
        res = await recalculate_digital_twin(user, DigitalTwinRecalculateRequest(event_type="auto_init"), athlete_id=target_id)
        return res["digital_twin"]
    return _clean(doc)


async def list_snapshots(user: CurrentUser, athlete_id: str | None = None, page: int = 1, page_size: int = 20) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().digital_twin_snapshots.find({"athlete_id": target_id}).to_list(200)
    rows.sort(key=lambda r: int(r.get("version_number") or 0), reverse=True)
    total = len(rows)
    start = (max(1, page) - 1) * page_size
    return {"items": [_clean(r) for r in rows[start : start + page_size]], "total": total, "page": page, "page_size": page_size}


async def compare_snapshots(user: CurrentUser, from_version: int | None = None, to_version: int | None = None, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().digital_twin_snapshots.find({"athlete_id": target_id}).to_list(200)
    rows.sort(key=lambda r: int(r.get("version_number") or 0))
    if len(rows) < 2:
        return {"status": "insufficient_data", "message": "At least 2 snapshots are required for comparison.", "snapshots_count": len(rows)}
    s1 = next((r for r in rows if r.get("version_number") == from_version), rows[-2]) if from_version else rows[-2]
    s2 = next((r for r in rows if r.get("version_number") == to_version), rows[-1]) if to_version else rows[-1]

    def _diff(a, b):
        if a is None or b is None:
            return None
        return round(float(b) - float(a), 2)

    return {
        "status": "ok",
        "from_version": s1["version_number"],
        "to_version": s2["version_number"],
        "from_created_at": s1.get("created_at"),
        "to_created_at": s2.get("created_at"),
        "overall_score_delta": _diff(s1.get("overall_performance_score"), s2.get("overall_performance_score")),
        "weekly_volume_delta_kg": _diff(
            ((s1.get("dimensions") or {}).get("training_behavior") or {}).get("weekly_volume_kg_30d"),
            ((s2.get("dimensions") or {}).get("training_behavior") or {}).get("weekly_volume_kg_30d"),
        ),
        "consistency_delta": _diff(
            ((s1.get("dimensions") or {}).get("training_behavior") or {}).get("consistency_score"),
            ((s2.get("dimensions") or {}).get("training_behavior") or {}).get("consistency_score"),
        ),
        "readiness_delta": _diff(
            ((s1.get("dimensions") or {}).get("recovery") or {}).get("readiness_score_0_100"),
            ((s2.get("dimensions") or {}).get("recovery") or {}).get("readiness_score_0_100"),
        ),
    }


async def restore_snapshot(user: CurrentUser, snapshot_id: str) -> dict:
    if user.role != "admin":
        raise HTTPException(403, "Only administrators can restore historical Digital Twin snapshots")
    d = repo.db()
    snap = await d.digital_twin_snapshots.find_one({"snapshot_id": snapshot_id})
    if not snap:
        raise HTTPException(404, "Snapshot not found")
    aid = snap["athlete_id"]
    ts = _now_iso()
    cur = await d.digital_twins.find_one({"athlete_id": aid})
    next_ver = int((cur or {}).get("version_number") or 0) + 1
    new_snap_id = f"dts-{uuid.uuid4().hex[:10]}"
    restored = {
        **{k: v for k, v in snap.items() if k not in ("_id", "snapshot_id", "version_number", "created_at")},
        "snapshot_id": new_snap_id,
        "version_number": next_ver,
        "previous_snapshot_id": (cur or {}).get("latest_snapshot_id"),
        "change_summary": f"Admin restored from snapshot v{snap['version_number']}",
        "created_at": ts,
    }
    await d.digital_twin_snapshots.insert_one(restored)
    await d.digital_twins.update_one(
        {"athlete_id": aid},
        {"$set": {**restored, "latest_snapshot_id": new_snap_id, "updated_at": ts}},
        upsert=True,
    )
    await auth_service.log_audit("evolution.snapshot_restored", user_id=user.id, details={"athlete_id": aid, "restored_from": snapshot_id, "new_version": next_ver})
    return _clean(restored)


# =========================================================================
# BASELINES
# =========================================================================

async def recalculate_baselines(user: CurrentUser, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    bundle = await _load_athlete_bundle(target_id)
    items = engine.compute_baselines(target_id, bundle["sessions"], bundle["sets"])
    d = repo.db()
    for b in items:
        key = {
            "athlete_id": target_id,
            "category": b["category"],
            "metric_name": b["metric_name"],
            "baseline_type": b["baseline_type"],
        }
        existing = await d.athlete_baselines.find_one(key)
        if existing:
            # Preserve original initial baseline!
            if b["baseline_type"] == "initial":
                continue
            await d.athlete_baselines.update_one(key, {"$set": b})
        else:
            await d.athlete_baselines.insert_one(b)
    return {"items": items, "count": len(items)}


async def get_baselines(user: CurrentUser, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().athlete_baselines.find({"athlete_id": target_id}).to_list(300)
    if not rows:
        return await recalculate_baselines(user, athlete_id=target_id)
    return {"items": [_clean(r) for r in rows], "count": len(rows)}


# =========================================================================
# EVOLUTION OVERVIEW, TRENDS, INTELLIGENCE & PERIOD COMPARISON
# =========================================================================

async def get_overview(user: CurrentUser, range_key: str = "30d", athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    days = RANGE_TO_DAYS.get(range_key, 30)
    bundle = await _load_athlete_bundle(target_id)
    twin = await get_digital_twin(user, athlete_id=target_id)
    cutoff = (_now() - timedelta(days=days)).isoformat()
    completed = [s for s in bundle["sessions"] if s.get("status") == "completed"]
    in_range = [s for s in completed if str(s.get("completed_at") or "") >= cutoff]
    total_vol = round(sum(float((s.get("summary") or {}).get("total_volume_kg") or 0) for s in in_range), 2)
    milestones = await repo.db().athlete_milestones.find({"athlete_id": target_id}).to_list(100)
    milestones.sort(key=lambda m: str(m.get("achieved_at") or ""), reverse=True)
    intel = engine.detect_intelligence(target_id, bundle["sessions"], bundle["sets"], bundle["recovery_obs"])
    return {
        "range": range_key,
        "period_days": days,
        "overall_performance_score": twin.get("overall_performance_score"),
        "confidence": twin.get("confidence"),
        "completed_sessions": len(in_range),
        "total_volume_kg": total_vol,
        "streak_days": _compute_streak(completed),
        "dimensions": twin.get("dimensions"),
        "milestones": [_clean(m) for m in milestones[:10]],
        "highlights": intel["strengths"],
        "attention": intel["weaknesses"],
        "digital_twin_version": twin.get("version_number"),
    }


async def get_trends(user: CurrentUser, range_key: str = "90d", athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    days = RANGE_TO_DAYS.get(range_key, 90)
    cutoff = (_now() - timedelta(days=days)).isoformat()
    sessions = await repo.db().training_sessions.find({"athlete_id": target_id, "status": "completed"}).to_list(1000)
    in_range = [s for s in sessions if str(s.get("completed_at") or "") >= cutoff]
    by_week: dict[str, dict] = {}
    for s in in_range:
        ds = str(s.get("completed_at") or "")
        try:
            dt = datetime.fromisoformat(ds.replace("Z", "+00:00"))
        except ValueError:
            continue
        iso = dt.isocalendar()
        wk = f"{iso[0]}-W{iso[1]:02d}"
        cur = by_week.setdefault(wk, {"week": wk, "volume_kg": 0.0, "sessions": 0, "duration_minutes": 0.0})
        summary = s.get("summary") or {}
        cur["volume_kg"] = round(cur["volume_kg"] + float(summary.get("total_volume_kg") or 0), 2)
        cur["sessions"] += 1
        cur["duration_minutes"] = round(cur["duration_minutes"] + float(summary.get("duration_seconds") or 0) / 60.0, 1)
    return {"range": range_key, "points": sorted(by_week.values(), key=lambda x: x["week"])}


async def get_intelligence(user: CurrentUser, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    bundle = await _load_athlete_bundle(target_id)
    return engine.detect_intelligence(target_id, bundle["sessions"], bundle["sets"], bundle["recovery_obs"])


async def compare_periods(user: CurrentUser, days: int = 30, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    now = _now()
    cur_start = (now - timedelta(days=days)).isoformat()
    prev_start = (now - timedelta(days=days * 2)).isoformat()
    sessions = await repo.db().training_sessions.find({"athlete_id": target_id, "status": "completed"}).to_list(1000)
    cur_s = [s for s in sessions if str(s.get("completed_at") or "") >= cur_start]
    prev_s = [s for s in sessions if prev_start <= str(s.get("completed_at") or "") < cur_start]

    def _agg(rows: list[dict]) -> dict:
        vol = round(sum(float((r.get("summary") or {}).get("total_volume_kg") or 0) for r in rows), 2)
        return {"sessions": len(rows), "volume_kg": vol}

    c, p = _agg(cur_s), _agg(prev_s)
    vol_diff = round(c["volume_kg"] - p["volume_kg"], 2)
    vol_pct = round((vol_diff / p["volume_kg"]) * 100.0, 1) if p["volume_kg"] > 0 else None
    return {
        "period_days": days,
        "current": c,
        "previous": p,
        "volume_delta_kg": vol_diff,
        "volume_delta_pct": vol_pct,
        "sessions_delta": c["sessions"] - p["sessions"],
        "trend": "improving" if vol_diff > 0 else ("declining" if vol_diff < 0 else "stable"),
        "confidence": "medium" if (c["sessions"] >= 3 and p["sessions"] >= 3) else "low",
    }


# =========================================================================
# FORECASTING
# =========================================================================

async def generate_forecast(user: CurrentUser, req: ForecastGenerateRequest, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    points: list[tuple[str, float]] = []
    unit = "kg"

    if req.metric_name in ("exercise_max_weight_kg", "exercise_est_1rm_kg"):
        if not req.exercise_id:
            raise HTTPException(400, "exercise_id is required for exercise-specific forecasts")
        sets = await repo.db().training_session_sets.find({"athlete_id": target_id, "exercise_id": req.exercise_id}).to_list(1000)
        by_day: dict[str, float] = {}
        for s in sets:
            if not s.get("completed") or s.get("skipped"):
                continue
            w = float(s.get("actual_weight_kg") or 0)
            reps = int(s.get("actual_reps") or 0)
            if w <= 0:
                continue
            val = round(w * (1.0 + reps / 30.0), 2) if (req.metric_name == "exercise_est_1rm_kg" and reps > 0) else w
            day = str(s.get("recorded_at") or "")[:10]
            by_day[day] = max(by_day.get(day, 0.0), val)
        points = sorted(by_day.items())
    else:
        trends = await get_trends(user, range_key="1y", athlete_id=target_id)
        if req.metric_name == "weekly_sessions":
            unit = "sessions"
            points = [(p["week"], float(p["sessions"])) for p in trends["points"]]
        else:
            points = [(p["week"], float(p["volume_kg"])) for p in trends["points"]]

    result = engine.generate_forecast(points, req.metric_name, unit, req.horizon_weeks, req.method)
    doc = {
        "forecast_id": f"fc-{uuid.uuid4().hex[:10]}",
        "athlete_id": target_id,
        "exercise_id": req.exercise_id,
        **result,
        "created_at": _now_iso(),
    }
    await repo.db().performance_forecasts.insert_one(doc)
    return _clean(doc)


async def list_forecasts(user: CurrentUser, athlete_id: str | None = None) -> list[dict]:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().performance_forecasts.find({"athlete_id": target_id}).to_list(100)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


# =========================================================================
# GOAL INTELLIGENCE
# =========================================================================

def _compute_goal_progress(goal: dict, current_val: float) -> dict:
    base = float(goal.get("baseline_value") or 0)
    target = float(goal.get("target_value") or 1)
    span = target - base
    if span == 0:
        pct = 100.0 if current_val >= target else 0.0
    else:
        pct = round(max(0.0, min(100.0, ((current_val - base) / span) * 100.0)), 1)
    status = "completed" if current_val >= target and target >= base else goal.get("status", "active")
    return {"current_value": current_val, "progress_percentage": pct, "computed_status": status}


async def create_goal(user: CurrentUser, data: GoalCreate) -> dict:
    ts = _now_iso()
    gid = f"goal-{uuid.uuid4().hex[:10]}"
    doc = {
        "goal_id": gid,
        "athlete_id": user.id,
        **data.model_dump(),
        "start_date": data.start_date or ts[:10],
        "current_value": data.baseline_value,
        "progress_percentage": 0.0,
        "status": "active",
        "progress_history": [{"date": ts[:10], "value": data.baseline_value}],
        "created_at": ts,
        "updated_at": ts,
    }
    await repo.db().athlete_goals.insert_one(doc)
    return _clean(doc)


async def list_goals(user: CurrentUser, athlete_id: str | None = None) -> list[dict]:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().athlete_goals.find({"athlete_id": target_id}).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


async def update_goal(user: CurrentUser, goal_id: str, data: GoalUpdate) -> dict:
    d = repo.db()
    goal = await d.athlete_goals.find_one({"goal_id": goal_id})
    if not goal:
        raise HTTPException(404, "Goal not found")
    if goal["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Only the athlete can modify their goal")
    updates = data.model_dump(exclude_unset=True)
    ts = _now_iso()
    if "current_value" in updates and updates["current_value"] is not None:
        calc = _compute_goal_progress(goal, float(updates["current_value"]))
        updates["progress_percentage"] = calc["progress_percentage"]
        if calc["computed_status"] == "completed" and "status" not in updates:
            updates["status"] = "completed"
            await _emit_notification(user.id, "goal_completed", f"Goal Achieved: {goal['title']}", f"Reached {updates['current_value']} {goal['unit']}.", f"goal:{goal_id}")
        hist = list(goal.get("progress_history") or [])
        hist.append({"date": ts[:10], "value": updates["current_value"]})
        updates["progress_history"] = hist[-50:]
    updates["updated_at"] = ts
    await d.athlete_goals.update_one({"goal_id": goal_id}, {"$set": updates})
    return _clean(await d.athlete_goals.find_one({"goal_id": goal_id}))


async def get_goal_progress(user: CurrentUser, goal_id: str) -> dict:
    goal = await repo.db().athlete_goals.find_one({"goal_id": goal_id})
    if not goal:
        raise HTTPException(404, "Goal not found")
    if goal["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, goal["athlete_id"])
    # Auto-pull current PR if exercise-specific strength goal
    cur_val = float(goal.get("current_value") or goal.get("baseline_value") or 0)
    if goal.get("exercise_id"):
        pr = await repo.db().personal_records.find_one({
            "athlete_id": goal["athlete_id"],
            "exercise_id": goal["exercise_id"],
            "record_type": "max_weight_kg",
        })
        if pr:
            cur_val = max(cur_val, float(pr["value"]))
    calc = _compute_goal_progress(goal, cur_val)
    return {"goal": _clean(goal), **calc}


# =========================================================================
# RECOVERY & READINESS
# =========================================================================

async def record_recovery(user: CurrentUser, data: RecoveryObservationCreate) -> dict:
    ts = _now_iso()
    oid = f"recob-{uuid.uuid4().hex[:10]}"
    doc = {
        "observation_id": oid,
        "athlete_id": user.id,
        **data.model_dump(exclude={"observed_at"}),
        "observed_at": data.observed_at or ts,
        "source": "self_reported",
        "medical_measurement": False,
        "created_at": ts,
    }
    await repo.db().recovery_observations.insert_one(doc)
    await recalculate_digital_twin(user, DigitalTwinRecalculateRequest(event_type="recovery_observation", idempotency_key=f"rec:{oid}"))
    return _clean(doc)


async def list_recovery_history(user: CurrentUser, athlete_id: str | None = None, limit: int = 30) -> list[dict]:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().recovery_observations.find({"athlete_id": target_id}).to_list(300)
    rows.sort(key=lambda r: str(r.get("observed_at") or ""), reverse=True)
    return [_clean(r) for r in rows[:limit]]


async def get_readiness(user: CurrentUser, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().recovery_observations.find({"athlete_id": target_id}).to_list(100)
    cutoff = (_now() - timedelta(days=14)).isoformat()
    recent = [r for r in rows if str(r.get("observed_at") or "") >= cutoff]
    return engine.compute_readiness(recent)


# =========================================================================
# BIOMECHANICS EVOLUTION
# =========================================================================

async def get_biomechanics_evolution(user: CurrentUser, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().assessments.find({"athlete_id": target_id}).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    model_versions = sorted({str(r.get("model_version") or "unspecified") for r in rows})
    return {
        "assessments_count": len(rows),
        "model_versions_present": model_versions,
        "version_mismatch_warning": len(model_versions) > 1,
        "medical_diagnosis": False,
        "items": [_clean(r) for r in rows[:30]],
        "limitations": [
            "Biomechanics assessments represent movement-tracking estimates, not clinical diagnoses.",
            "Assessments generated by different model versions should not be compared directly.",
        ],
    }


# =========================================================================
# AI INSIGHTS, REPORTS, NOTIFICATIONS & COACH INTELLIGENCE
# =========================================================================

async def generate_ai_insight(user: CurrentUser, req: AIInsightRequest, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    bundle = await _load_athlete_bundle(target_id)
    twin = await get_digital_twin(user, athlete_id=target_id)
    intel = engine.detect_intelligence(target_id, bundle["sessions"], bundle["sets"], bundle["recovery_obs"])
    readiness = engine.compute_readiness(bundle["recovery_obs"][-10:])
    result = await ai_insights.generate_athlete_insight(
        req.focus,
        {"digital_twin": twin, "intelligence": intel, "readiness": readiness, "goals": bundle["goals"]},
    )
    doc = {"insight_id": f"aii-{uuid.uuid4().hex[:10]}", "athlete_id": target_id, **result, "created_at": _now_iso()}
    await repo.db().performance_insights.insert_one(doc)
    return _clean(doc)


async def generate_report(user: CurrentUser, req: ReportGenerateRequest, athlete_id: str | None = None) -> dict:
    target_id = await _resolve_target(user, athlete_id)
    days_map = {"weekly": 7, "monthly": 30, "quarterly": 90, "digital_twin": 30, "goal_progress": 30, "biomechanics": 90, "consistency": 30}
    days = req.period_days or days_map.get(req.report_type, 30)
    ov = await get_overview(user, range_key="30d" if days == 30 else ("7d" if days <= 7 else "90d"), athlete_id=target_id)
    insight = await generate_ai_insight(user, AIInsightRequest(focus="monthly_report" if days >= 30 else "weekly_review", period_days=days), athlete_id=target_id)
    rid = f"rep-{uuid.uuid4().hex[:10]}"
    ts = _now_iso()
    doc = {
        "report_id": rid,
        "athlete_id": target_id,
        "report_type": req.report_type,
        "title": f"{req.report_type.replace('_', ' ').title()} Report",
        "period_days": days,
        "overview": {
            "overall_performance_score": ov["overall_performance_score"],
            "completed_sessions": ov["completed_sessions"],
            "total_volume_kg": ov["total_volume_kg"],
            "consistency_score": ((ov.get("dimensions") or {}).get("training_behavior") or {}).get("consistency_score"),
            "confidence": ov["confidence"],
        },
        "improvements": insight["positive_developments"],
        "areas_requiring_attention": insight["areas_requiring_attention"],
        "recommendations": insight["recommendations"],
        "limitations": insight["limitations"],
        "medical_diagnosis": False,
        "created_at": ts,
    }
    await repo.db().athlete_reports.insert_one(doc)
    return _clean(doc)


async def list_reports(user: CurrentUser, athlete_id: str | None = None) -> list[dict]:
    target_id = await _resolve_target(user, athlete_id)
    rows = await repo.db().athlete_reports.find({"athlete_id": target_id}).to_list(100)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


async def get_report(user: CurrentUser, report_id: str) -> dict:
    rep = await repo.db().athlete_reports.find_one({"report_id": report_id})
    if not rep:
        raise HTTPException(404, "Report not found")
    if rep["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, rep["athlete_id"])
    return _clean(rep)


async def list_notifications(user: CurrentUser) -> list[dict]:
    rows = await repo.db().athlete_notifications.find({"athlete_id": user.id}).to_list(100)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


async def mark_notification_read(user: CurrentUser, notification_id: str) -> dict:
    d = repo.db()
    n = await d.athlete_notifications.find_one({"notification_id": notification_id})
    if not n:
        raise HTTPException(404, "Notification not found")
    if n["athlete_id"] != user.id:
        raise HTTPException(403, "Not authorized")
    await d.athlete_notifications.update_one({"notification_id": notification_id}, {"$set": {"read": True}})
    return _clean(await d.athlete_notifications.find_one({"notification_id": notification_id}))


async def add_development_note(user: CurrentUser, athlete_id: str, data: DevelopmentNoteCreate) -> dict:
    await access_control.require_coach_athlete_access(user, athlete_id)
    doc = {
        "note_id": f"dnote-{uuid.uuid4().hex[:10]}",
        "athlete_id": athlete_id,
        "coach_id": user.id,
        "coach_name": user.full_name,
        "category": data.category,
        "goal_id": data.goal_id,
        "note": data.note,
        "created_at": _now_iso(),
    }
    await repo.db().coach_development_notes.insert_one(doc)
    await auth_service.log_audit("evolution.coach_note_added", user_id=user.id, details={"athlete_id": athlete_id, "note_id": doc["note_id"]})
    return _clean(doc)
