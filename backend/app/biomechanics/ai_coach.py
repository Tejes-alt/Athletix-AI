"""AI Biomechanics Coach reusing existing model_router with strict validation & grounded fallback."""
import json
import logging
import re
from typing import Any
from app.core.config import get_settings
from app.genai import model_router
from app.schemas.biomechanics import AIBiomechanicsExplanation

log = logging.getLogger(__name__)


async def explain_assessment(assessment: dict[str, Any], record_usage_fn=None) -> dict[str, Any]:
    if record_usage_fn is None:
        async def _noop(_entry):
            return None
        record_usage_fn = _noop

    system = (
        "You are ATHLETIX AI Biomechanics Coach. Return STRICT JSON matching AIBiomechanicsExplanation. "
        "Explain ONLY the observed measurements provided. Never invent joint angles, override CV confidence, "
        "diagnose medical conditions, or prescribe rehabilitation."
    )
    prompt = json.dumps(
        {
            "exercise": assessment.get("exercise"),
            "sport_id": assessment.get("sport_id"),
            "camera_view": assessment.get("camera_view"),
            "model_status": assessment.get("model_status"),
            "rep_analysis": assessment.get("rep_analysis"),
            "joint_summary": assessment.get("joint_summary"),
            "movement_patterns": assessment.get("movement_patterns"),
            "limitations": assessment.get("limitations"),
        },
        default=str,
    )[:5000]

    def _parse(text: str) -> AIBiomechanicsExplanation:
        cleaned = text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", cleaned, flags=re.DOTALL)
        return AIBiomechanicsExplanation.model_validate_json(cleaned)

    try:
        res, meta = await model_router.generate(
            get_settings(), system, prompt, AIBiomechanicsExplanation.model_json_schema(), _parse, record_usage_fn, category="biomechanics_explain"
        )
        return {**res.model_dump(), "generation_mode": "ai_validated", "ai_metadata": meta}
    except Exception as exc:
        log.info("AI biomechanics explanation unavailable (%s); using grounded deterministic summary", type(exc).__name__)

    rep_info = assessment.get("rep_analysis") or {}
    patterns = assessment.get("movement_patterns") or []
    joint_summary = assessment.get("joint_summary") or {}
    model_status = assessment.get("model_status", "unknown")

    if model_status == "pose_model_unavailable":
        summary = (
            f"Video metadata and quality checks completed for {assessment.get('exercise', 'this movement')}, "
            "but the MediaPipe pose-estimation runtime is not installed in this environment so joint angles were not fabricated."
        )
    else:
        summary = (
            f"Observed {rep_info.get('rep_count', 0)} repetition(s) for {assessment.get('exercise', 'movement')} "
            f"with ROM {rep_info.get('rom_deg', 'unavailable')}°."
        )

    strengths = []
    if (rep_info.get("tempo_consistency_pct") or 0) >= 80:
        strengths.append(f"Consistent repetition tempo ({rep_info['tempo_consistency_pct']}%).")
    if assessment.get("camera_view_optimal"):
        strengths.append(f"Recommended camera view ('{assessment.get('camera_view')}') was used.")

    improvements = [p["title"] for p in patterns]
    recs = (
        ["Install MediaPipe on the processing worker to extract pose landmarks and joint-angle trajectories."]
        if model_status == "pose_model_unavailable"
        else (
            ["Focus on controlled tempo and confirm clean framing before progressing training load."]
            if patterns
            else ["Maintain current movement control and continue tracking consistency across sessions."]
        )
    )

    out = AIBiomechanicsExplanation(
        summary=summary,
        observed_strengths=strengths,
        movement_observations=[p["explanation"] for p in patterns],
        supporting_measurements={
            "rep_count": rep_info.get("rep_count", 0),
            "rom_deg": rep_info.get("rom_deg"),
            "joints_measured": list(joint_summary.keys()),
        },
        potential_improvement_areas=improvements,
        recommendations=recs,
        confidence="low" if model_status == "pose_model_unavailable" else "medium",
        limitations=list(assessment.get("limitations") or ["2D single-camera footage has perspective limitations."]),
        safety_notes=[
            "Video observations are for athletic technique review only and are not a medical diagnosis.",
            "Stop any movement that causes sharp pain and consult a qualified professional.",
        ],
    )
    return {**out.model_dump(), "generation_mode": "deterministic_fallback", "ai_metadata": {}}
