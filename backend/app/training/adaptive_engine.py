"""Deterministic, explainable Adaptive Training Engine with configurable safety thresholds.

Never diagnoses injuries or claims biomechanics findings establish a medical condition.
Never silently mutates an active plan — produces explainable recommendations awaiting human approval.
"""
from dataclasses import dataclass
from datetime import datetime, timezone
import re
import uuid


@dataclass(frozen=True)
class AdaptiveThresholds:
    """Configurable progression and safety thresholds (documented for operators and coaches)."""
    # Progression limits
    upper_body_max_increment_kg: float = 2.5
    lower_body_max_increment_kg: float = 5.0
    max_load_increase_pct: float = 0.05  # Conservative 5% single-step increase
    load_reduction_pct: float = 0.10  # 10% deload step when fatigued or struggling

    # Performance & exertion triggers
    progression_min_completion_rate: float = 0.95
    progression_max_avg_rpe: float = 7.5
    high_rpe_threshold: float = 8.5
    low_completion_threshold: float = 0.75

    # Fatigue & recovery triggers
    high_fatigue_score: int = 4  # 1-5 scale (4-5 = high fatigue)
    low_recovery_score: int = 2  # 1-5 scale (1-2 = poor recovery)
    missed_sessions_schedule_trigger: int = 2

    # Confidence scores
    rule_confidence_high: float = 0.9
    rule_confidence_medium: float = 0.75


DEFAULT_THRESHOLDS = AdaptiveThresholds()

LOWER_BODY_PATTERNS = {"squat", "hinge", "lunge", "plyometric"}
SERIOUS_PAIN_RE = re.compile(
    r"\b(sharp pain|severe pain|shooting pain|numbness|tingling|popping|tear|swelling|dizziness|chest pain|faint|unable to walk)\b",
    re.IGNORECASE,
)


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _round_to_plate(weight: float, step: float = 2.5) -> float:
    return round(round(weight / step) * step, 2)


def _make_rec(
    athlete_id: str,
    plan_id: str | None,
    session_id: str | None,
    rec_type: str,
    title: str,
    reason: str,
    original_prescription: dict,
    proposed_prescription: dict,
    supporting_data: dict,
    confidence: float,
    exercise_id: str | None = None,
    exercise_name: str | None = None,
) -> dict:
    return {
        "recommendation_id": f"rec-{uuid.uuid4().hex[:12]}",
        "athlete_id": athlete_id,
        "plan_id": plan_id,
        "session_id": session_id,
        "exercise_id": exercise_id,
        "exercise_name": exercise_name,
        "recommendation_type": rec_type,
        "title": title,
        "reason": reason,
        "original_prescription": original_prescription,
        "proposed_prescription": proposed_prescription,
        "supporting_data": supporting_data,
        "confidence": round(confidence, 2),
        "rule_engine_version": "stage3.v1",
        "medical_diagnosis": False,
        "status": "pending",
        "decision_reason": None,
        "decided_by": None,
        "decided_at": None,
        "created_at": _now_iso(),
        "updated_at": _now_iso(),
    }


def evaluate_session_and_generate_recommendations(
    athlete_id: str,
    session: dict,
    recorded_sets: list[dict],
    feedback: dict | None = None,
    exercise_meta_map: dict[str, dict] | None = None,
    missed_sessions_recent: int = 0,
    thresholds: AdaptiveThresholds = DEFAULT_THRESHOLDS,
) -> list[dict]:
    """Evaluate a completed workout deterministically and return explainable recommendations."""
    recs: list[dict] = []
    exercise_meta_map = exercise_meta_map or {}
    plan_id = session.get("plan_id")
    session_id = session.get("session_id")
    feedback = feedback or {}

    fatigue = feedback.get("fatigue_score")
    recovery = feedback.get("recovery_score")
    pain_reported = bool(feedback.get("pain_reported"))
    pain_notes = str(feedback.get("pain_notes") or "")
    session_notes = str(session.get("notes") or "")
    combined_notes = f"{pain_notes} {session_notes}".strip()

    # 1. Safety-first: pain or concerning symptom reporting
    if pain_reported or SERIOUS_PAIN_RE.search(combined_notes):
        recs.append(
            _make_rec(
                athlete_id=athlete_id,
                plan_id=plan_id,
                session_id=session_id,
                rec_type="stop_exercise_safety",
                title="Pause aggravating movement and seek qualified evaluation",
                reason=(
                    "Pain or concerning symptoms were reported during this session. Stop any aggravating exercise "
                    "immediately and consult a qualified healthcare or sports-medicine professional before resuming. "
                    "This is general safety guidance, not a medical diagnosis."
                ),
                original_prescription={"status": "active_progression"},
                proposed_prescription={"status": "pause_aggravating_exercise", "action": "consult_professional"},
                supporting_data={"pain_reported": pain_reported, "notes_flagged": bool(SERIOUS_PAIN_RE.search(combined_notes))},
                confidence=thresholds.rule_confidence_high,
            )
        )
        # Never push load increases when pain is reported
        return recs

    # Compute session-level stats
    planned_exercises = session.get("exercises") or []
    sets_by_ex: dict[str, list[dict]] = {}
    for s in recorded_sets:
        sets_by_ex.setdefault(s["exercise_id"], []).append(s)

    completed_sets = [s for s in recorded_sets if s.get("completed") and not s.get("skipped")]
    planned_set_total = sum(int(ex.get("sets") or 1) for ex in planned_exercises)
    completion_rate = round(len(completed_sets) / planned_set_total, 2) if planned_set_total > 0 else 1.0
    rpe_vals = [float(s["rpe"]) for s in completed_sets if s.get("rpe") is not None]
    avg_rpe = round(sum(rpe_vals) / len(rpe_vals), 2) if rpe_vals else None

    excessive_fatigue = (
        (fatigue is not None and fatigue >= thresholds.high_fatigue_score)
        or (recovery is not None and recovery <= thresholds.low_recovery_score)
    )

    # 2. Fatigue / Recovery guard — recommend recovery or volume reduction
    if excessive_fatigue:
        recs.append(
            _make_rec(
                athlete_id=athlete_id,
                plan_id=plan_id,
                session_id=session_id,
                rec_type="add_recovery",
                title="Prioritize recovery and avoid load increases",
                reason=(
                    f"Reported fatigue ({fatigue}/5) or recovery ({recovery}/5) indicates elevated strain. "
                    "Hold off on weight increases and add extra recovery or a lighter technique session."
                ),
                original_prescription={"intensity": "planned", "recovery_buffer_days": 0},
                proposed_prescription={"intensity": "reduced_10pct", "recovery_buffer_days": 1},
                supporting_data={"fatigue_score": fatigue, "recovery_score": recovery, "avg_rpe": avg_rpe},
                confidence=thresholds.rule_confidence_high,
            )
        )

    # 3. Low completion rate — recommend volume reduction
    if completion_rate < thresholds.low_completion_threshold and planned_set_total >= 3:
        recs.append(
            _make_rec(
                athlete_id=athlete_id,
                plan_id=plan_id,
                session_id=session_id,
                rec_type="reduce_volume",
                title="Reduce session volume temporarily",
                reason=(
                    f"Only {int(completion_rate * 100)}% of planned sets were completed "
                    f"(below the {int(thresholds.low_completion_threshold * 100)}% threshold). "
                    "Trimming 1 set per primary movement can improve consistency and recovery."
                ),
                original_prescription={"planned_sets_total": planned_set_total},
                proposed_prescription={"suggested_sets_total": max(1, int(round(planned_set_total * 0.75)))},
                supporting_data={"completion_rate": completion_rate, "completed_sets": len(completed_sets)},
                confidence=thresholds.rule_confidence_medium,
            )
        )

    # 4. Missed sessions trigger — schedule adjustment
    if missed_sessions_recent >= thresholds.missed_sessions_schedule_trigger:
        recs.append(
            _make_rec(
                athlete_id=athlete_id,
                plan_id=plan_id,
                session_id=session_id,
                rec_type="adjust_schedule",
                title="Adjust weekly schedule for better adherence",
                reason=(
                    f"{missed_sessions_recent} recent sessions were missed or skipped. "
                    "Shifting to one fewer weekly session or spacing training days evenly can improve adherence."
                ),
                original_prescription={"missed_sessions_recent": missed_sessions_recent},
                proposed_prescription={"recommendation": "consolidate_weekly_frequency"},
                supporting_data={"missed_sessions_recent": missed_sessions_recent},
                confidence=thresholds.rule_confidence_medium,
            )
        )

    # 5. Per-exercise conservative load progression or reduction
    for ex in planned_exercises:
        ex_id = ex.get("exercise_id")
        if not ex_id:
            continue
        ex_sets = [s for s in sets_by_ex.get(ex_id, []) if s.get("completed") and not s.get("skipped")]
        if not ex_sets:
            continue
        planned_sets = int(ex.get("sets") or len(ex_sets))
        planned_reps = ex.get("reps")
        planned_weight = ex.get("weight_kg")
        ex_name = ex.get("exercise_name") or (exercise_meta_map.get(ex_id) or {}).get("name") or ex_id
        pattern = (exercise_meta_map.get(ex_id) or {}).get("movement_pattern", "push")

        ex_rpes = [float(s["rpe"]) for s in ex_sets if s.get("rpe") is not None]
        ex_avg_rpe = round(sum(ex_rpes) / len(ex_rpes), 2) if ex_rpes else avg_rpe
        weights = [float(s["actual_weight_kg"]) for s in ex_sets if s.get("actual_weight_kg") is not None]
        reps_done = [int(s["actual_reps"]) for s in ex_sets if s.get("actual_reps") is not None]

        if not weights:
            continue
        base_weight = max(weights)
        if base_weight <= 0:
            continue

        all_sets_done = len(ex_sets) >= planned_sets
        hit_target_reps = (planned_reps is None) or (len(reps_done) >= planned_sets and all(r >= planned_reps for r in reps_done))

        # High exertion or struggling -> reduce or maintain load
        if (ex_avg_rpe is not None and ex_avg_rpe >= thresholds.high_rpe_threshold) or (
            planned_reps and reps_done and min(reps_done) < max(1, planned_reps - 2)
        ):
            reduced = max(0.0, _round_to_plate(base_weight * (1.0 - thresholds.load_reduction_pct)))
            recs.append(
                _make_rec(
                    athlete_id=athlete_id,
                    plan_id=plan_id,
                    session_id=session_id,
                    rec_type="reduce_load",
                    title=f"Ease load on {ex_name}",
                    reason=(
                        f"Average RPE was {ex_avg_rpe or 'elevated'} or reps fell short of target ({planned_reps}). "
                        f"A conservative 10% reduction to {reduced} kg supports clean technique and recovery."
                    ),
                    original_prescription={"exercise_id": ex_id, "weight_kg": planned_weight or base_weight, "reps": planned_reps, "sets": planned_sets},
                    proposed_prescription={"exercise_id": ex_id, "weight_kg": reduced, "reps": planned_reps, "sets": planned_sets},
                    supporting_data={"avg_rpe": ex_avg_rpe, "completed_sets": len(ex_sets), "planned_sets": planned_sets, "reps_done": reps_done},
                    confidence=thresholds.rule_confidence_medium,
                    exercise_id=ex_id,
                    exercise_name=ex_name,
                )
            )
            continue

        # Strong completion + moderate RPE + NO excessive fatigue -> conservative load increase
        if (
            not excessive_fatigue
            and all_sets_done
            and hit_target_reps
            and (ex_avg_rpe is None or ex_avg_rpe <= thresholds.progression_max_avg_rpe)
        ):
            cap = thresholds.lower_body_max_increment_kg if pattern in LOWER_BODY_PATTERNS else thresholds.upper_body_max_increment_kg
            raw_inc = min(cap, max(1.25, base_weight * thresholds.max_load_increase_pct))
            next_weight = _round_to_plate(base_weight + raw_inc, step=2.5 if base_weight >= 20 else 1.25)
            if next_weight <= base_weight:
                next_weight = round(base_weight + 2.5, 2)
            # Enforce absolute safety cap
            max_allowed = round(base_weight + cap, 2)
            next_weight = min(next_weight, max_allowed)
            recs.append(
                _make_rec(
                    athlete_id=athlete_id,
                    plan_id=plan_id,
                    session_id=session_id,
                    rec_type="increase_load",
                    title=f"Progress {ex_name} load conservatively",
                    reason=(
                        f"All {planned_sets} sets met target reps at {base_weight} kg with controlled exertion "
                        f"(avg RPE {ex_avg_rpe if ex_avg_rpe is not None else 'not logged'}). "
                        f"A conservative step to {next_weight} kg keeps progression sustainable."
                    ),
                    original_prescription={"exercise_id": ex_id, "weight_kg": planned_weight or base_weight, "reps": planned_reps, "sets": planned_sets},
                    proposed_prescription={"exercise_id": ex_id, "weight_kg": next_weight, "reps": planned_reps, "sets": planned_sets},
                    supporting_data={
                        "avg_rpe": ex_avg_rpe,
                        "completion_rate": 1.0,
                        "base_weight_kg": base_weight,
                        "increment_kg": round(next_weight - base_weight, 2),
                        "cap_kg": cap,
                    },
                    confidence=thresholds.rule_confidence_high if ex_avg_rpe is not None else thresholds.rule_confidence_medium,
                    exercise_id=ex_id,
                    exercise_name=ex_name,
                )
            )
        elif not excessive_fatigue and all_sets_done:
            recs.append(
                _make_rec(
                    athlete_id=athlete_id,
                    plan_id=plan_id,
                    session_id=session_id,
                    rec_type="maintain_load",
                    title=f"Maintain load on {ex_name}",
                    reason=(
                        f"Session execution was solid at {base_weight} kg. Consolidating this load for another session "
                        "builds stability before stepping up."
                    ),
                    original_prescription={"exercise_id": ex_id, "weight_kg": planned_weight or base_weight, "reps": planned_reps, "sets": planned_sets},
                    proposed_prescription={"exercise_id": ex_id, "weight_kg": base_weight, "reps": planned_reps, "sets": planned_sets},
                    supporting_data={"avg_rpe": ex_avg_rpe, "reps_done": reps_done},
                    confidence=thresholds.rule_confidence_medium,
                    exercise_id=ex_id,
                    exercise_name=ex_name,
                )
            )

    return recs
