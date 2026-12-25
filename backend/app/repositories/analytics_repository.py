"""Assessment analytics, always scoped to the athlete. Images and landmarks are never loaded."""
from app.core.config import get_settings
from app.repositories.conversation_repository import _client

POINT_LIMIT = 200
MIN_CONFIDENCE = 0.5
TREND_JOINTS = ("left_knee", "right_knee", "left_hip", "right_hip")
# Records saved before sport and technique were stored all came from the squat analyser.
LEGACY = {"sport": {"$ifNull": ["$sport", "fitness"]}, "technique": {"$ifNull": ["$technique", "squat"]}}

def _count(field, default="unknown"):
    return [{"$group": {"_id": {"$ifNull": [f"${field}", default]}, "count": {"$sum": 1}}},
            {"$sort": {"count": -1, "_id": 1}}]

async def summary(athlete, start=None, end=None, technique=None, tz="UTC"):
    q = {"athlete_id": athlete}
    dates = {op: v for v, op in ((start, "$gte"), (end, "$lt")) if v}
    if dates: q["created_at"] = dates
    pipeline = [{"$match": q}, {"$addFields": LEGACY}]
    facets = {
        "total": [{"$count": "n"}],
        "by_sport": _count("sport"),
        "by_technique": _count("technique"),
        "by_status": _count("status"),
        "by_day": [{"$match": {"created_at": {"$type": "date"}}},
                   {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at", "timezone": tz}},
                               "count": {"$sum": 1}}}, {"$sort": {"_id": 1}}],
        "points": [*([{"$match": {"technique": technique}}] if technique else []),
                   {"$match": {"created_at": {"$type": "date"}}}, {"$sort": {"created_at": -1}}, {"$limit": POINT_LIMIT + 1},
                   {"$project": {"_id": 0, "assessment_id": 1, "created_at": 1, "technique": 1, "status": 1,
                                 "confidence": 1, "angles": 1}}],
    }
    async with _client() as c:
        col = c[get_settings().mongo_db].assessments
        await col.create_index([("athlete_id", 1), ("created_at", 1)])
        out = (await (await col.aggregate([*pipeline, {"$facet": facets}])).to_list())[0]
    points = out.pop("points")
    out["total"] = out["total"][0]["n"] if out["total"] else 0
    out["trend_truncated"] = len(points) > POINT_LIMIT
    out["trends"] = trends(points[:POINT_LIMIT][::-1])
    return out

def _number(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)

def trends(points):
    """One series per technique, so unrelated movements are never joined. Unreliable points are counted, not plotted."""
    out = {}
    for p in points:
        t = out.setdefault(p["technique"], dict(technique=p["technique"], points=[],
                           excluded=dict(not_assessed=0, low_confidence=0, no_measurements=0)))
        angles = p.get("angles") or {}
        joints = {k: angles[k] if _number(angles.get(k)) else None for k in TREND_JOINTS}
        if p.get("status") != "assessed": t["excluded"]["not_assessed"] += 1
        elif not _number(p.get("confidence")) or p["confidence"] < MIN_CONFIDENCE: t["excluded"]["low_confidence"] += 1
        elif all(v is None for v in joints.values()): t["excluded"]["no_measurements"] += 1
        else:
            t["points"].append(dict(assessment_id=p.get("assessment_id"), created_at=p["created_at"],
                                    confidence=p["confidence"], angles=joints))
    return sorted(out.values(), key=lambda t: t["technique"])
