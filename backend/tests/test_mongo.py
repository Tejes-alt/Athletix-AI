"""Real MongoDB. Run with MONGO_TEST_URI set; skipped otherwise."""
import asyncio, os, uuid
from datetime import datetime, timezone
import pytest
from pymongo import MongoClient
from app.core.config import get_settings
from app.repositories import usage_repository as usage, assessment_repository as repo
from app.services.compare_service import compare

URI = os.getenv("MONGO_TEST_URI")
pytestmark = pytest.mark.skipif(not URI, reason="MONGO_TEST_URI not set")
NONE = dict(provider=None, model=None, status=None, start=None, end=None)
at = lambda d, h: datetime(2026, 3, d, h, tzinfo=timezone.utc)

@pytest.fixture
def db(monkeypatch):
    s, name = get_settings(), "t_" + uuid.uuid4().hex
    monkeypatch.setattr(s, "mongo_uri", URI); monkeypatch.setattr(s, "mongo_db", name)
    client = MongoClient(URI)
    yield client[name]
    client.drop_database(name)

def test_usage(db):
    run = lambda who="me", **f: asyncio.run(usage.summary(who, NONE | f))
    assert run()["totals"][0]["requests"] == 0 and run()["by_day"] == []
    row = lambda who, when, provider="groq", status="ok", tokens=5: dict(athlete_id=who, created_at=when, provider=provider, status=status, input_tokens=tokens, output_tokens=tokens, fallback=False, duration_ms=10)
    db.model_usage.insert_many([row("me", at(1, 23)), row("me", at(2, 0), "gemini", "timeout", None), row("other", at(1, 1))])
    out = run()
    assert [(d["_id"], d["requests"]) for d in out["by_day"]] == [("2026-03-01", 1), ("2026-03-02", 1)]
    t = out["totals"][0]
    assert (t["requests"], t["failed"], t["input_tokens"], t["missing_input"]) == (2, 1, 5, 1)
    assert len(out["by_provider"]) == 2
    assert run(start=at(2, 0))["totals"][0]["requests"] == 1 and run(end=at(2, 0))["totals"][0]["requests"] == 1
    assert run("other")["totals"][0]["requests"] == 1

def test_compare_and_isolation(db):
    doc = lambda k, who, day, knee: dict(assessment_id=k, athlete_id=who, created_at=at(day, 1), technique="squat", confidence=0.9, angles={"left_knee": knee, "left_hip": None})
    db.assessments.insert_many([doc("a", "me", 2, 90.0), doc("b", "me", 1, 100.0), doc("c", "other", 1, 80.0)])
    get = lambda k: asyncio.run(repo.get(k, "me"))
    assert get("c") is None and len(asyncio.run(repo.history("me"))) == 2
    out = compare(get("a"), get("b"))
    assert [r["change"] for r in out["angles"]] == [None, -10.0]
    assert not compare(get("a"), get("b") | {"technique": "lunge"})["comparable"]
