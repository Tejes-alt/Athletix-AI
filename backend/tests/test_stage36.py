"""Stage 3.6: analytics aggregations and Coach comparison. Needs MongoDB; the AI provider is a stub."""
import json, uuid
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from app.api import coach as coach_api
from app.core.config import get_settings
from app.genai import model_router
from app.main import app
from app.safety import guard

client = TestClient(app)
ME = "dev-athlete"
at = lambda day, hour=12, minute=0: datetime(2026, 3, day, hour, minute, tzinfo=timezone.utc)

@pytest.fixture
def db(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "mongo_db", "test_" + uuid.uuid4().hex[:8])
    from pymongo import MongoClient
    mongo = MongoClient(s.mongo_uri, serverSelectionTimeoutMS=500, tz_aware=True)
    try: mongo.admin.command("ping")
    except Exception: pytest.skip("MongoDB not running")
    coach_api.calls.clear()
    yield mongo[s.mongo_db]
    mongo.drop_database(s.mongo_db)

def doc(key, who=ME, day=1, knee=90.0, **extra):
    base = dict(assessment_id=key, athlete_id=who, sport="fitness", technique="squat", created_at=at(day),
                status="assessed", confidence=0.9, positives=[], concerns=[], limitations=[],
                angles={"left_knee": knee, "right_knee": knee, "left_hip": 80.0, "right_hip": 80.0})
    return base | extra

def stats(**params):
    r = client.get("/api/v1/usage/assessments", params=params)
    assert r.status_code == 200, r.text
    return r.json()

def counts(rows): return {r["_id"]: r.get("count", r.get("requests")) for r in rows}

# ---- assessment aggregations ----

def test_assessments_empty(db):
    out = stats()
    assert out == dict(total=0, by_sport=[], by_technique=[], by_status=[], by_day=[], trends=[], trend_truncated=False)

def test_assessment_distributions_and_isolation(db):
    db.assessments.insert_many([doc("a"), doc("b", sport="yoga", technique="lunge", status="not_in_squat"),
                                doc("c"), doc("x", who="someone-else", sport="tennis")])
    out = stats()
    assert out["total"] == 3
    assert counts(out["by_sport"]) == {"fitness": 2, "yoga": 1}
    assert counts(out["by_technique"]) == {"squat": 2, "lunge": 1}
    assert counts(out["by_status"]) == {"assessed": 2, "not_in_squat": 1}
    assert counts(out["by_day"]) == {"2026-03-01": 3}
    ids = [p["assessment_id"] for t in out["trends"] for p in t["points"]]
    assert sorted(ids) == ["a", "c"]
    assert client.get("/api/v1/usage/assessments", params={"athlete_id": "someone-else"}).json()["total"] == 3

def test_assessments_missing_fields(db):
    db.assessments.insert_one({"assessment_id": "bare", "athlete_id": ME})
    db.assessments.insert_many([
        {k: v for k, v in doc("legacy").items() if k not in ("sport", "technique")},
        {k: v for k, v in doc("noconf").items() if k != "confidence"},
        doc("noangles", angles={}), doc("junk", angles={"left_knee": "90"}), doc("nullconf", confidence=None)])
    out = stats()
    assert out["total"] == 6
    assert counts(out["by_sport"]) == {"fitness": 6} and counts(out["by_technique"]) == {"squat": 6}
    assert counts(out["by_status"]) == {"assessed": 5, "unknown": 1}
    assert sum(counts(out["by_day"]).values()) == 5  # the undated record cannot be placed on a day
    [t] = out["trends"]
    assert [p["assessment_id"] for p in t["points"]] == ["legacy"]
    assert t["excluded"] == dict(not_assessed=0, low_confidence=2, no_measurements=2)

def test_assessment_date_boundaries(db):
    db.assessments.insert_many([doc("before", created_at=at(1, 23, 59)), doc("start", created_at=at(2, 0)),
                                doc("end", created_at=at(3, 0))])
    out = stats(start="2026-03-02T00:00:00Z", end="2026-03-03T00:00:00Z")
    assert out["total"] == 1 and out["trends"][0]["points"][0]["assessment_id"] == "start"
    assert stats(start="2026-03-03T00:00:00Z")["total"] == 1
    assert stats(end="2026-03-02T00:00:00Z")["total"] == 1

def test_assessment_days_follow_the_viewer_time_zone(db):
    db.assessments.insert_one(doc("late", created_at=at(1, 20)))
    assert counts(stats()["by_day"]) == {"2026-03-01": 1}
    for name in ("Asia/Kolkata", "Asia/Calcutta"):
        assert counts(stats(tz=name)["by_day"]) == {"2026-03-02": 1}

def test_assessment_trend_order_thresholds_and_technique_filter(db):
    db.assessments.insert_many([doc("late", day=5), doc("early", day=2), doc("low", confidence=0.49),
        doc("edge", day=3, confidence=0.5), doc("standing", status="not_in_squat", knee=175.0),
        doc("other-technique", technique="lunge", day=4)])
    out = stats(technique="squat")
    [t] = out["trends"]
    assert [p["assessment_id"] for p in t["points"]] == ["early", "edge", "late"]
    assert t["excluded"] == dict(not_assessed=1, low_confidence=1, no_measurements=0)
    assert out["total"] == 6 and len(out["by_technique"]) == 2  # distributions are not narrowed by the trend filter
    assert [t["technique"] for t in stats()["trends"]] == ["lunge", "squat"]

def test_assessment_trend_is_capped_to_newest(db):
    db.assessments.insert_many([doc(f"n{i}", created_at=at(1) + timedelta(minutes=i)) for i in range(205)])
    out = stats()
    points = out["trends"][0]["points"]
    assert out["total"] == 205 and out["trend_truncated"] and len(points) == 200
    assert (points[0]["assessment_id"], points[-1]["assessment_id"]) == ("n5", "n204")

@pytest.mark.parametrize("params", [{"tz": "Mars/Base"}, {"tz": "../etc/passwd"}, {"start": "soon"},
                                    {"start": "2026-03-02T00:00:00Z", "end": "2026-03-01T00:00:00Z"}])
def test_assessment_bad_parameters(params):
    assert client.get("/api/v1/usage/assessments", params=params).status_code == 422

# ---- AI usage aggregations ----

def usage_row(who=ME, when=None, **extra):
    return dict(athlete_id=who, created_at=when or at(1), provider="groq", model="m1", status="ok",
                input_tokens=2, output_tokens=3, duration_ms=10, fallback=False) | extra

def test_usage_aggregations_with_missing_fields_and_isolation(db):
    db.model_usage.insert_many([usage_row(), usage_row(provider="gemini", model="g", status="timeout", fallback=True),
        {"athlete_id": ME}, usage_row(who="someone-else", provider="ollama")])
    out = client.get("/api/v1/usage/summary").json()
    t = out["totals"][0]
    assert (t["requests"], t["successful"], t["failed"], t["fallbacks"], t["missing_token_data"]) == (3, 1, 2, 1, 1)
    assert (t["input_tokens"], t["output_tokens"], t["average_ms"]) == (4, 6, 10)
    assert counts(out["by_provider"]) == {"groq": 1, "gemini": 1, "unknown": 1}
    assert counts(out["by_model"]) == {"m1": 1, "g": 1, "unknown": 1}
    assert counts(out["failures"]) == {"timeout": 1, "unknown": 1}
    assert counts(out["by_day"]) == {"2026-03-01": 2}

def test_usage_day_boundaries_and_time_zone(db):
    db.model_usage.insert_many([usage_row(when=at(1, 20)), usage_row(when=at(2, 0))])
    get = lambda **p: client.get("/api/v1/usage/summary", params=p).json()
    assert counts(get()["by_day"]) == {"2026-03-01": 1, "2026-03-02": 1}
    assert counts(get(tz="Asia/Kolkata")["by_day"]) == {"2026-03-02": 2}
    assert get(start="2026-03-02T00:00:00Z")["totals"][0]["requests"] == 1
    assert get(end="2026-03-02T00:00:00Z")["totals"][0]["requests"] == 1
    assert client.get("/api/v1/usage/summary", params={"tz": "Nope"}).status_code == 422

# ---- Coach comparison ----

GOOD = {"summary": "The left knee angle differs by 10° between the two photos. A single photo cannot show whether you improved.",
        "safety_notes": []}

@pytest.fixture
def ai(db, monkeypatch):
    state = dict(prompts=[], reply=GOOD)
    async def stub(s, system, prompt, schema):
        state["prompts"].append((system, prompt))
        return json.dumps(state["reply"]), 11, 7
    s = get_settings()
    for name, value in dict(gemini_api_key="", groq_api_key="", ollama_model="stub", ai_primary_provider="ollama",
                            ai_fallback_providers="", ai_max_retries=0).items():
        monkeypatch.setattr(s, name, value)
    monkeypatch.setitem(model_router.PROVIDERS, "ollama", stub)
    db.assessments.insert_many([doc("a", day=1, knee=100.0), doc("b", day=2, knee=90.0)])
    return state

def ask(ids, message="Explain the differences", **extra):
    return client.post("/api/v1/coach/chat", json=dict(message=message, compare_ids=ids, **extra))

def data_of(prompt): return json.loads(prompt[len("<data>"):-len("</data>")])

def test_valid_comparison_uses_backend_records(db, ai):
    r = ask(["b", "a"])
    assert r.status_code == 200, r.text
    message = r.json()["message"]
    rows = {x["name"]: x for x in message["comparison"]["angles"]}
    assert (rows["left_knee"]["earlier"], rows["left_knee"]["later"], rows["left_knee"]["change"]) == (100.0, 90.0, -10.0)
    system, prompt = ai["prompts"][0]
    assert "never say the athlete improved" in system
    assert data_of(prompt)["comparison"]["angles"] == message["comparison"]["angles"]
    saved = client.get(f"/api/v1/coach/conversations/{r.json()['conversation_id']}").json()
    assert saved["messages"][1]["comparison"]["angles"] == message["comparison"]["angles"]
    assert sorted(saved["assessment_ids"]) == ["a", "b"]
    assert db.model_usage.find_one({"athlete_id": ME})["prompt_version"] == "coach-4"

@pytest.mark.parametrize("field,value,reason", [("sport", "yoga", "different sport"), ("technique", "lunge", "different technique")])
def test_incompatible_comparison_is_answered_without_ai(db, ai, field, value, reason):
    db.assessments.update_one({"assessment_id": "b"}, {"$set": {field: value}})
    message = ask(["a", "b"]).json()["message"]
    assert reason in message["content"] and message["comparison"]["angles"] == []
    assert "provider" not in message and ai["prompts"] == [] and db.model_usage.count_documents({}) == 0

def test_insufficient_measurements(db, ai):
    db.assessments.update_one({"assessment_id": "b"}, {"$set": {"angles": {"left_knee": None}, "status": "insufficient_data"}})
    message = ask(["a", "b"]).json()["message"]
    assert "not enough measurements" in message["content"] and ai["prompts"] == []

def test_low_confidence_is_flagged(db, ai):
    db.assessments.update_one({"assessment_id": "b"}, {"$set": {"confidence": 0.3}})
    message = ask(["a", "b"]).json()["message"]
    assert any("confidence is low" in c for c in message["comparison"]["cautions"])
    assert any("confidence is low" in c for c in data_of(ai["prompts"][0][1])["comparison"]["cautions"])

@pytest.mark.parametrize("ids", [["a", "nope"], ["a", "theirs"], ["theirs", "a"]])
def test_missing_or_foreign_assessment(db, ai, ids):
    db.assessments.insert_one(doc("theirs", who="someone-else", knee=42.0))
    r = ask(ids)
    assert r.status_code == 404 and r.json() == {"detail": "Assessment not found"}
    assert ai["prompts"] == [] and db.conversations.count_documents({}) == 0

def test_foreign_conversation_cannot_be_continued(db, ai):
    db.conversations.insert_one(dict(conversation_id="t", athlete_id="someone-else", sport="fitness", messages=[]))
    assert ask(["a", "b"], conversation_id="t").status_code == 404 and ai["prompts"] == []

@pytest.mark.parametrize("body", [{"compare_ids": ["a"]}, {"compare_ids": ["a", "a"]}, {"compare_ids": ["a", "b", "c"]},
                                  {"compare_ids": ["a", "b"], "assessment_id": "a"}])
def test_invalid_comparison_requests(db, body):
    assert client.post("/api/v1/coach/chat", json=dict(message="hi", **body)).status_code == 422

@pytest.mark.parametrize("summary", ["Great news, you have improved.", "Your depth is much better now.",
                                     "This shows a clear improvement.", "The left knee moved 25° in the second photo."])
def test_unsupported_claims_are_rejected(db, ai, summary):
    ai["reply"] = {"summary": summary}
    r = ask(["a", "b"])
    assert r.status_code == 503 and "invalid_response" in r.json()["detail"]
    assert db.conversations.count_documents({}) == 0 and db.model_usage.find_one()["status"] == "invalid_response"

def test_symptom_note_still_applies_to_comparisons(db, ai):
    db.assessments.update_one({"assessment_id": "b"}, {"$set": {"technique": "lunge"}})
    notes = ask(["a", "b"], message="My knee hurts, compare these").json()["message"]["feedback"]["safety_notes"]
    assert "health professional" in notes[0]

def test_single_assessment_chat_unchanged(db, ai):
    ai["reply"] = {"summary": "You have improved your consistency."}  # the comparison rule does not apply here
    r = client.post("/api/v1/coach/chat", json=dict(message="Explain my squat", assessment_id="a"))
    assert r.status_code == 200 and "comparison" not in r.json()["message"]
    data = data_of(ai["prompts"][0][1])
    assert data["assessment"]["angles"]["left_knee"] == 100.0 and "comparison" not in data

@pytest.mark.parametrize("text", ["Areas for improvement: depth.", "I cannot tell whether you have improved.",
    "This does not show progress or regression.", "To improve your squat, brace before you descend.",
    "Film from the side for a better comparison.", "There is room for improvement."])
def test_honest_wording_is_allowed(text):
    guard.reject_progress_claims(text)

@pytest.mark.parametrize("text", ["You've improved since last time.", "Your knees have regressed.",
    "That is great progress.", "Deeper than the earlier photo.", "You are getting stronger.",
    "Your squat depth has significantly improved.", "Your knee bend has clearly gotten much better.", "You have definitely made progress.",
    "You squatted deeper this time.", "This is a big step forward.", "There has been an improvement in depth."])
def test_progress_claims_fail(text):
    with pytest.raises(ValueError): guard.reject_progress_claims(text)
