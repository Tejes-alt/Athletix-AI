"""Every query is scoped to the athlete."""
from pymongo import AsyncMongoClient
from app.core.config import get_settings

def _client():
    return AsyncMongoClient(get_settings().mongo_uri, serverSelectionTimeoutMS=1500, tz_aware=True)

async def get(key, athlete, limit=50, skip=0):
    """skip counts back from the newest message."""
    async with _client() as c:
        d = await c[get_settings().mongo_db].conversations.find_one(
            {"conversation_id": key, "athlete_id": athlete}, {"_id": 0})
    if d:
        end = max(len(d["messages"]) - skip, 0)
        d["total_messages"], d["messages"] = len(d["messages"]), d["messages"][max(end - limit, 0):end]
    return d

async def append(key, athlete, on_insert, messages, assessment_ids):
    update = {"$setOnInsert": on_insert, "$set": {"updated_at": messages[-1]["timestamp"]},
              "$push": {"messages": {"$each": messages, "$slice": -200}}}
    if isinstance(assessment_ids, str): assessment_ids = [assessment_ids]
    if assessment_ids: update["$addToSet"] = {"assessment_ids": {"$each": assessment_ids}}
    async with _client() as c:
        col = c[get_settings().mongo_db].conversations
        await col.create_index("conversation_id", unique=True, sparse=True)
        await col.create_index([("athlete_id", 1), ("updated_at", 1)])
        await col.update_one({"conversation_id": key, "athlete_id": athlete}, update, upsert=True)

async def listing(athlete, limit, skip):
    async with _client() as c:
        q = c[get_settings().mongo_db].conversations.find({"athlete_id": athlete}, {"_id": 0, "messages": 0})
        return await q.sort("updated_at", -1).skip(skip).limit(limit).to_list()

async def delete(key, athlete):
    async with _client() as c:
        r = await c[get_settings().mongo_db].conversations.delete_one({"conversation_id": key, "athlete_id": athlete})
    return r.deleted_count == 1

async def usage_summary(athlete):
    totals = {"_id": None, "requests": {"$sum": 1}, "input_tokens": {"$sum": "$input_tokens"},
        "output_tokens": {"$sum": "$output_tokens"}, "average_ms": {"$avg": "$duration_ms"},
        "missing_token_data": {"$sum": {"$cond": [{"$isNumber": "$input_tokens"}, 0, 1]}},
        "failed": {"$sum": {"$cond": [{"$ne": ["$status", "ok"]}, 1, 0]}},
        "fallbacks": {"$sum": {"$cond": ["$fallback", 1, 0]}}}
    by = lambda f: [{"$group": {"_id": f"${f}", "requests": {"$sum": 1}}}]
    async with _client() as c:
        cur = await c[get_settings().mongo_db].model_usage.aggregate([{"$match": {"athlete_id": athlete}},
            {"$facet": {"totals": [{"$group": totals}], "by_provider": by("provider"), "by_model": by("model")}}])
        return (await cur.to_list())[0]
