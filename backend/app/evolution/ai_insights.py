"""Grounded AI Athlete Insights generator using existing model_router abstraction with strict validation & deterministic fallback."""
import json
import logging
import re
from typing import Any
from app.core.config import get_settings
from app.genai import model_router
from app.schemas.evolution import AIInsightOutput

log = logging.getLogger(__name__)


async def generate_athlete_insight(
    focus: str,
    context: dict[str, Any],
    record_usage_fn=None,
) -> dict[str, Any]:
    """Generate a structured, evidence-grounded insight. Never invents measurements or diagnoses injuries."""
    if record_usage_fn is None:
        async def _noop(_entry):
            return None
        record_usage_fn = _noop

    twin = context.get("digital_twin") or {}
    intel = context.get("intelligence") or {}
    readiness = context.get("readiness") or {}
    goals = context.get("goals") or []
    sessions_30d = ((twin.get("dimensions") or {}).get("training_behavior") or {}).get("completed_sessions_30d", 0)
    weekly_vol = ((twin.get("dimensions") or {}).get("training_behavior") or {}).get("weekly_volume_kg_30d", 0)
    consistency = ((twin.get("dimensions") or {}).get("training_behavior") or {}).get("consistency_score")

    system = (
        "You are ATHLETIX AI Performance Intelligence analyst. Return STRICT JSON matching AIInsightOutput. "
        "Base every statement strictly on the provided JSON context. Never invent measurements, history, or medical diagnoses."
    )
    prompt = json.dumps({"focus": focus, "context": context}, default=str)[:6000]

    def _parse(text: str) -> AIInsightOutput:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL)
        return AIInsightOutput.model_validate_json(cleaned)

    try:
        ai_res, meta = await model_router.generate(
            get_settings(), system, prompt, AIInsightOutput.model_json_schema(), _parse, record_usage_fn, category="evolution_insight"
        )
        return {**ai_res.model_dump(), "generation_mode": "ai_validated", "ai_metadata": meta, "focus": focus}
    except Exception as exc:
        log.info("AI insight unavailable (%s); using deterministic grounded summary", type(exc).__name__)

    # Deterministic grounded fallback — uses strictly verified context numbers
    positives = list(intel.get("strengths") or [])
    if sessions_30d > 0 and not positives:
        positives.append(f"Completed {sessions_30d} training sessions in the last 30 days ({weekly_vol} kg/week average volume).")
    if readiness.get("score_0_100") is not None and readiness["score_0_100"] >= 75:
        positives.append(f"Self-reported readiness is favorable ({readiness['score_0_100']}/100).")

    attention = list(intel.get("weaknesses") or [])
    if sessions_30d == 0:
        attention.append("No completed workouts recorded in the last 30 days — log sessions to unlock trends and forecasts.")
    if readiness.get("status") == "insufficient_data":
        attention.append("No recent recovery observations recorded; adding optional daily check-ins improves readiness clarity.")

    evidence = [
        f"Sessions (30d): {sessions_30d}",
        f"Weekly volume (30d avg): {weekly_vol} kg",
        f"Consistency score: {consistency if consistency is not None else 'insufficient_data'}",
        f"Active goals tracked: {len(goals)}",
        f"Digital Twin confidence: {twin.get('confidence', 'low')}",
    ]
    recommendations = []
    if sessions_30d == 0:
        recommendations.append("Complete your first scheduled workout in the Training Arena to establish a baseline.")
    elif intel.get("regressions"):
        recommendations.append("Prioritize recovery and verify fatigue before increasing load on declining exercises.")
    elif intel.get("plateaus"):
        recommendations.append("Consider small rep-range variation or a brief deload week to break through potential plateaus.")
    else:
        recommendations.append("Maintain consistent training frequency and continue conservative progression.")

    summary = (
        f"Based on {sessions_30d} completed session(s) in the last 30 days "
        f"and Digital Twin confidence '{twin.get('confidence', 'low')}', "
        + ("your performance shows positive momentum." if intel.get("progressions") else "keep building consistent historical observations for sharper insights.")
    )

    out = AIInsightOutput(
        summary=summary,
        positive_developments=positives[:6],
        areas_requiring_attention=attention[:6],
        evidence=evidence,
        relevant_measurements={
            "completed_sessions_30d": sessions_30d,
            "weekly_volume_kg_30d": weekly_vol,
            "consistency_score": consistency,
            "readiness_score_0_100": readiness.get("score_0_100"),
        },
        recommendations=recommendations,
        confidence=twin.get("confidence", "low") if twin.get("confidence") in ("low", "medium", "high") else "low",
        limitations=[
            "Generated deterministically from recorded database metrics (no external LLM call).",
            "Does not constitute medical advice or clinical diagnosis.",
        ],
    )
    return {**out.model_dump(), "generation_mode": "deterministic_fallback", "ai_metadata": {}, "focus": focus}
