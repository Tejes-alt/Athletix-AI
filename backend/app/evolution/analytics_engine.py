"""Deterministic calculation engines for Stage 4:
- Digital Twin builder (strict provenance: measured | estimated | self_reported | insufficient_data)
- Performance Baselines (initial, rolling, current)
- Performance Intelligence (progression, plateau, regression, strengths/weaknesses)
- Statistical Forecasting (linear regression, moving average, exponential smoothing + uncertainty)
- Readiness Index (transparent self-reported weighted model)
- Milestones Detection (idempotent keys)
"""
from datetime import datetime, timedelta, timezone
import math
import uuid


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _now_iso() -> str:
    return _now().isoformat()


def _parse_dt(val: str | datetime | None) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo else val.replace(tzinfo=timezone.utc)
    try:
        dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
        return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)
    except ValueError:
        return None


def _mean(vals: list[float]) -> float | None:
    return round(sum(vals) / len(vals), 2) if vals else None


def _std(vals: list[float]) -> float:
    if len(vals) < 2:
        return 0.0
    m = sum(vals) / len(vals)
    return math.sqrt(sum((x - m) ** 2 for x in vals) / (len(vals) - 1))


# =========================================================================
# 1. DIGITAL TWIN BUILDER
# =========================================================================

def build_digital_twin_state(
    athlete_id: str,
    profile: dict | None,
    active_plan: dict | None,
    sessions: list[dict],
    sets: list[dict],
    prs: list[dict],
    assessments: list[dict],
    recovery_obs: list[dict],
) -> dict:
    """Construct a complete, provenance-tagged Digital Twin representation from real data."""
    profile = profile or {}
    completed = [s for s in sessions if s.get("status") == "completed"]
    now = _now()
    cutoff_30 = now - timedelta(days=30)
    recent_30 = [s for s in completed if (_parse_dt(s.get("completed_at")) or now) >= cutoff_30]

    # Training behavior dimension
    total_sessions = len(completed)
    freq_per_week = round(len(recent_30) / (30 / 7), 2) if recent_30 else 0.0
    weekly_vol = round(
        sum(float((s.get("summary") or {}).get("total_volume_kg") or 0) for s in recent_30) / (30 / 7), 2
    ) if recent_30 else 0.0
    avg_completion = _mean([float((s.get("summary") or {}).get("completion_percentage") or 0) for s in recent_30])
    target_freq = int(profile.get("training_frequency_per_week") or (active_plan or {}).get("days_per_week") or 3)
    adherence = round(min(100.0, (freq_per_week / target_freq) * 100.0), 1) if target_freq > 0 and recent_30 else None
    consistency_score = round(min(100.0, ((adherence or 0) * 0.6 + (avg_completion or 0) * 0.4)), 1) if recent_30 else None

    # Physical performance dimension (no fabricated numbers!)
    strength_prs = [p for p in prs if p.get("record_type") == "max_weight_kg"]
    est_1rm_prs = [p for p in prs if p.get("record_type") == "estimated_1rm_kg"]
    endurance_prs = [p for p in prs if p.get("record_type") == "best_pace_s_per_km"]
    duration_prs = [p for p in prs if p.get("record_type") == "max_duration_seconds"]

    strength_score = None
    if est_1rm_prs:
        avg_e1rm = _mean([float(p["value"]) for p in est_1rm_prs])
        strength_score = round(min(100.0, (avg_e1rm / 150.0) * 100.0), 1) if avg_e1rm else None

    endurance_score = None
    if duration_prs:
        max_dur = max(float(p["value"]) for p in duration_prs)
        endurance_score = round(min(100.0, (max_dur / 1800.0) * 100.0), 1)

    # Movement quality dimension (from real MediaPipe/squat assessments)
    valid_assess = [a for a in assessments if a.get("score") is not None or (a.get("summary") or {}).get("overall_score") is not None]
    assess_scores = [
        float(a["score"] if a.get("score") is not None else (a.get("summary") or {}).get("overall_score"))
        for a in valid_assess
    ]
    movement_score = _mean(assess_scores)

    # Recovery dimension (self-reported)
    recent_rec = [r for r in recovery_obs if (_parse_dt(r.get("observed_at")) or now) >= now - timedelta(days=14)]
    readiness_info = compute_readiness(recent_rec)

    # Overall composite score (only averages dimensions that actually have data)
    score_parts = [v for v in [strength_score, endurance_score, consistency_score, movement_score, readiness_info.get("score_0_100")] if v is not None]
    overall_score = round(sum(score_parts) / len(score_parts), 1) if score_parts else None

    confidence = "high" if (len(completed) >= 8 and len(recovery_obs) >= 3) else ("medium" if len(completed) >= 3 else "low")
    data_sources = []
    if profile:
        data_sources.append("athlete_profile")
    if completed:
        data_sources.append("training_sessions")
    if prs:
        data_sources.append("personal_records")
    if assessments:
        data_sources.append("biomechanics_assessments")
    if recovery_obs:
        data_sources.append("recovery_observations")

    current_phase = None
    if active_plan and active_plan.get("phases"):
        current_phase = active_plan["phases"][0].get("name")

    return {
        "athlete_id": athlete_id,
        "overall_performance_score": overall_score,
        "overall_score_provenance": "estimated" if overall_score is not None else "insufficient_data",
        "confidence": confidence,
        "data_sources": data_sources,
        "dimensions": {
            "identity_context": {
                "sport": profile.get("primary_sport") or (active_plan or {}).get("sport"),
                "experience_level": profile.get("experience_level"),
                "training_goals": profile.get("athletic_goals") or ([] if not active_plan else [active_plan.get("goal")]),
                "preferred_frequency_per_week": profile.get("training_frequency_per_week"),
                "current_training_phase": current_phase,
                "provenance": "self_reported",
            },
            "physical_performance": {
                "strength_score": strength_score,
                "strength_pr_count": len(strength_prs),
                "best_estimated_1rm_kg": max((float(p["value"]) for p in est_1rm_prs), default=None),
                "endurance_score": endurance_score,
                "endurance_pr_count": len(endurance_prs),
                "longest_duration_seconds": max((float(p["value"]) for p in duration_prs), default=None),
                "mobility_score": None,
                "stability_score": None,
                "power_score": None,
                "provenance": "estimated" if (strength_score is not None or endurance_score is not None) else "insufficient_data",
            },
            "training_behavior": {
                "completed_sessions_total": total_sessions,
                "completed_sessions_30d": len(recent_30),
                "frequency_per_week_30d": freq_per_week,
                "weekly_volume_kg_30d": weekly_vol,
                "avg_completion_pct_30d": avg_completion,
                "adherence_pct_30d": adherence,
                "consistency_score": consistency_score,
                "provenance": "measured" if total_sessions > 0 else "insufficient_data",
            },
            "movement_quality": {
                "assessments_count": len(assessments),
                "avg_movement_score": movement_score,
                "latest_assessment_at": assessments[0].get("created_at") if assessments else None,
                "provenance": "measured" if movement_score is not None else "insufficient_data",
            },
            "recovery": {
                "readiness_score_0_100": readiness_info.get("score_0_100"),
                "readiness_label": readiness_info.get("label"),
                "avg_sleep_hours": _mean([float(r["sleep_duration_hours"]) for r in recent_rec if r.get("sleep_duration_hours") is not None]),
                "avg_fatigue": _mean([float(r["fatigue"]) for r in recent_rec if r.get("fatigue") is not None]),
                "avg_soreness": _mean([float(r["soreness"]) for r in recent_rec if r.get("soreness") is not None]),
                "avg_perceived_recovery": _mean([float(r["perceived_recovery"]) for r in recent_rec if r.get("perceived_recovery") is not None]),
                "observations_count_14d": len(recent_rec),
                "provenance": "self_reported" if recent_rec else "insufficient_data",
            },
        },
        "observations_counts": {
            "sessions": total_sessions,
            "sets": len(sets),
            "prs": len(prs),
            "assessments": len(assessments),
            "recovery": len(recovery_obs),
        },
        "updated_at": _now_iso(),
    }


# =========================================================================
# 2. PERFORMANCE BASELINES
# =========================================================================

def compute_baselines(athlete_id: str, sessions: list[dict], sets: list[dict]) -> list[dict]:
    """Calculate initial, rolling (30d), and current baselines from real completed sessions."""
    completed = sorted(
        [s for s in sessions if s.get("status") == "completed"],
        key=lambda x: str(x.get("completed_at") or x.get("scheduled_at") or ""),
    )
    baselines: list[dict] = []
    ts = _now_iso()

    def _add(cat: str, name: str, btype: str, val: float | None, unit: str, obs: int, method: str, period: str):
        conf = "high" if obs >= 6 else ("medium" if obs >= 3 else ("low" if obs >= 1 else "insufficient_data"))
        baselines.append({
            "athlete_id": athlete_id,
            "category": cat,
            "metric_name": name,
            "baseline_type": btype,
            "value": val,
            "unit": unit,
            "source": "training_sessions",
            "calculation_method": method,
            "observation_count": obs,
            "confidence": conf,
            "baseline_period": period,
            "measured_at": ts,
        })

    if completed:
        vols = [float((s.get("summary") or {}).get("total_volume_kg") or 0) for s in completed]
        _add("training_volume", "session_volume_kg", "initial", round(vols[0], 2), "kg", 1, "first_completed_session", "initial")
        _add("training_volume", "session_volume_kg", "current", _mean(vols[-5:]), "kg", min(5, len(vols)), "last_5_sessions_mean", "recent_5")
        cutoff_30 = _now() - timedelta(days=30)
        vols_30 = [float((s.get("summary") or {}).get("total_volume_kg") or 0) for s in completed if (_parse_dt(s.get("completed_at")) or _now()) >= cutoff_30]
        if vols_30:
            _add("training_volume", "session_volume_kg", "rolling", _mean(vols_30), "kg", len(vols_30), "rolling_30d_mean", "30d")

        # Frequency baseline
        if len(completed) >= 2:
            t0 = _parse_dt(completed[0].get("completed_at"))
            t1 = _parse_dt(completed[-1].get("completed_at"))
            if t0 and t1:
                weeks = max(1.0, (t1 - t0).days / 7.0)
                _add("training_frequency", "sessions_per_week", "current", round(len(completed) / weeks, 2), "sessions/week", len(completed), "total_over_span_weeks", "all_time")

    # Exercise-specific strength baselines
    by_ex: dict[str, list[dict]] = {}
    for s in sets:
        if s.get("completed") and not s.get("skipped") and (s.get("actual_weight_kg") or 0) > 0:
            by_ex.setdefault(s["exercise_id"], []).append(s)
    for ex_id, ex_sets in by_ex.items():
        ex_sets.sort(key=lambda x: str(x.get("recorded_at") or ""))
        weights = [float(x["actual_weight_kg"]) for x in ex_sets]
        _add("strength", f"{ex_id}:max_weight", "initial", weights[0], "kg", 1, "first_recorded_set", "initial")
        _add("strength", f"{ex_id}:max_weight", "current", max(weights[-5:]), "kg", min(5, len(weights)), "max_last_5_sets", "recent_5")

    return baselines


# =========================================================================
# 3. PERFORMANCE INTELLIGENCE (PROGRESSION, PLATEAU, REGRESSION)
# =========================================================================

def detect_intelligence(athlete_id: str, sessions: list[dict], sets: list[dict], recovery_obs: list[dict]) -> dict:
    """Detect progressions, plateaus, regressions, strengths, and weaknesses with full explainability."""
    plateaus: list[dict] = []
    regressions: list[dict] = []
    progressions: list[dict] = []

    by_ex_day: dict[str, dict[str, float]] = {}
    for s in sets:
        if not s.get("completed") or s.get("skipped"):
            continue
        w = float(s.get("actual_weight_kg") or 0)
        if w <= 0:
            continue
        day = str(s.get("recorded_at") or "")[:10]
        if not day:
            continue
        ex_id = s["exercise_id"]
        by_ex_day.setdefault(ex_id, {})
        by_ex_day[ex_id][day] = max(by_ex_day[ex_id].get(day, 0.0), w)

    for ex_id, day_map in by_ex_day.items():
        pts = sorted(day_map.items())
        if len(pts) < 3:
            continue  # Never flag plateau/regression from <3 observations!
        vals = [v for _, v in pts]
        first_val, last_val = vals[0], vals[-1]
        pct_change = ((last_val - first_val) / first_val) * 100.0 if first_val > 0 else 0.0
        span_days = 0
        d0, d1 = _parse_dt(pts[0][0]), _parse_dt(pts[-1][0])
        if d0 and d1:
            span_days = (d1 - d0).days

        base_insight = {
            "insight_id": f"ins-{uuid.uuid4().hex[:10]}",
            "athlete_id": athlete_id,
            "exercise_id": ex_id,
            "supporting_measurements": [{"date": d, "max_weight_kg": v} for d, v in pts[-6:]],
            "historical_comparison": {"first_value_kg": first_val, "latest_value_kg": last_val, "pct_change": round(pct_change, 2)},
            "time_period": f"{pts[0][0]} to {pts[-1][0]} ({span_days}d)",
            "confidence": "high" if len(pts) >= 5 else "medium",
            "created_at": _now_iso(),
        }

        if pct_change >= 2.5:
            progressions.append({
                **base_insight,
                "category": "progression",
                "finding": f"{ex_id} max working weight improved by {pct_change:.1f}%",
                "explanation": f"Increased from {first_val} kg to {last_val} kg across {len(pts)} recorded training days.",
                "recommended_next_action": "Continue conservative progressive overload while monitoring RPE and recovery.",
            })
        elif pct_change <= -5.0:
            regressions.append({
                **base_insight,
                "category": "regression",
                "finding": f"{ex_id} max working weight declined by {abs(pct_change):.1f}%",
                "explanation": f"Dropped from {first_val} kg to {last_val} kg across {len(pts)} recorded days. Check fatigue, sleep, and recent training load.",
                "recommended_next_action": "Review recovery status and consider a lighter consolidation or deload week before rebuilding load.",
            })
        elif span_days >= 7 and abs(pct_change) < 2.0:
            plateaus.append({
                **base_insight,
                "category": "plateau",
                "finding": f"Potential plateau on {ex_id}",
                "explanation": f"Max weight remained within ±2% ({first_val}–{last_val} kg) over {len(pts)} sessions across {span_days} days.",
                "recommended_next_action": "Try varying rep range, adding 1 accessory set, or taking a brief deload before progressing.",
            })

    completed = [s for s in sessions if s.get("status") == "completed"]
    strengths = [p["finding"] for p in progressions[:3]]
    weaknesses = [r["finding"] for r in regressions[:3]] + [p["finding"] for p in plateaus[:2]]
    if not completed:
        weaknesses.append("Insufficient completed sessions to assess training trends.")

    return {
        "progressions": progressions,
        "plateaus": plateaus,
        "regressions": regressions,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "observations_analyzed": {"sessions": len(completed), "exercises_with_history": len(by_ex_day)},
    }


# =========================================================================
# 4. STATISTICAL FORECASTING ENGINE
# =========================================================================

def generate_forecast(
    points: list[tuple[str, float]],
    metric_name: str,
    unit: str,
    horizon_weeks: int,
    method: str = "auto",
) -> dict:
    """Forecast future metric trajectory with uncertainty interval; returns explicit insufficient_data when n < 3."""
    n = len(points)
    if n < 3:
        return {
            "status": "insufficient_data",
            "metric_name": metric_name,
            "unit": unit,
            "horizon_weeks": horizon_weeks,
            "observation_count": n,
            "method": method,
            "prediction": None,
            "confidence_interval": None,
            "projections": [],
            "limitations": [
                f"At least 3 historical data points are required to generate a forecast (currently {n}).",
                "Forecasts are statistical estimates, never guaranteed outcomes.",
            ],
        }

    ys = [float(y) for _, y in points]
    xs = list(range(n))
    chosen = "linear" if method == "auto" else method

    if chosen == "moving_average":
        window = min(3, n)
        pred_base = sum(ys[-window:]) / window
        slope = 0.0
        residuals = [ys[i] - (sum(ys[max(0, i - window + 1) : i + 1]) / len(ys[max(0, i - window + 1) : i + 1])) for i in range(n)]
    elif chosen == "exponential_smoothing":
        alpha = 0.4
        level = ys[0]
        residuals = []
        for y in ys:
            residuals.append(y - level)
            level = alpha * y + (1 - alpha) * level
        pred_base = level
        slope = (ys[-1] - ys[0]) / max(1, n - 1) * 0.3
    else:
        # Ordinary least squares linear regression
        chosen = "linear"
        mx = sum(xs) / n
        my = sum(ys) / n
        denom = sum((x - mx) ** 2 for x in xs) or 1.0
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / denom
        intercept = my - slope * mx
        residuals = [y - (intercept + slope * x) for x, y in zip(xs, ys)]
        pred_base = intercept + slope * (n - 1)

    res_std = _std(residuals) if len(residuals) >= 2 else abs(ys[-1] * 0.05)
    projections = []
    for step in range(1, horizon_weeks + 1):
        val = max(0.0, pred_base + slope * step)
        margin = 1.96 * res_std * math.sqrt(1.0 + step / max(1, n))
        projections.append({
            "week_ahead": step,
            "predicted_value": round(val, 2),
            "lower_95": round(max(0.0, val - margin), 2),
            "upper_95": round(val + margin, 2),
        })

    final = projections[-1]
    return {
        "status": "ok",
        "metric_name": metric_name,
        "unit": unit,
        "horizon_weeks": horizon_weeks,
        "observation_count": n,
        "input_range": {"start": points[0][0], "end": points[-1][0]},
        "method": chosen,
        "prediction": final["predicted_value"],
        "confidence_interval": {"lower_95": final["lower_95"], "upper_95": final["upper_95"]},
        "projections": projections,
        "limitations": [
            "Statistical projection based strictly on historical trend; assumes comparable training consistency.",
            "Uncertainty grows with longer horizons; this is not a guarantee or medical prediction.",
        ],
    }


# =========================================================================
# 5. TRANSPARENT READINESS ENGINE
# =========================================================================

def compute_readiness(recent_observations: list[dict]) -> dict:
    """Compute a transparent, self-reported readiness indicator with explicit missing inputs & freshness."""
    if not recent_observations:
        return {
            "status": "insufficient_data",
            "score_0_100": None,
            "label": "no_data",
            "contributing_inputs": [],
            "missing_inputs": ["sleep_duration_hours", "perceived_recovery", "fatigue", "soreness", "readiness_score"],
            "data_freshness": "none",
            "note": "No self-reported recovery observations recorded yet. Not a medical measurement.",
        }

    latest = sorted(recent_observations, key=lambda r: str(r.get("observed_at") or ""), reverse=True)[0]
    parts: list[tuple[str, float]] = []
    missing: list[str] = []

    if latest.get("perceived_recovery") is not None:
        parts.append(("perceived_recovery", (float(latest["perceived_recovery"]) / 5.0) * 100.0))
    else:
        missing.append("perceived_recovery")

    if latest.get("fatigue") is not None:
        # Invert fatigue (1 = fresh = 100, 5 = exhausted = 20)
        parts.append(("fatigue_inverted", ((6.0 - float(latest["fatigue"])) / 5.0) * 100.0))
    else:
        missing.append("fatigue")

    if latest.get("soreness") is not None:
        parts.append(("soreness_inverted", ((6.0 - float(latest["soreness"])) / 5.0) * 100.0))
    else:
        missing.append("soreness")

    if latest.get("readiness_score") is not None:
        parts.append(("self_reported_readiness", (float(latest["readiness_score"]) / 5.0) * 100.0))
    else:
        missing.append("readiness_score")

    if latest.get("sleep_duration_hours") is not None:
        sh = float(latest["sleep_duration_hours"])
        sleep_pct = min(100.0, max(20.0, (sh / 8.0) * 100.0))
        parts.append(("sleep_duration_hours", sleep_pct))
    else:
        missing.append("sleep_duration_hours")

    score = round(sum(v for _, v in parts) / len(parts), 1) if parts else None
    label = "ready" if (score or 0) >= 75 else ("moderate" if (score or 0) >= 50 else "recover")
    obs_dt = _parse_dt(latest.get("observed_at"))
    age_h = round((_now() - obs_dt).total_seconds() / 3600.0, 1) if obs_dt else None
    freshness = "fresh" if (age_h is not None and age_h <= 36) else "stale"

    return {
        "status": "ok" if score is not None else "insufficient_data",
        "score_0_100": score,
        "label": label if score is not None else "no_data",
        "contributing_inputs": [name for name, _ in parts],
        "missing_inputs": missing,
        "data_freshness": freshness,
        "latest_observed_at": latest.get("observed_at"),
        "note": "Calculated strictly from self-reported observations. Not a clinical or medical measurement.",
    }


# =========================================================================
# 6. MILESTONES DETECTOR (IDEMPOTENT KEYS)
# =========================================================================

def detect_milestones(
    athlete_id: str,
    completed_sessions: int,
    prs_count: int,
    streak_days: int,
    goals_completed: int,
    assessments_count: int,
) -> list[dict]:
    ts = _now_iso()
    candidates = [
        ("first_workout", "First Completed Workout", "Completed your first tracked session in ATHLETIX AI.", completed_sessions >= 1),
        ("sessions_5", "5 Workouts Completed", "Reached 5 completed training sessions.", completed_sessions >= 5),
        ("sessions_10", "10 Workouts Completed", "Reached double-digit completed workouts.", completed_sessions >= 10),
        ("first_pr", "First Personal Record", "Set your first verified personal record.", prs_count >= 1),
        ("streak_3", "3-Day Training Streak", "Logged completed training across 3 consecutive days.", streak_days >= 3),
        ("streak_7", "7-Day Training Streak", "Logged completed training across 7 consecutive days.", streak_days >= 7),
        ("first_goal_completed", "Goal Achieved", "Completed your first performance goal.", goals_completed >= 1),
        ("first_assessment", "First Movement Assessment", "Completed a biomechanics movement assessment.", assessments_count >= 1),
    ]
    return [
        {
            "athlete_id": athlete_id,
            "milestone_key": key,
            "title": title,
            "description": desc,
            "achieved_at": ts,
        }
        for key, title, desc, ok in candidates
        if ok
    ]
