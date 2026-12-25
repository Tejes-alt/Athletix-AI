"""Personalized Training Plan Generator using existing AI model router with strict validation & deterministic fallback."""
import json
import logging
import re
from typing import Any
from app.core.config import get_settings
from app.genai import model_router
from app.schemas.training_arena import (
    AIGeneratedPlanPayload,
    DifficultyLevel,
    ExercisePrescription,
    PlanWorkoutDay,
    TrainingGoal,
    TrainingPlanGenerateRequest,
)
from app.training.periodization import build_phases, select_periodization_strategy

log = logging.getLogger(__name__)

DAY_LABELS = {1: "Monday", 2: "Tuesday", 3: "Wednesday", 4: "Thursday", 5: "Friday", 6: "Saturday", 7: "Sunday"}

INJECTION_PATTERNS = re.compile(
    r"(ignore previous instructions|system prompt|override|drop database|delete all|execute code)",
    re.IGNORECASE,
)


def _sanitize_text(text: str | None) -> str:
    if not text:
        return ""
    cleaned = INJECTION_PATTERNS.sub("[filtered]", text.strip())
    return cleaned[:1000]


def _pick_exercises(
    catalog: list[dict],
    category_prefs: list[str],
    difficulty: DifficultyLevel,
    equipment: list[str] | None,
    restrictions: list[str],
    preferred_ids: list[str],
    limit: int = 5,
) -> list[dict]:
    diff_rank = {"beginner": 1, "intermediate": 2, "advanced": 3}
    max_rank = diff_rank.get(difficulty, 2)
    eq_set = {e.lower() for e in (equipment or []) if e}
    restrict_lower = [r.lower().strip() for r in restrictions if r and r.strip()]

    candidates = []
    for ex in catalog:
        if not ex.get("is_active", True):
            continue
        name_desc = f"{ex.get('name', '')} {ex.get('description', '')} {' '.join(ex.get('primary_muscle_groups', []))}".lower()
        if any(r in name_desc or r == ex.get("exercise_id", "").lower() for r in restrict_lower):
            continue
        if eq_set:
            ex_eq = {e.lower() for e in (ex.get("equipment") or ["bodyweight"])}
            if "bodyweight" not in ex_eq and not (ex_eq & eq_set):
                continue
        score = 0
        if ex.get("exercise_id") in preferred_ids:
            score += 20
        if ex.get("category") in category_prefs:
            score += 10
        ex_rank = diff_rank.get(ex.get("difficulty", "beginner"), 1)
        if ex_rank <= max_rank:
            score += 5
        else:
            score -= 5
        candidates.append((score, ex))

    candidates.sort(key=lambda x: (-x[0], x[1].get("name", "")))
    selected = []
    seen_patterns: set[str] = set()
    for _, ex in candidates:
        pat = ex.get("movement_pattern", "")
        if len(selected) >= limit:
            break
        if pat in seen_patterns and len(candidates) > limit + 3:
            continue
        selected.append(ex)
        seen_patterns.add(pat)
    if len(selected) < min(limit, len(candidates)):
        chosen_ids = {s["exercise_id"] for s in selected}
        for _, ex in candidates:
            if ex["exercise_id"] not in chosen_ids:
                selected.append(ex)
                chosen_ids.add(ex["exercise_id"])
            if len(selected) >= limit:
                break
    return selected


def _to_prescription(ex: dict, order: int, goal: TrainingGoal, experience: DifficultyLevel) -> ExercisePrescription:
    ex_type = ex.get("exercise_type", "strength")
    if ex_type == "cardio":
        return ExercisePrescription(
            exercise_id=ex["exercise_id"],
            exercise_name=ex["name"],
            order=order,
            duration_seconds=1200 if goal == "endurance" else 900,
            distance_meters=3000.0 if ex.get("slug") == "easy-aerobic-run" else None,
            rest_seconds=60,
            target_rpe=5.5 if goal == "endurance" else 7.0,
            notes="Keep posture relaxed and breathing rhythmic.",
        )
    if ex_type == "timed":
        return ExercisePrescription(
            exercise_id=ex["exercise_id"],
            exercise_name=ex["name"],
            order=order,
            sets=3,
            duration_seconds=40 if experience != "beginner" else 30,
            rest_seconds=45,
            target_rpe=6.5,
            notes="Maintain controlled alignment for the full duration.",
        )
    if ex_type == "mobility":
        return ExercisePrescription(
            exercise_id=ex["exercise_id"],
            exercise_name=ex["name"],
            order=order,
            sets=2,
            reps=8,
            rest_seconds=30,
            target_rpe=4.0,
            notes="Move smoothly through a pain-free range.",
        )
    if ex_type == "plyometric":
        return ExercisePrescription(
            exercise_id=ex["exercise_id"],
            exercise_name=ex["name"],
            order=order,
            sets=3,
            reps=5,
            rest_seconds=90,
            target_rpe=7.0,
            notes="Prioritize crisp takeoff and quiet, soft landings.",
        )
    # strength / hypertrophy
    if goal == "strength":
        sets, reps, rest, rpe = (4 if experience != "beginner" else 3), 5, 150, 7.5
    elif goal == "hypertrophy":
        sets, reps, rest, rpe = 3, 10, 90, 7.5
    elif goal in ("power", "speed"):
        sets, reps, rest, rpe = 3, 5, 120, 7.0
    else:
        sets, reps, rest, rpe = 3, 10, 75, 7.0
    return ExercisePrescription(
        exercise_id=ex["exercise_id"],
        exercise_name=ex["name"],
        order=order,
        sets=sets,
        reps=reps,
        rest_seconds=rest,
        target_rpe=rpe,
        notes=ex.get("training_recommendations") or "",
    )


def _deterministic_schedule(
    catalog: list[dict],
    goal: TrainingGoal,
    experience: DifficultyLevel,
    days_per_week: int,
    session_minutes: int,
    equipment: list[str] | None,
    restrictions: list[str],
    preferred_ids: list[str],
    recovery_status: str,
) -> list[PlanWorkoutDay]:
    day_templates = {
        1: [1],
        2: [1, 4],
        3: [1, 3, 5],
        4: [1, 2, 4, 5],
        5: [1, 2, 3, 5, 6],
        6: [1, 2, 3, 4, 5, 6],
        7: [1, 2, 3, 4, 5, 6, 7],
    }
    active_days = set(day_templates.get(days_per_week, [1, 3, 5]))
    ex_per_day = 4 if session_minutes < 40 else (5 if session_minutes <= 60 else 6)
    if recovery_status in ("fatigued", "recovering"):
        ex_per_day = max(3, ex_per_day - 1)

    split_defs = [
        ("Full Body Strength & Core", ["strength", "stability", "mobility"]),
        ("Lower Body & Power", ["strength", "plyometrics", "balance"]),
        ("Upper Body & Conditioning", ["hypertrophy", "strength", "conditioning"]),
        ("Mobility & Aerobic Recovery", ["mobility", "flexibility", "conditioning", "rehab_low_intensity"]),
    ]
    if goal == "endurance":
        split_defs = [
            ("Aerobic Base Run & Mobility", ["conditioning", "mobility", "stability"]),
            ("Runner Strength & Balance", ["strength", "balance", "rehab_low_intensity"]),
            ("Conditioning & Core", ["conditioning", "stability", "flexibility"]),
        ]
    elif goal == "mobility":
        split_defs = [
            ("Hip & Ankle Mobility Flow", ["mobility", "flexibility", "balance"]),
            ("Stability & Low-Intensity Control", ["stability", "rehab_low_intensity", "strength"]),
        ]

    schedule: list[PlanWorkoutDay] = []
    split_idx = 0
    for d in range(1, 8):
        if d not in active_days:
            schedule.append(
                PlanWorkoutDay(
                    day_of_week=d,
                    day_label=DAY_LABELS[d],
                    title="Rest & Active Recovery",
                    focus="recovery",
                    is_recovery_day=True,
                    estimated_minutes=0,
                    exercises=[],
                    notes="Light walking, hydration, and sleep prioritization.",
                )
            )
            continue
        title, cats = split_defs[split_idx % len(split_defs)]
        split_idx += 1
        picked = _pick_exercises(catalog, cats, experience, equipment, restrictions, preferred_ids, limit=ex_per_day)
        prescriptions = [_to_prescription(ex, i, goal, experience) for i, ex in enumerate(picked)]
        schedule.append(
            PlanWorkoutDay(
                day_of_week=d,
                day_label=DAY_LABELS[d],
                title=title,
                focus=goal,
                is_recovery_day=False,
                estimated_minutes=session_minutes,
                exercises=prescriptions,
                notes="Warm up dynamically for 5-8 minutes before starting working sets.",
            )
        )
    return schedule


def _validate_ai_schedule(payload: AIGeneratedPlanPayload, catalog_map: dict[str, dict], restrictions: list[str]) -> AIGeneratedPlanPayload:
    restrict_lower = [r.lower().strip() for r in restrictions if r and r.strip()]
    for day in payload.weekly_schedule:
        if day.is_recovery_day:
            continue
        for ex in day.exercises:
            if ex.exercise_id not in catalog_map:
                raise ValueError(f"AI returned unknown exercise_id: {ex.exercise_id}")
            meta = catalog_map[ex.exercise_id]
            name_desc = f"{meta.get('name', '')} {' '.join(meta.get('primary_muscle_groups', []))}".lower()
            if any(r in name_desc for r in restrict_lower):
                raise ValueError(f"AI selected restricted exercise: {meta.get('name')}")
            ex.exercise_name = meta.get("name", ex.exercise_id)
    return payload


async def generate_training_plan_draft(
    req: TrainingPlanGenerateRequest,
    profile: dict | None,
    recent_assessments: list[dict],
    catalog: list[dict],
    record_usage_fn=None,
) -> dict[str, Any]:
    """Generate a validated, periodized training plan using AI router with safe deterministic fallback."""
    profile = profile or {}
    prefs = profile.get("preferences") or {}

    sport = req.sport or profile.get("primary_sport") or "general"
    goal: TrainingGoal = req.primary_goal or "general_fitness"
    experience: DifficultyLevel = req.experience_level or profile.get("experience_level") or "beginner"
    if experience not in ("beginner", "intermediate", "advanced"):
        experience = "beginner"
    days_per_week = req.days_per_week or profile.get("training_frequency_per_week") or 3
    days_per_week = max(1, min(7, int(days_per_week)))
    session_minutes = req.session_duration_minutes or prefs.get("preferred_session_minutes") or 45
    session_minutes = max(15, min(180, int(session_minutes)))

    equipment = req.available_equipment if req.available_equipment is not None else (prefs.get("available_equipment") or [])
    restrictions = list(set((req.exercise_restrictions or []) + (prefs.get("exercise_restrictions") or [])))
    coach_instructions = _sanitize_text(req.coach_instructions)

    strategy = select_periodization_strategy(experience, goal, req.duration_weeks, req.periodization_strategy)
    phases = build_phases(strategy, req.duration_weeks, goal, experience)

    catalog_map = {ex["exercise_id"]: ex for ex in catalog if ex.get("is_active", True)}
    generation_mode = "deterministic"
    ai_meta: dict[str, Any] = {}
    safety_notes = [
        "Warm up for 5-8 minutes before working sets and stop any movement causing sharp pain.",
        "Adjust loads conservatively based on perceived exertion (RPE) and recovery status.",
        "Training guidance is for athletic preparation only and is not a medical diagnosis.",
    ]
    title = req.title or f"{req.duration_weeks}-Week {sport.title()} {goal.replace('_', ' ').title()} Plan"
    progression_strategy = (
        f"{strategy.title()} periodization across {len(phases)} phases using conservative load/rep progression "
        "and built-in recovery monitoring."
    )
    schedule: list[PlanWorkoutDay] | None = None

    # Attempt AI generation when provider is configured
    s = get_settings()
    if record_usage_fn is None:
        async def _noop(_entry):
            return None
        record_usage_fn = _noop

    try:
        catalog_brief = [
            {"exercise_id": ex["exercise_id"], "name": ex["name"], "category": ex["category"], "difficulty": ex["difficulty"]}
            for ex in catalog[:40]
            if ex.get("is_active", True)
        ]
        prompt = json.dumps(
            {
                "task": "Create a safe, structured weekly training schedule using ONLY exercise_id values from catalog.",
                "sport": sport,
                "goal": goal,
                "experience_level": experience,
                "duration_weeks": req.duration_weeks,
                "days_per_week": days_per_week,
                "session_minutes": session_minutes,
                "equipment": equipment,
                "restrictions": restrictions,
                "recovery_status": req.recovery_status,
                "coach_instructions": coach_instructions,
                "recent_assessment_count": len(recent_assessments),
                "catalog": catalog_brief,
            }
        )
        system = (
            "You are ATHLETIX AI training planner. Return STRICT JSON matching AIGeneratedPlanPayload. "
            "Use ONLY exercise_id values provided in catalog. Respect restrictions. Never diagnose injuries."
        )

        def _parse(text: str) -> AIGeneratedPlanPayload:
            cleaned = text.strip()
            if cleaned.startswith("```"):
                cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL)
            parsed = AIGeneratedPlanPayload.model_validate_json(cleaned)
            return _validate_ai_schedule(parsed, catalog_map, restrictions)

        ai_result, ai_meta = await model_router.generate(
            s, system, prompt, AIGeneratedPlanPayload.model_json_schema(), _parse, record_usage_fn, category="plan_generation"
        )
        title = req.title or ai_result.title
        progression_strategy = ai_result.progression_strategy
        schedule = ai_result.weekly_schedule
        safety_notes = ai_result.safety_notes
        generation_mode = "ai_validated"
    except Exception as exc:
        log.info("AI plan generation unavailable or rejected (%s); using deterministic periodized builder", type(exc).__name__)
        generation_mode = "deterministic_fallback"
        ai_meta = {"fallback_reason": type(exc).__name__}

    if schedule is None:
        schedule = _deterministic_schedule(
            catalog=catalog,
            goal=goal,
            experience=experience,
            days_per_week=days_per_week,
            session_minutes=session_minutes,
            equipment=equipment,
            restrictions=restrictions,
            preferred_ids=req.preferred_exercises,
            recovery_status=req.recovery_status,
        )

    if coach_instructions:
        safety_notes = [*safety_notes, f"Coach note applied: {coach_instructions[:240]}"]

    return {
        "title": title,
        "goal": goal,
        "secondary_goals": list(req.secondary_goals),
        "sport": sport,
        "experience_level": experience,
        "duration_weeks": req.duration_weeks,
        "days_per_week": days_per_week,
        "periodization_strategy": strategy,
        "phases": [p.model_dump() for p in phases],
        "weekly_schedule": [d.model_dump() for d in schedule],
        "progression_strategy": progression_strategy,
        "completion_criteria": f"Complete at least 80% of scheduled sessions across {req.duration_weeks} weeks.",
        "safety_notes": safety_notes,
        "generation_mode": generation_mode,
        "ai_metadata": ai_meta,
        "inputs_used": {
            "from_profile": bool(profile),
            "assessments_considered": len(recent_assessments),
            "restrictions_applied": restrictions,
            "equipment_filter": equipment,
            "recovery_status": req.recovery_status,
        },
    }
