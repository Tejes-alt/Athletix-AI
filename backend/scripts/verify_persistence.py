"""Check that data survives a backend restart. Needs a running MongoDB and APP_ENV=development.

  python -m scripts.verify_persistence write     # seed one conversation and one usage row
  (restart the backend, and MongoDB too if you like)
  python -m scripts.verify_persistence check     # read them back through the API, then delete the conversation
"""
import asyncio, json, sys, urllib.request
from datetime import datetime, timezone
from pymongo import AsyncMongoClient
from app.core.config import get_settings
from app.repositories import conversation_repository as conv
from app.services.explain_service import record

KEY, MODEL, ATHLETE = "verify-persistence", "verify-persistence-model", "dev-athlete"
API = "http://localhost:8000/api/v1"

async def write():
    s, now = get_settings(), datetime.now(timezone.utc)
    await conv.delete(KEY, ATHLETE)
    async with AsyncMongoClient(s.mongo_uri, serverSelectionTimeoutMS=1500) as c:
        await c[s.mongo_db].model_usage.delete_many({"model": MODEL})
    await conv.append(KEY, ATHLETE, dict(title="persistence check", sport="fitness", created_at=now),
                      [dict(role="user", content="persist me", timestamp=now)], None)
    await record(s, dict(athlete_id=ATHLETE, provider="ollama", model=MODEL, status="ok",
                         input_tokens=1, output_tokens=1, duration_ms=1, fallback=False))
    async with AsyncMongoClient(s.mongo_uri, serverSelectionTimeoutMS=1500) as c:
        if await c[s.mongo_db].model_usage.count_documents({"model": MODEL}) != 1: sys.exit("FAIL usage row was not saved")
    print("Written. Restart the backend, then run: python -m scripts.verify_persistence check")

def get(path):
    with urllib.request.urlopen(API + path, timeout=5) as r: return json.load(r)

def check():
    assert get(f"/coach/conversations/{KEY}")["messages"][0]["content"] == "persist me"
    assert get(f"/usage?model={MODEL}")["total"] == 1
    urllib.request.urlopen(urllib.request.Request(f"{API}/coach/conversations/{KEY}", method="DELETE"), timeout=5)
    print("PASS conversation and usage row survived the restart")

if __name__ == "__main__":
    if sys.argv[1:] == ["write"]: asyncio.run(write())
    elif sys.argv[1:] == ["check"]: check()
    else: sys.exit(__doc__)
