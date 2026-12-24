"""Usage and history API. The first group mocks the repository; tests using `db` need a real MongoDB."""
import asyncio, uuid
from datetime import datetime, timezone
import pytest
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.main import app
from app.repositories import conversation_repository as conv, usage_repository as usage

client = TestClient(app)

@pytest.fixture
def spy(monkeypatch):
    seen = {}
    async def listing(athlete, f, limit, skip):
        seen.update(athlete=athlete, f=f, limit=limit, skip=skip)
        return dict(items=[], total=0)
    monkeypatch.setattr(usage, "listing", listing)
    return seen

def test_filters_reach_repository(spy):
    params = dict(provider="groq", model="m1", status="ok", start="2026-01-01T00:00:00", end="2026-02-01T00:00:00Z",
                  limit=5, skip=10)
    assert client.get("/api/v1/usage", params=params).status_code == 200
    assert spy["athlete"] == "dev-athlete" and (spy["limit"], spy["skip"]) == (5, 10)
    assert spy["f"]["provider"] == "groq" and spy["f"]["model"] == "m1" and spy["f"]["status"] == "ok"
    assert spy["f"]["start"] == datetime(2026, 1, 1, tzinfo=timezone.utc)

def test_athlete_cannot_be_chosen_by_query(spy):
    client.get("/api/v1/usage", params={"athlete_id": "someone-else"})
    assert spy["athlete"] == "dev-athlete"

@pytest.mark.parametrize("params", [
    {"start": "2026-02-01T00:00:00Z", "end": "2026-01-01T00:00:00Z"},
    {"start": "2026-01-01T00:00:00Z", "end": "2026-01-01T00:00:00Z"},
    {"start": "yesterday"}, {"provider": "openai"}, {"status": "broken"},
    {"limit": 0}, {"limit": 101}, {"skip": -1},
])
def test_invalid_parameters(spy, params):
    assert client.get("/api/v1/usage", params=params).status_code == 422
    assert not spy

@pytest.fixture
def db(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "mongo_db", "test_" + uuid.uuid4().hex[:8])
    from pymongo import MongoClient
    mongo = MongoClient(s.mongo_uri, serverSelectionTimeoutMS=500)
    try: mongo.admin.command("ping")
    except Exception: pytest.skip("MongoDB not running")
    yield mongo[s.mongo_db]
    mongo.drop_database(s.mongo_db)

def day(n): return datetime(2026, 3, n, 12, tzinfo=timezone.utc)

def seed(db):
    rows = [("dev-athlete", "gemini", "g1", "ok", 1), ("dev-athlete", "groq", "q1", "timeout", 2),
            ("dev-athlete", "groq", "q2", "ok", 3), ("other", "groq", "q1", "ok", 2)]
    db.model_usage.insert_many([dict(athlete_id=a, provider=p, model=m, status=s, created_at=day(d),
                                     input_tokens=None, output_tokens=None, duration_ms=5, fallback=False)
                                for a, p, m, s, d in rows])

@pytest.mark.parametrize("params,models", [
    ({}, ["q2", "q1", "g1"]),
    ({"provider": "groq"}, ["q2", "q1"]),
    ({"model": "g1"}, ["g1"]),
    ({"status": "timeout"}, ["q1"]),
    ({"start": "2026-03-02T00:00:00Z"}, ["q2", "q1"]),
    ({"end": "2026-03-02T00:00:00Z"}, ["g1"]),
    ({"limit": 1, "skip": 1}, ["q1"]),
    ({"skip": 50}, []),
])
def test_real_filtering(db, params, models):
    seed(db)
    body = client.get("/api/v1/usage", params=params).json()
    assert [r["model"] for r in body["items"]] == models
    assert all("athlete_id" not in r for r in body["items"])

def test_real_summary_is_scoped(db):
    seed(db)
    t = client.get("/api/v1/usage/summary").json()["totals"][0]
    assert t["requests"] == 3 and t["total_tokens"] is None and t["missing_token_data"] == 3

def test_real_empty_database(db):
    assert client.get("/api/v1/usage").json() == {"items": [], "total": 0}
    assert client.get("/api/v1/usage/summary").json()["totals"][0]["requests"] == 0
    assert client.get("/api/v1/coach/conversations").json() == []

def test_real_conversation_isolation_and_paging(db):
    async def add(key, athlete):
        msgs = [dict(role="user", content=str(i), timestamp=day(1)) for i in range(3)]
        await conv.append(key, athlete, dict(title=key, sport="fitness", created_at=day(1)), msgs, None)
    asyncio.run(add("mine", "dev-athlete")); asyncio.run(add("theirs", "other"))
    assert [c["conversation_id"] for c in client.get("/api/v1/coach/conversations").json()] == ["mine"]
    page = client.get("/api/v1/coach/conversations/mine", params={"limit": 1, "skip": 1}).json()
    assert [m["content"] for m in page["messages"]] == ["1"] and page["total_messages"] == 3
    assert client.get("/api/v1/coach/conversations/theirs").status_code == 404
    assert client.delete("/api/v1/coach/conversations/theirs").status_code == 404
    assert client.delete("/api/v1/coach/conversations/mine").status_code == 204
    assert db.conversations.count_documents({}) == 1
