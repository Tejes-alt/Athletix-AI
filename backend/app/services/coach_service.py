import json, uuid
from datetime import datetime, timezone
from app.genai import model_router
from app.genai.structured_output import check_degrees
from app.safety import guard
from app.prompts import coaching as p
from app.repositories import assessment_repository, conversation_repository as repo
from app.rag import kb
from app.schemas.coach import CoachingFeedback
from app.services.compare_service import compare
from app.services.explain_service import record
from app.services import evidence

HISTORY = 8
class NotFound(Exception): pass

async def _assessment(key, athlete):
    found = await assessment_repository.get(key, athlete)
    if not found: raise NotFound("Assessment not found")
    return found

def _blocked(cmp):
    """A backend answer for comparisons the data cannot support, or None when it can be discussed."""
    if not cmp["comparable"]:
        return CoachingFeedback(summary="These two assessments cannot be compared ("
            + ", ".join(cmp["reasons"]).lower() + "). Angles from different movements do not describe the same thing, "
            "so no differences were calculated. Choose two assessments of the same sport and technique.")
    if not any(r["change"] is not None for r in cmp["angles"]):
        return CoachingFeedback(summary="There are not enough measurements to compare these assessments: "
            "no joint was measured in both photos. This does not show that anything changed.",
            coaching_cues=["Retake from a true side view with shoulders, hips, knees and ankles in frame."])
    return None

async def chat(s, athlete, req):
    now = datetime.now(timezone.utc)
    old = None
    if req.conversation_id:
        old = await repo.get(req.conversation_id, athlete, limit=HISTORY)
        if not old: raise NotFound("Conversation not found")
    assessment = comparison = None
    if req.assessment_id:
        found = await _assessment(req.assessment_id, athlete)
        assessment = {k: found.get(k) for k in ("technique", "status", "angles", "confidence", "positives", "concerns", "limitations")}
    if req.compare_ids:
        comparison = compare(*[await _assessment(k, athlete) for k in req.compare_ids])
        for side in ("earlier", "later"):
            comparison[side]["created_at"] = comparison[side]["created_at"].isoformat()
    sport = old["sport"] if old else req.sport
    level, note = guard.notes(req.message)
    result = _blocked(comparison) if comparison else None
    meta = {}
    sources = []

    if result is None:
        athlete_profile = None
        try:
            from app.services import profile_service
            athlete_profile = await profile_service.build_athlete_context(athlete)
        except Exception:
            athlete_profile = None
        data = dict(sport=sport, athlete_profile=athlete_profile, assessment=assessment, message=req.message,
                    history=[{"role": m["role"], "content": evidence.MARK.sub("", m["content"])[:1500]} for m in (old["messages"] if old else [])])
        schema = CoachingFeedback.model_json_schema()
        system = p.SYSTEM.replace("{schema}", json.dumps(schema))
        allowed = []
        if comparison:
            data["comparison"] = comparison
            system += p.COMPARISON
            allowed = [v for r in comparison["angles"] for v in (r["earlier"], r["later"],
                       None if r["change"] is None else abs(r["change"]))]

        sources = await kb.retrieve(req.message, viewer=athlete)
        if sources:
            data["sources"] = [{"id": x["id"], "text": x["text"]} for x in sources]
            system += p.GROUNDED

        def parse(t):
            guard.reject_leak(s, system, t)
            out = CoachingFeedback.model_validate_json((t or "").strip().removeprefix("```json").removesuffix("```"))
            guard.reject_dangerous(out.model_dump())
            if comparison:
                guard.reject_progress_claims(out.model_dump())
                check_degrees(" ".join(str(v) for v in out.model_dump().values()), allowed)
            evidence.check(out, sources)
            return out

        result, meta = await model_router.generate(s, system, guard.wrap(data), schema, parse,
            lambda row: record(s, row | {"athlete_id": athlete, "prompt_version": p.VERSION}))

    if note: result.safety_notes = [note, *result.safety_notes][:8]
    if level in ("urgent", "risky"): result.exercises = []
    result = evidence.build(result, sources)
    key = req.conversation_id or str(uuid.uuid4())
    reply = dict(role="assistant", content=result.summary, feedback=result.model_dump(), status="ok",
                 timestamp=datetime.now(timezone.utc), **meta)
    if comparison: reply["comparison"] = comparison
    await repo.append(key, athlete, dict(title=req.message[:60], sport=sport, created_at=now),
                      [dict(role="user", content=req.message, timestamp=now), reply],
                      req.compare_ids or req.assessment_id)
    return dict(conversation_id=key, message=reply)
