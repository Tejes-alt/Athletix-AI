import json, uuid
from datetime import datetime, timezone
from app.genai import model_router
from app.safety import guard
from app.prompts import coaching as p
from app.repositories import assessment_repository, conversation_repository as repo
from app.schemas.coach import CoachingFeedback
from app.services.explain_service import record

HISTORY = 8
class NotFound(Exception): pass

async def chat(s, athlete, req):
    now = datetime.now(timezone.utc)
    old = None
    if req.conversation_id:
        old = await repo.get(req.conversation_id, athlete, limit=HISTORY)
        if not old: raise NotFound("Conversation not found")
    assessment = None
    if req.assessment_id:
        found = await assessment_repository.get(req.assessment_id, athlete)
        if not found: raise NotFound("Assessment not found")
        assessment = {k: found.get(k) for k in ("technique", "status", "angles", "confidence", "positives", "concerns", "limitations")}
    sport = old["sport"] if old else req.sport
    data = dict(sport=sport, assessment=assessment, message=req.message,
                history=[{"role": m["role"], "content": m["content"][:1500]} for m in (old["messages"] if old else [])])
    schema = CoachingFeedback.model_json_schema()
    system = p.SYSTEM.replace("{schema}", json.dumps(schema))

    def parse(t):
        guard.reject_leak(s, system, t)
        out = CoachingFeedback.model_validate_json((t or "").strip().removeprefix("```json").removesuffix("```"))
        guard.reject_dangerous(out.model_dump())
        return out

    result, meta = await model_router.generate(s, system, guard.wrap(data), schema, parse,
        lambda row: record(s, row | {"athlete_id": athlete, "prompt_version": p.VERSION}))
    level, note = guard.notes(req.message)
    if note: result.safety_notes = [note, *result.safety_notes][:8]
    if level in ("urgent", "risky"): result.exercises = []
    key = req.conversation_id or str(uuid.uuid4())
    reply = dict(role="assistant", content=result.summary, feedback=result.model_dump(), status="ok",
                 timestamp=datetime.now(timezone.utc), **meta)
    await repo.append(key, athlete, dict(title=req.message[:60], sport=sport, created_at=now),
                      [dict(role="user", content=req.message, timestamp=now), reply], req.assessment_id)
    return dict(conversation_id=key, message=reply)
