import json, logging
from datetime import datetime, timezone
from pymongo import AsyncMongoClient
from app.genai import model_router
from app.safety import guard
from app.genai.structured_output import TechniqueExplanation, parse
from app.prompts import technique_analysis as p

log = logging.getLogger(__name__)

async def record(s, row):
    try:
        async with AsyncMongoClient(s.mongo_uri, serverSelectionTimeoutMS=800) as c:
            await c[s.mongo_db].model_usage.insert_one({"prompt_version": p.VERSION} | row | {"created_at": datetime.now(timezone.utc)})
    except Exception as e:
        log.warning("Usage not saved: %s", type(e).__name__)

async def explain(s, a, athlete):
    data = {k: a.get(k) for k in ("sport", "technique", "status", "angles", "confidence", "positives", "concerns", "limitations")}
    data["detected_landmarks"] = [k for k, v in a["landmarks"].items() if v["detected"]]
    data["visibility"] = {k: round(v["visibility"], 2) for k, v in a["landmarks"].items() if v["detected"]}
    data["image_warnings"] = a["image"]["warnings"]
    schema = TechniqueExplanation.model_json_schema()
    system = p.SYSTEM.replace("{schema}", json.dumps(schema))

    def checked(t):
        guard.reject_leak(s, system, t)
        out = parse(t, a["angles"])
        guard.reject_dangerous(out.model_dump())
        return out

    result, meta = await model_router.generate(s, system,
        guard.wrap(data), schema, checked, lambda row: record(s, row | {"athlete_id": athlete}), category="explain")
    return dict(assessment_id=a["assessment_id"], measurements=a["angles"], explanation=result.model_dump(), **meta)
