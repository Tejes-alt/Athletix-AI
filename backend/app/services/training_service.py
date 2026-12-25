"""Core Stage 3 Training Arena business logic across all 7 modules."""
from datetime import datetime, timedelta, timezone
import re
import uuid
from fastapi import HTTPException
from app.api.deps import CurrentUser
from app.repositories import training_repository as repo
from app.services import access_control, auth_service, profile_service
from app.training import adaptive_engine, plan_generator
from app.schemas.training_arena import (
    CoachNoteCreate,
    ExerciseCreate,
    ExercisePrescription,
    ExerciseUpdate,
    SessionCompleteRequest,
    SessionPatchRequest,
    SessionStartRequest,
    SetRecordRequest,
    TrainingPlanCreate,
    TrainingPlanGenerateRequest,
    TrainingPlanUpdate,
    WorkoutCreate,
    WorkoutUpdate,
)


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or f"ex-{uuid.uuid4().hex[:8]}"


def _clean(doc: dict | None) -> dict | None:
    if not doc:
        return None
    out = {k: v for k, v in doc.items() if k != "_id"}
    for k, v in list(out.items()):
        if hasattr(v, "isoformat"):
            out[k] = v.isoformat()
    return out


# =========================================================================
# MODULE A — EXERCISE LIBRARY
# =========================================================================

async def list_exercises(
    user: CurrentUser,
    q: str = "",
    category: str = "",
    muscle: str = "",
    equipment: str = "",
    difficulty: str = "",
    sport: str = "",
    goal: str = "",
    include_inactive: bool = False,
    sort_by: str = "name",
    page: int = 1,
    page_size: int = 20,
) -> dict:
    d = repo.db()
    rows = await d.exercises.find({}).to_list(1000)

    filtered = []
    q_l = q.strip().lower()
    cat_l = category.strip().lower()
    mus_l = muscle.strip().lower()
    eq_l = equipment.strip().lower()
    diff_l = difficulty.strip().lower()
    sport_l = sport.strip().lower()
    goal_l = goal.strip().lower()

    for r in rows:
        # Visibility & active filter
        if not include_inactive and not r.get("is_active", True):
            continue
        if include_inactive and user.role != "admin" and not r.get("is_active", True):
            continue
        vis = r.get("visibility", "global")
        if vis == "coach_private" and r.get("owner_id") != user.id and user.role != "admin":
            continue
        if q_l and q_l not in f"{r.get('name','')} {r.get('description','')} {' '.join(r.get('primary_muscle_groups',[]))}".lower():
            continue
        if cat_l and r.get("category", "").lower() != cat_l:
            continue
        if mus_l:
            muscles = [m.lower() for m in (r.get("primary_muscle_groups", []) + r.get("secondary_muscle_groups", []))]
            if not any(mus_l in m for m in muscles):
                continue
        if eq_l:
            eqs = [e.lower() for e in r.get("equipment", [])]
            if not any(eq_l in e for e in eqs):
                continue
        if diff_l and r.get("difficulty", "").lower() != diff_l:
            continue
        if sport_l:
            sports = [s.lower() for s in r.get("supported_sports", [])]
            if not any(sport_l in s for s in sports):
                continue
        if goal_l:
            goals = [g.lower() for g in r.get("training_goals", [])]
            if not any(goal_l in g for g in goals):
                continue
        filtered.append(_clean(r))

    reverse = sort_by.startswith("-")
    key_name = sort_by.lstrip("-") if sort_by.lstrip("-") in ("name", "difficulty", "category", "created_at") else "name"
    filtered.sort(key=lambda x: str(x.get(key_name) or "").lower(), reverse=reverse)

    total = len(filtered)
    page = max(1, page)
    page_size = max(1, min(100, page_size))
    start = (page - 1) * page_size
    items = filtered[start : start + page_size]

    return {
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": max(1, (total + page_size - 1) // page_size),
    }


async def get_exercise_detail(user: CurrentUser, exercise_id: str) -> dict:
    d = repo.db()
    ex = await d.exercises.find_one({"exercise_id": exercise_id})
    if not ex:
        raise HTTPException(404, "Exercise not found")
    if ex.get("visibility") == "coach_private" and ex.get("owner_id") != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to view this private exercise")
    out = _clean(ex)
    # Find related exercises sharing movement pattern or primary muscle group
    all_rows = await d.exercises.find({}).to_list(1000)
    prim = set(ex.get("primary_muscle_groups") or [])
    related = []
    for r in all_rows:
        if r.get("exercise_id") == exercise_id or not r.get("is_active", True):
            continue
        if r.get("visibility") == "coach_private" and r.get("owner_id") != user.id and user.role != "admin":
            continue
        if r.get("movement_pattern") == ex.get("movement_pattern") or (prim & set(r.get("primary_muscle_groups") or [])):
            related.append({
                "exercise_id": r["exercise_id"],
                "name": r["name"],
                "category": r.get("category"),
                "difficulty": r.get("difficulty"),
                "equipment": r.get("equipment", []),
            })
        if len(related) >= 5:
            break
    out["related_exercises"] = related
    return out


async def create_exercise(user: CurrentUser, data: ExerciseCreate) -> dict:
    if user.role == "athlete":
        raise HTTPException(403, "Athletes cannot create exercise catalog entries")
    visibility = data.visibility
    if user.role == "coach":
        visibility = "coach_private"
    elif user.role != "admin":
        raise HTTPException(403, "Insufficient permissions")

    d = repo.db()
    ex_id = f"ex-{uuid.uuid4().hex[:10]}"
    slug = _slugify(data.slug or data.name)
    if await d.exercises.find_one({"slug": slug}):
        slug = f"{slug}-{uuid.uuid4().hex[:4]}"
    ts = _now_iso()
    doc = {
        **data.model_dump(exclude={"slug", "visibility"}),
        "exercise_id": ex_id,
        "slug": slug,
        "visibility": visibility,
        "owner_id": user.id if visibility == "coach_private" else None,
        "is_active": True,
        "created_at": ts,
        "updated_at": ts,
    }
    await d.exercises.insert_one(doc)
    await auth_service.log_audit("training.exercise_created", user_id=user.id, details={"exercise_id": ex_id, "visibility": visibility})
    return _clean(doc)


async def update_exercise(user: CurrentUser, exercise_id: str, data: ExerciseUpdate) -> dict:
    d = repo.db()
    ex = await d.exercises.find_one({"exercise_id": exercise_id})
    if not ex:
        raise HTTPException(404, "Exercise not found")
    if ex.get("visibility") == "global" and user.role != "admin":
        raise HTTPException(403, "Only administrators can modify global exercises")
    if ex.get("visibility") == "coach_private" and ex.get("owner_id") != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to modify this exercise")
    updates = {k: v for k, v in data.model_dump(exclude_unset=True).items()}
    updates["updated_at"] = _now_iso()
    await d.exercises.update_one({"exercise_id": exercise_id}, {"$set": updates})
    await auth_service.log_audit("training.exercise_updated", user_id=user.id, details={"exercise_id": exercise_id})
    updated = await d.exercises.find_one({"exercise_id": exercise_id})
    return _clean(updated)


async def deactivate_exercise(user: CurrentUser, exercise_id: str) -> dict:
    d = repo.db()
    ex = await d.exercises.find_one({"exercise_id": exercise_id})
    if not ex:
        raise HTTPException(404, "Exercise not found")
    if ex.get("visibility") == "global" and user.role != "admin":
        raise HTTPException(403, "Only administrators can deactivate global exercises")
    if ex.get("visibility") == "coach_private" and ex.get("owner_id") != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to deactivate this exercise")
    await d.exercises.update_one({"exercise_id": exercise_id}, {"$set": {"is_active": False, "updated_at": _now_iso()}})
    await auth_service.log_audit("training.exercise_deactivated", user_id=user.id, details={"exercise_id": exercise_id})
    return {"exercise_id": exercise_id, "is_active": False}


# =========================================================================
# MODULE B — WORKOUT BUILDER
# =========================================================================

async def _validate_prescriptions(user: CurrentUser, prescriptions: list[ExercisePrescription]) -> tuple[list[dict], int]:
    d = repo.db()
    validated = []
    est_seconds = 0
    for idx, p in enumerate(prescriptions):
        ex = await d.exercises.find_one({"exercise_id": p.exercise_id})
        if not ex or not ex.get("is_active", True):
            raise HTTPException(400, f"Exercise '{p.exercise_id}' does not exist or is inactive")
        if ex.get("visibility") == "coach_private" and ex.get("owner_id") != user.id and user.role != "admin":
            raise HTTPException(403, f"Not authorized to use private exercise '{p.exercise_id}'")
        item = p.model_dump()
        item["exercise_name"] = ex.get("name", p.exercise_id)
        item["order"] = idx
        validated.append(item)
        sets = p.sets or 1
        work_s = p.duration_seconds if p.duration_seconds else (int(p.reps or 10) * 3)
        est_seconds += sets * (work_s + p.rest_seconds)
    est_minutes = max(5, min(300, int(round(est_seconds / 60))))
    return validated, est_minutes


async def list_workouts(user: CurrentUser, page: int = 1, page_size: int = 20) -> dict:
    d = repo.db()
    rows = await d.workout_templates.find({}).to_list(500)
    visible = []
    for r in rows:
        if r.get("owner_id") == user.id or user.role == "admin":
            visible.append(_clean(r))
        elif r.get("visibility") == "coach_shared" and user.role == "athlete":
            if await profile_service.is_coach_assigned(r.get("owner_id", ""), user.id):
                visible.append(_clean(r))
    visible.sort(key=lambda x: str(x.get("updated_at") or ""), reverse=True)
    total = len(visible)
    start = (max(1, page) - 1) * page_size
    return {"items": visible[start : start + page_size], "total": total, "page": page, "page_size": page_size}


async def create_workout(user: CurrentUser, data: WorkoutCreate) -> dict:
    if data.visibility == "coach_shared" and user.role not in ("coach", "admin"):
        raise HTTPException(403, "Only coaches or admins can create shared workout templates")
    validated, est_minutes = await _validate_prescriptions(user, data.exercises)
    ts = _now_iso()
    wid = f"wk-{uuid.uuid4().hex[:10]}"
    doc = {
        "workout_id": wid,
        "owner_id": user.id,
        "name": data.name,
        "description": data.description,
        "objective": data.objective,
        "sport": data.sport,
        "exercises": validated,
        "estimated_duration_minutes": data.estimated_duration_minutes or est_minutes,
        "visibility": data.visibility,
        "is_template": data.is_template,
        "created_at": ts,
        "updated_at": ts,
    }
    await repo.db().workout_templates.insert_one(doc)
    await auth_service.log_audit("training.workout_created", user_id=user.id, details={"workout_id": wid})
    return _clean(doc)


async def get_workout(user: CurrentUser, workout_id: str) -> dict:
    w = await repo.db().workout_templates.find_one({"workout_id": workout_id})
    if not w:
        raise HTTPException(404, "Workout not found")
    if w.get("owner_id") != user.id and user.role != "admin":
        if not (w.get("visibility") == "coach_shared" and await profile_service.is_coach_assigned(w.get("owner_id", ""), user.id)):
            raise HTTPException(403, "Not authorized to view this workout")
    return _clean(w)


async def update_workout(user: CurrentUser, workout_id: str, data: WorkoutUpdate) -> dict:
    d = repo.db()
    w = await d.workout_templates.find_one({"workout_id": workout_id})
    if not w:
        raise HTTPException(404, "Workout not found")
    if w.get("owner_id") != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to edit this workout")
    updates = data.model_dump(exclude_unset=True)
    if "exercises" in updates and updates["exercises"] is not None:
        validated, est_minutes = await _validate_prescriptions(user, data.exercises)
        updates["exercises"] = validated
        if "estimated_duration_minutes" not in updates:
            updates["estimated_duration_minutes"] = est_minutes
    updates["updated_at"] = _now_iso()
    await d.workout_templates.update_one({"workout_id": workout_id}, {"$set": updates})
    return _clean(await d.workout_templates.find_one({"workout_id": workout_id}))


async def delete_workout(user: CurrentUser, workout_id: str) -> dict:
    d = repo.db()
    w = await d.workout_templates.find_one({"workout_id": workout_id})
    if not w:
        raise HTTPException(404, "Workout not found")
    if w.get("owner_id") != user.id and user.role != "admin":
        raise HTTPException(403, "Not authorized to delete this workout")
    await d.workout_templates.delete_one({"workout_id": workout_id})
    return {"workout_id": workout_id, "deleted": True}


async def duplicate_workout(user: CurrentUser, workout_id: str) -> dict:
    orig = await get_workout(user, workout_id)
    ts = _now_iso()
    wid = f"wk-{uuid.uuid4().hex[:10]}"
    doc = {
        **orig,
        "workout_id": wid,
        "owner_id": user.id,
        "name": f"{orig['name']} (Copy)"[:120],
        "visibility": "private",
        "created_at": ts,
        "updated_at": ts,
    }
    await repo.db().workout_templates.insert_one(doc)
    return _clean(doc)


# =========================================================================
# MODULE C — INTELLIGENT TRAINING PLANS & VERSIONING
# =========================================================================

async def _save_plan_version(plan: dict, changed_by: str, change_summary: str) -> dict:
    ver = {
        "plan_id": plan["plan_id"],
        "version_number": plan.get("version", 1),
        "title": plan["title"],
        "goal": plan["goal"],
        "periodization_strategy": plan.get("periodization_strategy", "linear"),
        "phases": plan.get("phases", []),
        "weekly_schedule": plan.get("weekly_schedule", []),
        "progression_strategy": plan.get("progression_strategy", ""),
        "changed_by": changed_by,
        "change_summary": change_summary,
        "created_at": _now_iso(),
    }
    await repo.db().training_plan_versions.insert_one(ver)
    return _clean(ver)


async def _resolve_target_athlete(user: CurrentUser, athlete_id: str | None) -> tuple[str, str | None]:
    """Return (target_athlete_id, assigned_coach_id)."""
    if athlete_id and athlete_id != user.id:
        await access_control.require_coach_athlete_access(user, athlete_id)
        return athlete_id, user.id
    return user.id, None


async def generate_plan(user: CurrentUser, req: TrainingPlanGenerateRequest) -> dict:
    target_id, coach_id = await _resolve_target_athlete(user, req.athlete_id)
    profile = await profile_service.get_athlete_profile(target_id)
    # Strip exercise_restrictions if coach lacks consent (already handled in require_coach_athlete_access)
    if coach_id and user.role != "admin":
        prefs = dict((profile or {}).get("preferences") or {})
        if not prefs.get("share_restrictions_with_coach"):
            prefs["exercise_restrictions"] = []
            if profile:
                profile["preferences"] = prefs

    d = repo.db()
    assessments = await d.assessments.find({"athlete_id": target_id}).to_list(10)
    catalog = await d.exercises.find({}).to_list(500)
    draft = await plan_generator.generate_training_plan_draft(req, profile, assessments, catalog)

    if req.preview_only:
        return {"preview": True, "plan": draft}

    ts = _now_iso()
    plan_id = f"plan-{uuid.uuid4().hex[:10]}"
    doc = {
        "plan_id": plan_id,
        "athlete_id": target_id,
        "coach_id": coach_id,
        "created_by": user.id,
        "status": "draft",
        "version": 1,
        "current_week": 1,
        **draft,
        "created_at": ts,
        "updated_at": ts,
    }
    await d.training_plans.insert_one(doc)
    await _save_plan_version(doc, user.id, f"Initial plan generated ({draft['generation_mode']})")
    await auth_service.log_audit("training.plan_generated", user_id=user.id, details={"plan_id": plan_id, "athlete_id": target_id, "mode": draft["generation_mode"]})
    return _clean(doc)


async def create_plan(user: CurrentUser, data: TrainingPlanCreate) -> dict:
    target_id, coach_id = await _resolve_target_athlete(user, data.athlete_id)
    ts = _now_iso()
    plan_id = f"plan-{uuid.uuid4().hex[:10]}"
    # Validate all referenced exercises exist
    schedule_out = []
    for day in data.weekly_schedule:
        d_dict = day.model_dump()
        if not day.is_recovery_day and day.exercises:
            val_ex, est = await _validate_prescriptions(user, day.exercises)
            d_dict["exercises"] = val_ex
            if not d_dict.get("estimated_minutes"):
                d_dict["estimated_minutes"] = est
        schedule_out.append(d_dict)
    doc = {
        "plan_id": plan_id,
        "athlete_id": target_id,
        "coach_id": coach_id,
        "created_by": user.id,
        "status": "draft",
        "version": 1,
        "current_week": 1,
        "title": data.title,
        "goal": data.goal,
        "secondary_goals": list(data.secondary_goals),
        "sport": data.sport,
        "experience_level": data.experience_level,
        "duration_weeks": data.duration_weeks,
        "days_per_week": data.days_per_week,
        "periodization_strategy": data.periodization_strategy,
        "phases": [p.model_dump() for p in data.phases],
        "weekly_schedule": schedule_out,
        "progression_strategy": data.progression_strategy,
        "completion_criteria": data.completion_criteria,
        "safety_notes": data.safety_notes,
        "generation_mode": "manual",
        "created_at": ts,
        "updated_at": ts,
    }
    await repo.db().training_plans.insert_one(doc)
    await _save_plan_version(doc, user.id, "Initial manual plan created")
    return _clean(doc)


async def list_plans(user: CurrentUser, athlete_id: str | None = None, status: str = "", page: int = 1, page_size: int = 20) -> dict:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    query: dict = {"athlete_id": target_id}
    if status:
        query["status"] = status
    rows = await repo.db().training_plans.find(query).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    cleaned = [_clean(r) for r in rows]
    total = len(cleaned)
    start = (max(1, page) - 1) * page_size
    return {"items": cleaned[start : start + page_size], "total": total, "page": page, "page_size": page_size}


async def _get_authorized_plan(user: CurrentUser, plan_id: str) -> dict:
    plan = await repo.db().training_plans.find_one({"plan_id": plan_id})
    if not plan:
        raise HTTPException(404, "Training plan not found")
    if plan["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, plan["athlete_id"])
    return plan


async def get_plan(user: CurrentUser, plan_id: str) -> dict:
    plan = await _get_authorized_plan(user, plan_id)
    out = _clean(plan)
    versions = await repo.db().training_plan_versions.find({"plan_id": plan_id}).to_list(100)
    versions.sort(key=lambda v: int(v.get("version_number") or 0), reverse=True)
    out["versions"] = [_clean(v) for v in versions]
    return out


async def update_plan(user: CurrentUser, plan_id: str, data: TrainingPlanUpdate) -> dict:
    plan = await _get_authorized_plan(user, plan_id)
    updates = data.model_dump(exclude_unset=True)
    summary = updates.pop("change_summary", None) or "Plan updated"
    if "weekly_schedule" in updates and data.weekly_schedule is not None:
        new_sched = []
        for day in data.weekly_schedule:
            dd = day.model_dump()
            if not day.is_recovery_day and day.exercises:
                val_ex, _ = await _validate_prescriptions(user, day.exercises)
                dd["exercises"] = val_ex
            new_sched.append(dd)
        updates["weekly_schedule"] = new_sched
    if "phases" in updates and data.phases is not None:
        updates["phases"] = [p.model_dump() for p in data.phases]
    next_version = int(plan.get("version") or 1) + 1
    updates["version"] = next_version
    updates["updated_at"] = _now_iso()
    await repo.db().training_plans.update_one({"plan_id": plan_id}, {"$set": updates})
    updated = await repo.db().training_plans.find_one({"plan_id": plan_id})
    await _save_plan_version(updated, user.id, summary)
    return _clean(updated)


async def transition_plan_status(user: CurrentUser, plan_id: str, target_status: str) -> dict:
    plan = await _get_authorized_plan(user, plan_id)
    d = repo.db()
    ts = _now_iso()
    if target_status == "active":
        # Prevent duplicate active plans for the same athlete
        existing_active = await d.training_plans.find({"athlete_id": plan["athlete_id"], "status": "active"}).to_list(20)
        for ea in existing_active:
            if ea["plan_id"] != plan_id:
                await d.training_plans.update_one({"plan_id": ea["plan_id"]}, {"$set": {"status": "paused", "updated_at": ts}})
    await d.training_plans.update_one({"plan_id": plan_id}, {"$set": {"status": target_status, "updated_at": ts}})
    await auth_service.log_audit(f"training.plan_{target_status}", user_id=user.id, details={"plan_id": plan_id})
    return _clean(await d.training_plans.find_one({"plan_id": plan_id}))


# =========================================================================
# MODULE D — TRAINING SESSIONS, SET TRACKING & PERSONAL RECORDS
# =========================================================================

ALLOWED_SESSION_TRANSITIONS = {
    "scheduled": {"in_progress", "skipped", "cancelled"},
    "in_progress": {"paused", "completed", "abandoned", "cancelled"},
    "paused": {"in_progress", "completed", "abandoned", "cancelled"},
    "completed": set(),
    "skipped": set(),
    "cancelled": set(),
    "abandoned": set(),
}


async def start_session(user: CurrentUser, req: SessionStartRequest) -> dict:
    d = repo.db()
    if req.idempotency_key:
        existing = await d.training_sessions.find_one({"athlete_id": user.id, "idempotency_key": req.idempotency_key})
        if existing:
            return await get_session(user, existing["session_id"])

    exercises: list[dict] = []
    title = req.title or "Training Session"
    plan_id = req.plan_id
    est_minutes = 45

    if req.exercises:
        exercises, est_minutes = await _validate_prescriptions(user, req.exercises)
    elif req.workout_id:
        w = await get_workout(user, req.workout_id)
        exercises = w.get("exercises", [])
        title = req.title or w.get("name", "Workout Session")
        est_minutes = w.get("estimated_duration_minutes", 45)
    elif req.plan_id:
        plan = await _get_authorized_plan(user, req.plan_id)
        sched = plan.get("weekly_schedule", [])
        chosen = None
        if req.day_of_week:
            chosen = next((s for s in sched if s.get("day_of_week") == req.day_of_week), None)
        if not chosen:
            today_dow = _now().isoweekday()
            chosen = next((s for s in sched if s.get("day_of_week") == today_dow and not s.get("is_recovery_day")), None)
        if not chosen:
            chosen = next((s for s in sched if not s.get("is_recovery_day") and s.get("exercises")), None)
        if not chosen:
            raise HTTPException(400, "No trainable workout day found in this plan")
        exercises = chosen.get("exercises", [])
        title = req.title or chosen.get("title", plan.get("title", "Plan Workout"))
        est_minutes = chosen.get("estimated_minutes", 45)
    else:
        raise HTTPException(400, "Provide plan_id, workout_id, or exercises to start a session")

    ts = _now_iso()
    sid = f"ses-{uuid.uuid4().hex[:10]}"
    doc = {
        "session_id": sid,
        "athlete_id": user.id,
        "plan_id": plan_id,
        "workout_id": req.workout_id,
        "title": title,
        "status": "in_progress",
        "exercises": exercises,
        "exercise_states": {ex["exercise_id"]: "pending" for ex in exercises},
        "current_exercise_index": 0,
        "estimated_minutes": est_minutes,
        "elapsed_seconds": 0,
        "notes": "",
        "idempotency_key": req.idempotency_key,
        "scheduled_at": ts,
        "started_at": ts,
        "paused_at": None,
        "completed_at": None,
        "summary": None,
        "created_at": ts,
        "updated_at": ts,
    }
    await d.training_sessions.insert_one(doc)
    return _clean({**doc, "sets": []})


async def list_sessions(user: CurrentUser, athlete_id: str | None = None, status: str = "", plan_id: str = "", page: int = 1, page_size: int = 20) -> dict:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    query: dict = {"athlete_id": target_id}
    if status:
        query["status"] = status
    if plan_id:
        query["plan_id"] = plan_id
    rows = await repo.db().training_sessions.find(query).to_list(300)
    rows.sort(key=lambda r: str(r.get("scheduled_at") or r.get("created_at") or ""), reverse=True)
    total = len(rows)
    start = (max(1, page) - 1) * page_size
    return {"items": [_clean(r) for r in rows[start : start + page_size]], "total": total, "page": page, "page_size": page_size}


async def _get_authorized_session(user: CurrentUser, session_id: str) -> dict:
    ses = await repo.db().training_sessions.find_one({"session_id": session_id})
    if not ses:
        raise HTTPException(404, "Training session not found")
    if ses["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, ses["athlete_id"])
    return ses


async def get_session(user: CurrentUser, session_id: str) -> dict:
    ses = await _get_authorized_session(user, session_id)
    sets = await repo.db().training_session_sets.find({"session_id": session_id}).to_list(500)
    sets.sort(key=lambda s: (str(s.get("exercise_id", "")), int(s.get("set_number") or 0)))
    out = _clean(ses)
    out["sets"] = [_clean(s) for s in sets]
    return out


async def patch_session(user: CurrentUser, session_id: str, data: SessionPatchRequest) -> dict:
    ses = await _get_authorized_session(user, session_id)
    if ses["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Only the athlete can modify an active session")
    updates = data.model_dump(exclude_unset=True)
    if "status" in updates and updates["status"] and updates["status"] != ses["status"]:
        allowed = ALLOWED_SESSION_TRANSITIONS.get(ses["status"], set())
        if updates["status"] not in allowed:
            raise HTTPException(409, f"Cannot transition session from '{ses['status']}' to '{updates['status']}'")
        if updates["status"] == "paused":
            updates["paused_at"] = _now_iso()
    updates["updated_at"] = _now_iso()
    await repo.db().training_sessions.update_one({"session_id": session_id}, {"$set": updates})
    return await get_session(user, session_id)


async def record_set(user: CurrentUser, session_id: str, req: SetRecordRequest) -> dict:
    ses = await _get_authorized_session(user, session_id)
    if ses["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Only the athlete can record sets")
    if ses["status"] not in ("in_progress", "paused"):
        raise HTTPException(409, f"Cannot record sets when session is '{ses['status']}'")
    d = repo.db()
    ts = _now_iso()
    existing = await d.training_session_sets.find_one({
        "session_id": session_id,
        "exercise_id": req.exercise_id,
        "set_number": req.set_number,
    })
    doc = {
        "session_id": session_id,
        "athlete_id": ses["athlete_id"],
        "exercise_id": req.exercise_id,
        "set_number": req.set_number,
        "planned_reps": req.planned_reps,
        "actual_reps": req.actual_reps,
        "planned_weight_kg": req.planned_weight_kg,
        "actual_weight_kg": req.actual_weight_kg,
        "actual_duration_seconds": req.actual_duration_seconds,
        "actual_distance_meters": req.actual_distance_meters,
        "rpe": req.rpe,
        "notes": req.notes,
        "completed": req.completed,
        "skipped": req.skipped,
        "recorded_at": ts,
    }
    if existing:
        await d.training_session_sets.update_one(
            {"session_id": session_id, "exercise_id": req.exercise_id, "set_number": req.set_number},
            {"$set": doc},
        )
    else:
        await d.training_session_sets.insert_one(doc)
    await d.training_sessions.update_one({"session_id": session_id}, {"$set": {"updated_at": ts}})
    return _clean(doc)


async def _update_personal_records(athlete_id: str, session_id: str, recorded_sets: list[dict], ex_map: dict[str, dict]) -> list[dict]:
    d = repo.db()
    new_prs: list[dict] = []
    ts = _now_iso()
    for s in recorded_sets:
        if not s.get("completed") or s.get("skipped"):
            continue
        ex_id = s["exercise_id"]
        ex_name = (ex_map.get(ex_id) or {}).get("name") or ex_id
        weight = s.get("actual_weight_kg")
        reps = s.get("actual_reps")
        duration = s.get("actual_duration_seconds")
        distance = s.get("actual_distance_meters")

        candidates = []
        if weight is not None and weight > 0:
            candidates.append(("max_weight_kg", float(weight), {"reps": reps}))
        if weight is not None and weight > 0 and reps is not None and reps > 0:
            est_1rm = round(float(weight) * (1.0 + float(reps) / 30.0), 2)
            candidates.append(("estimated_1rm_kg", est_1rm, {"weight_kg": weight, "reps": reps}))
        if duration is not None and duration > 0:
            candidates.append(("max_duration_seconds", float(duration), {}))
        if distance is not None and distance > 0 and duration is not None and duration > 0:
            pace_s_per_km = round((float(duration) / float(distance)) * 1000.0, 2)
            candidates.append(("best_pace_s_per_km", pace_s_per_km, {"distance_meters": distance, "duration_seconds": duration}))

        for rtype, val, meta in candidates:
            existing = await d.personal_records.find_one({"athlete_id": athlete_id, "exercise_id": ex_id, "record_type": rtype})
            is_better = (
                existing is None
                or (val < float(existing["value"]) if rtype == "best_pace_s_per_km" else val > float(existing["value"]))
            )
            if is_better:
                pr_doc = {
                    "athlete_id": athlete_id,
                    "exercise_id": ex_id,
                    "exercise_name": ex_name,
                    "record_type": rtype,
                    "value": val,
                    "session_id": session_id,
                    "meta": meta,
                    "achieved_at": ts,
                }
                if existing:
                    await d.personal_records.update_one(
                        {"athlete_id": athlete_id, "exercise_id": ex_id, "record_type": rtype},
                        {"$set": pr_doc},
                    )
                else:
                    await d.personal_records.insert_one(pr_doc)
                new_prs.append(pr_doc)
    return new_prs


async def complete_session(user: CurrentUser, session_id: str, req: SessionCompleteRequest) -> dict:
    ses = await _get_authorized_session(user, session_id)
    if ses["athlete_id"] != user.id and user.role != "admin":
        raise HTTPException(403, "Only the athlete can complete a session")
    # Idempotency guard: prevent duplicate completion
    if ses["status"] == "completed":
        return await get_session(user, session_id)
    if ses["status"] not in ("in_progress", "paused"):
        raise HTTPException(409, f"Cannot complete a session in '{ses['status']}' state")

    d = repo.db()
    ts = _now_iso()
    sets = await d.training_session_sets.find({"session_id": session_id}).to_list(500)
    completed_sets = [s for s in sets if s.get("completed") and not s.get("skipped")]
    total_volume = round(
        sum(float(s.get("actual_weight_kg") or 0) * int(s.get("actual_reps") or 0) for s in completed_sets),
        2,
    )
    planned_exercises = ses.get("exercises") or []
    planned_set_total = sum(int(ex.get("sets") or 1) for ex in planned_exercises)
    completion_pct = round(min(100.0, (len(completed_sets) / planned_set_total) * 100.0), 1) if planned_set_total else 100.0
    ex_done_ids = {s["exercise_id"] for s in completed_sets}

    # Build exercise metadata map
    all_ex = await d.exercises.find({}).to_list(500)
    ex_map = {e["exercise_id"]: e for e in all_ex}

    # Update PRs
    new_prs = await _update_personal_records(ses["athlete_id"], session_id, sets, ex_map)

    # Save feedback
    feedback_doc = {
        "feedback_id": f"fb-{uuid.uuid4().hex[:10]}",
        "athlete_id": ses["athlete_id"],
        "session_id": session_id,
        "fatigue_score": req.fatigue_score,
        "recovery_score": req.recovery_score,
        "perceived_difficulty": req.perceived_difficulty,
        "pain_reported": req.pain_reported,
        "pain_notes": req.pain_notes,
        "notes": req.notes,
        "created_at": ts,
    }
    await d.training_feedback.insert_one(feedback_doc)

    # Previous completed session comparison
    prev_rows = await d.training_sessions.find({"athlete_id": ses["athlete_id"], "status": "completed"}).to_list(50)
    prev_rows = [r for r in prev_rows if r.get("session_id") != session_id]
    prev_rows.sort(key=lambda r: str(r.get("completed_at") or ""), reverse=True)
    prev_volume = (prev_rows[0].get("summary") or {}).get("total_volume_kg") if prev_rows else None
    volume_delta = round(total_volume - float(prev_volume), 2) if prev_volume is not None else None

    duration_s = req.elapsed_seconds if req.elapsed_seconds is not None else ses.get("elapsed_seconds", 0)
    summary = {
        "duration_seconds": duration_s,
        "exercises_completed": len(ex_done_ids),
        "exercises_planned": len(planned_exercises),
        "sets_completed": len(completed_sets),
        "sets_planned": planned_set_total,
        "total_volume_kg": total_volume,
        "previous_volume_kg": prev_volume,
        "volume_delta_kg": volume_delta,
        "completion_percentage": completion_pct,
        "personal_records_count": len(new_prs),
        "personal_records": [_clean(p) for p in new_prs],
    }

    await d.training_sessions.update_one(
        {"session_id": session_id},
        {"$set": {"status": "completed", "completed_at": ts, "updated_at": ts, "elapsed_seconds": duration_s, "summary": summary, "notes": req.notes or ses.get("notes", "")}},
    )

    # Count recent skipped/abandoned sessions for adaptive schedule trigger
    all_ses = await d.training_sessions.find({"athlete_id": ses["athlete_id"]}).to_list(100)
    missed = sum(1 for r in all_ses if r.get("status") in ("skipped", "abandoned"))

    # Trigger deterministic Adaptive Training Engine
    ses_for_eval = {**ses, "notes": req.notes or ses.get("notes", "")}
    new_recs = adaptive_engine.evaluate_session_and_generate_recommendations(
        athlete_id=ses["athlete_id"],
        session=ses_for_eval,
        recorded_sets=sets,
        feedback=feedback_doc,
        exercise_meta_map=ex_map,
        missed_sessions_recent=missed,
    )
    for rec in new_recs:
        await d.training_recommendations.insert_one(rec)

    await auth_service.log_audit("training.session_completed", user_id=user.id, details={"session_id": session_id, "recs_generated": len(new_recs)})
    out = await get_session(user, session_id)
    out["recommendations_generated"] = [_clean(r) for r in new_recs]
    out["feedback"] = _clean(feedback_doc)
    return out


# =========================================================================
# MODULE E — ADAPTIVE RECOMMENDATIONS & HUMAN APPROVAL
# =========================================================================

async def list_recommendations(user: CurrentUser, athlete_id: str | None = None, status: str = "") -> list[dict]:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    query: dict = {"athlete_id": target_id}
    if status:
        query["status"] = status
    rows = await repo.db().training_recommendations.find(query).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


async def get_recommendation(user: CurrentUser, recommendation_id: str) -> dict:
    rec = await repo.db().training_recommendations.find_one({"recommendation_id": recommendation_id})
    if not rec:
        raise HTTPException(404, "Recommendation not found")
    if rec["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, rec["athlete_id"])
    return _clean(rec)


async def decide_recommendation(user: CurrentUser, recommendation_id: str, decision: str, reason: str | None = None) -> dict:
    d = repo.db()
    rec = await d.training_recommendations.find_one({"recommendation_id": recommendation_id})
    if not rec:
        raise HTTPException(404, "Recommendation not found")
    if rec["athlete_id"] != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, rec["athlete_id"])
    if decision not in ("accepted", "rejected", "deferred"):
        raise HTTPException(400, "Invalid recommendation decision")

    ts = _now_iso()
    await d.training_recommendations.update_one(
        {"recommendation_id": recommendation_id},
        {"$set": {"status": decision, "decision_reason": reason, "decided_by": user.id, "decided_at": ts, "updated_at": ts}},
    )

    # Apply accepted prescription change to the active plan & record a new plan version
    applied_plan_version = None
    if decision == "accepted" and rec.get("plan_id") and rec.get("exercise_id"):
        plan = await d.training_plans.find_one({"plan_id": rec["plan_id"]})
        proposed = rec.get("proposed_prescription") or {}
        if plan and "weight_kg" in proposed:
            changed = False
            new_sched = []
            for day in plan.get("weekly_schedule", []):
                new_ex_list = []
                for ex in day.get("exercises", []):
                    if ex.get("exercise_id") == rec["exercise_id"]:
                        ex = {**ex, "weight_kg": proposed["weight_kg"]}
                        changed = True
                    new_ex_list.append(ex)
                new_sched.append({**day, "exercises": new_ex_list})
            if changed:
                next_ver = int(plan.get("version") or 1) + 1
                await d.training_plans.update_one(
                    {"plan_id": plan["plan_id"]},
                    {"$set": {"weekly_schedule": new_sched, "version": next_ver, "updated_at": ts}},
                )
                updated_plan = await d.training_plans.find_one({"plan_id": plan["plan_id"]})
                await _save_plan_version(updated_plan, user.id, f"Applied adaptive recommendation: {rec['title']}")
                applied_plan_version = next_ver

    await auth_service.log_audit(f"training.recommendation_{decision}", user_id=user.id, details={"recommendation_id": recommendation_id})
    out = _clean(await d.training_recommendations.find_one({"recommendation_id": recommendation_id}))
    if applied_plan_version is not None:
        out["applied_plan_version"] = applied_plan_version
    return out


# =========================================================================
# MODULE F — TRAINING ANALYTICS & PERSONAL RECORDS
# =========================================================================

async def _filtered_completed_sessions(athlete_id: str, days: int | None = None, plan_id: str = "", status: str = "completed") -> list[dict]:
    query: dict = {"athlete_id": athlete_id}
    if status:
        query["status"] = status
    if plan_id:
        query["plan_id"] = plan_id
    rows = await repo.db().training_sessions.find(query).to_list(1000)
    if days is not None and days > 0:
        cutoff = (_now() - timedelta(days=days)).isoformat()
        rows = [r for r in rows if str(r.get("completed_at") or r.get("scheduled_at") or "") >= cutoff]
    rows.sort(key=lambda r: str(r.get("completed_at") or r.get("scheduled_at") or ""))
    return rows


def _compute_streak_days(sessions: list[dict]) -> int:
    dates = sorted({str(s.get("completed_at") or "")[:10] for s in sessions if s.get("completed_at")}, reverse=True)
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


async def analytics_overview(user: CurrentUser, athlete_id: str | None = None, days: int = 30) -> dict:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    d = repo.db()
    all_sessions = await d.training_sessions.find({"athlete_id": target_id}).to_list(1000)
    completed = [s for s in all_sessions if s.get("status") == "completed"]
    cutoff = (_now() - timedelta(days=days)).isoformat()
    recent_completed = [s for s in completed if str(s.get("completed_at") or "") >= cutoff]
    total_volume = round(sum(float((s.get("summary") or {}).get("total_volume_kg") or 0) for s in recent_completed), 2)
    avg_comp = (
        round(sum(float((s.get("summary") or {}).get("completion_percentage") or 0) for s in recent_completed) / len(recent_completed), 1)
        if recent_completed else 0.0
    )
    active_plans = await d.training_plans.find({"athlete_id": target_id, "status": "active"}).to_list(5)
    pending_recs = await d.training_recommendations.find({"athlete_id": target_id, "status": "pending"}).to_list(100)
    prs = await d.personal_records.find({"athlete_id": target_id}).to_list(200)

    active_plan = _clean(active_plans[0]) if active_plans else None
    today_workout = None
    if active_plan:
        dow = _now().isoweekday()
        sched = active_plan.get("weekly_schedule", [])
        today_workout = next((w for w in sched if w.get("day_of_week") == dow), None)

    return {
        "period_days": days,
        "completed_sessions": len(recent_completed),
        "total_completed_all_time": len(completed),
        "total_volume_kg": total_volume,
        "avg_completion_percentage": avg_comp,
        "current_streak_days": _compute_streak_days(completed),
        "pending_recommendations": len(pending_recs),
        "personal_records_count": len(prs),
        "active_plan": active_plan,
        "today_workout": today_workout,
        "recent_sessions": [_clean(s) for s in sorted(completed, key=lambda r: str(r.get("completed_at") or ""), reverse=True)[:5]],
    }


async def analytics_volume(user: CurrentUser, athlete_id: str | None = None, days: int = 90, plan_id: str = "") -> dict:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    sessions = await _filtered_completed_sessions(target_id, days=days, plan_id=plan_id)
    by_week: dict[str, dict] = {}
    for s in sessions:
        dt_str = str(s.get("completed_at") or s.get("scheduled_at") or "")
        if not dt_str:
            continue
        try:
            dt = datetime.fromisoformat(dt_str.replace("Z", "+00:00"))
        except ValueError:
            continue
        iso = dt.isocalendar()
        wk = f"{iso[0]}-W{iso[1]:02d}"
        entry = by_week.setdefault(wk, {"week": wk, "volume_kg": 0.0, "sessions": 0, "sets": 0})
        summary = s.get("summary") or {}
        entry["volume_kg"] = round(entry["volume_kg"] + float(summary.get("total_volume_kg") or 0), 2)
        entry["sessions"] += 1
        entry["sets"] += int(summary.get("sets_completed") or 0)
    points = sorted(by_week.values(), key=lambda x: x["week"])
    return {"unit": "kg", "period_days": days, "points": points}


async def analytics_progression(user: CurrentUser, exercise_id: str, athlete_id: str | None = None, days: int = 180) -> dict:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    sets = await repo.db().training_session_sets.find({"athlete_id": target_id, "exercise_id": exercise_id}).to_list(1000)
    cutoff = (_now() - timedelta(days=days)).isoformat()
    by_date: dict[str, dict] = {}
    for s in sets:
        if not s.get("completed") or s.get("skipped"):
            continue
        rec_at = str(s.get("recorded_at") or "")
        if rec_at < cutoff:
            continue
        day = rec_at[:10]
        w = float(s.get("actual_weight_kg") or 0)
        reps = int(s.get("actual_reps") or 0)
        e1rm = round(w * (1.0 + reps / 30.0), 2) if (w > 0 and reps > 0) else 0.0
        cur = by_date.setdefault(day, {"date": day, "max_weight_kg": 0.0, "max_reps": 0, "estimated_1rm_kg": 0.0, "volume_kg": 0.0})
        cur["max_weight_kg"] = max(cur["max_weight_kg"], w)
        cur["max_reps"] = max(cur["max_reps"], reps)
        cur["estimated_1rm_kg"] = max(cur["estimated_1rm_kg"], e1rm)
        cur["volume_kg"] = round(cur["volume_kg"] + w * reps, 2)
    return {"exercise_id": exercise_id, "unit": "kg", "points": sorted(by_date.values(), key=lambda x: x["date"])}


async def analytics_adherence(user: CurrentUser, athlete_id: str | None = None, days: int = 30) -> dict:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    cutoff = (_now() - timedelta(days=days)).isoformat()
    rows = await repo.db().training_sessions.find({"athlete_id": target_id}).to_list(1000)
    recent = [r for r in rows if str(r.get("scheduled_at") or r.get("created_at") or "") >= cutoff]
    counts: dict[str, int] = {}
    for r in recent:
        st = r.get("status", "scheduled")
        counts[st] = counts.get(st, 0) + 1
    total = len(recent)
    completed = counts.get("completed", 0)
    rate = round((completed / total) * 100.0, 1) if total else 0.0
    return {"period_days": days, "total_sessions": total, "completed_sessions": completed, "adherence_percentage": rate, "by_status": counts}


async def list_personal_records(user: CurrentUser, athlete_id: str | None = None, exercise_id: str = "") -> list[dict]:
    target_id, _ = await _resolve_target_athlete(user, athlete_id)
    query: dict = {"athlete_id": target_id}
    if exercise_id:
        query["exercise_id"] = exercise_id
    rows = await repo.db().personal_records.find(query).to_list(500)
    rows.sort(key=lambda r: str(r.get("achieved_at") or ""), reverse=True)
    return [_clean(r) for r in rows]


# =========================================================================
# MODULE G — COACH TRAINING MANAGEMENT & NOTES
# =========================================================================

async def list_coach_athletes(user: CurrentUser) -> list[dict]:
    if user.role not in ("coach", "admin"):
        raise HTTPException(403, "Coach or admin access required")
    d = repo.db()
    if user.role == "admin":
        rels = await d.relationships.find({"status": "active"}).to_list(200)
    else:
        rels = await d.relationships.find({"coach_id": user.id, "status": "active"}).to_list(200)
    out = []
    seen = set()
    for rel in rels:
        aid = rel.get("athlete_id")
        if not aid or aid in seen:
            continue
        seen.add(aid)
        prof = await profile_service.get_athlete_profile(aid) or {}
        consented = bool(prof.get("coach_data_sharing_consent"))
        entry = {
            "athlete_id": aid,
            "full_name": prof.get("full_name") or rel.get("athlete_email") or aid,
            "primary_sport": prof.get("primary_sport"),
            "experience_level": prof.get("experience_level"),
            "consent_granted": consented,
        }
        if consented or user.role == "admin":
            ov = await analytics_overview(user, athlete_id=aid, days=30)
            entry["training_summary"] = {
                "completed_sessions_30d": ov["completed_sessions"],
                "pending_recommendations": ov["pending_recommendations"],
                "active_plan_title": (ov.get("active_plan") or {}).get("title"),
            }
        out.append(entry)
    return out


async def add_coach_note(user: CurrentUser, athlete_id: str, data: CoachNoteCreate) -> dict:
    await access_control.require_coach_athlete_access(user, athlete_id)
    ts = _now_iso()
    nid = f"note-{uuid.uuid4().hex[:10]}"
    doc = {
        "note_id": nid,
        "athlete_id": athlete_id,
        "coach_id": user.id,
        "coach_name": user.full_name,
        "session_id": data.session_id,
        "plan_id": data.plan_id,
        "category": data.category,
        "note": data.note,
        "created_at": ts,
    }
    await repo.db().coach_training_notes.insert_one(doc)
    await auth_service.log_audit("training.coach_note_added", user_id=user.id, details={"athlete_id": athlete_id, "note_id": nid})
    return _clean(doc)


async def list_coach_notes(user: CurrentUser, athlete_id: str) -> list[dict]:
    if athlete_id != user.id and user.role != "admin":
        await access_control.require_coach_athlete_access(user, athlete_id)
    rows = await repo.db().coach_training_notes.find({"athlete_id": athlete_id}).to_list(200)
    rows.sort(key=lambda r: str(r.get("created_at") or ""), reverse=True)
    return [_clean(r) for r in rows]
