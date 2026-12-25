"""Usage queries, always scoped to the athlete."""
from app.core.config import get_settings
from app.repositories.conversation_repository import _client

FIELDS = (
    "request_id", "category", "provider", "model", "status",
    "input_tokens", "output_tokens", "duration_ms", "fallback",
    "retry_count", "created_at",
)


def match(athlete, f):
    q = {"athlete_id": athlete} | {k: f[k] for k in ("provider", "model", "status") if f.get(k)}
    dates = {op: f[k] for k, op in (("start", "$gte"), ("end", "$lt")) if f.get(k)}
    return q | ({"created_at": dates} if dates else {})


async def listing(athlete, f, limit, skip):
    async with _client() as c:
        col = c[get_settings().mongo_db].model_usage
        await col.create_index([("athlete_id", 1), ("created_at", -1)])
        await col.create_index("request_id", unique=True, sparse=True)
        q = match(athlete, f)
        items = await col.find(q, {"_id": 0} | dict.fromkeys(FIELDS, 1)).sort([("created_at", -1), ("_id", -1)]).skip(skip).limit(limit).to_list()
        return dict(items=items, total=await col.count_documents(q))


async def summary(athlete, f, tz="UTC"):
    count = lambda cond: {"$sum": {"$cond": [cond, 1, 0]}}
    totals = {
        "_id": None,
        "requests": {"$sum": 1},
        "successful": count({"$eq": ["$status", "ok"]}),
        "failed": count({"$ne": ["$status", "ok"]}),
        "fallbacks": count("$fallback"),
        "retries": {"$sum": {"$ifNull": ["$retry_count", 0]}},
        "input_tokens": {"$sum": "$input_tokens"},
        "output_tokens": {"$sum": "$output_tokens"},
        "missing_input": count({"$not": [{"$isNumber": "$input_tokens"}]}),
        "missing_output": count({"$not": [{"$isNumber": "$output_tokens"}]}),
        "missing_token_data": count({"$not": [{"$and": [{"$isNumber": "$input_tokens"}, {"$isNumber": "$output_tokens"}]}]}),
        "average_ms": {"$avg": "$duration_ms"},
        "min_ms": {"$min": "$duration_ms"},
        "max_ms": {"$max": "$duration_ms"},
    }
    by = lambda k: [{"$group": {"_id": {"$ifNull": [f"${k}", "unknown"]}, "requests": {"$sum": 1}}}, {"$sort": {"requests": -1, "_id": 1}}]
    async with _client() as c:
        cur = await c[get_settings().mongo_db].model_usage.aggregate([
            {"$match": match(athlete, f)},
            {"$facet": {
                "totals": [{"$group": totals}],
                "by_day": [
                    {"$match": {"created_at": {"$type": "date"}}},
                    {"$group": {"_id": {"$dateToString": {"format": "%Y-%m-%d", "date": "$created_at", "timezone": tz}}, "requests": {"$sum": 1}}},
                    {"$sort": {"_id": 1}},
                ],
                "by_provider": by("provider"),
                "by_model": by("model"),
                "failures": [{"$match": {"status": {"$ne": "ok"}}}, *by("status")],
            }},
        ])
        out = (await cur.to_list())[0]
    if not out["totals"]:
        out["totals"] = [
            dict.fromkeys(("requests", "successful", "failed", "fallbacks", "retries", "missing_input", "missing_output", "missing_token_data"), 0)
            | dict(input_tokens=None, output_tokens=None, total_tokens=None, average_ms=None, min_ms=None, max_ms=None, success_rate=None)
        ]
        return out
    for t in out["totals"]:
        for side in ("input", "output"):
            if t[f"missing_{side}"] == t["requests"]:
                t[f"{side}_tokens"] = None
        parts = (t["input_tokens"], t["output_tokens"])
        t["total_tokens"] = None if parts == (None, None) else sum(p or 0 for p in parts)
        t["success_rate"] = round(t["successful"] / t["requests"], 4) if t["requests"] > 0 else None
    return out
