"""Final Stage 2 tests: automatic AccountDeletionWorker, streaming export, and centralized coach consent enforcement."""
import asyncio, json
from datetime import datetime, timedelta, timezone
import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.repositories import auth_repository
from app.services import deletion_worker, email_service, export_service
from test_stage2 import STRONG_PW, _MemCol, _MemDB, _login, _register_verified

client = TestClient(app)


class _FullMemDB(_MemDB):
    def __init__(self):
        super().__init__()
        self.assessment_images = _MemCol()
        self.model_usage = _MemCol()
        self.export_jobs = _MemCol()

    def _match_extra(self, col):
        return col


def _patch_lt_lte(col):
    orig = col._match

    def _match(r, q):
        for k, v in q.items():
            if isinstance(v, dict):
                val = r.get(k)
                if "$lte" in v and (val is None or not (val <= v["$lte"])):
                    return False
                if "$lt" in v and (val is None or not (val < v["$lt"])):
                    return False
        # Strip $lt/$lte before delegating to orig
        cleaned = {}
        for k, v in q.items():
            if isinstance(v, dict):
                rest = {op: val for op, val in v.items() if op not in ("$lt", "$lte")}
                if rest:
                    cleaned[k] = rest
            else:
                cleaned[k] = v
        return orig(r, cleaned)

    col._match = _match


@pytest.fixture
def fulldb(monkeypatch):
    d = _FullMemDB()
    for name in ("users", "sessions", "refresh_tokens", "relationships"):
        _patch_lt_lte(getattr(d, name))
    email_service.clear_outbox()
    monkeypatch.setattr(auth_repository, "db", lambda: d)
    return d


def test_deletion_worker_grace_period_concurrency_and_full_collection_wipe(fulldb):
    _register_verified("keep@example.com", "Keep Me")
    _register_verified("bye@example.com", "Delete Me")
    keep_id = fulldb.users.rows[0]["_id"]
    bye_login = _login("bye@example.com").json()
    bye_tok, bye_id = bye_login["access_token"], bye_login["user"]["id"]

    # Seed every user-owned collection for bye_id AND one record for keep_id
    fulldb.athlete_measurements.rows.append({"user_id": bye_id, "weight_kg": 70})
    fulldb.athlete_measurements.rows.append({"user_id": keep_id, "weight_kg": 80})
    fulldb.assessments.rows.append({"athlete_id": bye_id, "assessment_id": "a1"})
    fulldb.assessments.rows.append({"athlete_id": keep_id, "assessment_id": "a2"})
    fulldb.assessment_images.rows.append({"_id": "img1", "athlete_id": bye_id, "assessment_id": "a1"})
    fulldb.conversations.rows.append({"athlete_id": bye_id, "conversation_id": "c1"})
    fulldb.model_usage.rows.append({"athlete_id": bye_id, "provider": "ollama"})
    fulldb.export_jobs.rows.append({"user_id": bye_id, "export_id": "e1"})

    # Request deletion -> grace period is in the future
    assert client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {bye_tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW}).status_code == 200

    async def go():
        # Must NOT claim while still inside grace period!
        assert await deletion_worker.claim_due_deletion("w1") is None

        # Simulate grace period elapsed
        bye_user = next(u for u in fulldb.users.rows if u["_id"] == bye_id)
        bye_user["delete_after"] = datetime.now(timezone.utc) - timedelta(seconds=10)

        # Two concurrent workers compete -> exactly ONE claims!
        c1, c2 = await asyncio.gather(
            deletion_worker.claim_due_deletion("w1"),
            deletion_worker.claim_due_deletion("w2"),
        )
        winners = [c for c in (c1, c2) if c is not None]
        assert len(winners) == 1
        claimed = winners[0]

        res = await deletion_worker.process_deletion_job(claimed, claimed["deletion_worker_id"], claimed["deletion_token"])
        assert res["status"] == "deleted"
        assert res["deletion_progress"]["athlete_measurements"] == "done"
        assert res["deletion_progress"]["assessments"] == "done"
        assert res["deletion_progress"]["conversations"] == "done"
        assert res["deletion_progress"]["export_jobs"] == "done"

        # Every bye_id record is gone; keep_id records are completely untouched!
        assert not any(r.get("user_id") == bye_id for r in fulldb.athlete_measurements.rows)
        assert any(r.get("user_id") == keep_id for r in fulldb.athlete_measurements.rows)
        assert not any(r.get("athlete_id") == bye_id for r in fulldb.assessments.rows)
        assert any(r.get("athlete_id") == keep_id for r in fulldb.assessments.rows)
        assert not any(r.get("athlete_id") == bye_id for r in fulldb.conversations.rows)
        assert not any(r.get("user_id") == bye_id for r in fulldb.export_jobs.rows)
        assert bye_user["status"] == "deleted" and bye_user["password_hash"] == ""

    asyncio.run(go())


def test_streaming_export_chunks_600_records_incrementally(fulldb):
    _register_verified("stream@example.com", "Stream User")
    login = _login("stream@example.com").json()
    uid = login["user"]["id"]
    for i in range(600):
        fulldb.athlete_measurements.rows.append({
            "measurement_id": f"m{i}", "user_id": uid, "height_cm": 175.0, "weight_kg": 72.0,
            "measured_at": datetime.now(timezone.utc),
        })

    async def read_stream():
        chunks = []
        async for chunk in export_service.stream_account_export(uid, batch_size=100):
            chunks.append(chunk)
        return chunks

    chunks = asyncio.run(read_stream())
    assert len(chunks) > 50  # streamed incrementally, never one giant blob
    parsed = json.loads("".join(chunks))
    assert parsed["export_format"] == "athletix.account.v3"
    assert len(parsed["measurements"]) == 600
    assert "password_hash" not in json.dumps(parsed)


def test_centralized_coach_consent_enforced_across_all_endpoints(fulldb):
    _register_verified("c@example.com", "Coach A", role="coach")
    _register_verified("ath@example.com", "Ath A", role="athlete")
    ctok = _login("c@example.com").json()["access_token"]
    alog = _login("ath@example.com").json()
    atok, aid = alog["access_token"], alog["user"]["id"]

    inv = client.post("/api/v1/coaches/me/invitations", headers={"Authorization": f"Bearer {ctok}"}, json={"athlete_email": "ath@example.com"}).json()
    client.post(f"/api/v1/relationships/{inv['relationship_id']}/accept", headers={"Authorization": f"Bearer {atok}"})

    endpoints = [
        f"/api/v1/coaches/me/athletes/{aid}",
        f"/api/v1/coaches/me/athletes/{aid}/measurements",
        f"/api/v1/coaches/me/athletes/{aid}/assessments",
    ]
    # Without consent -> ALL 3 return 403
    for ep in endpoints:
        assert client.get(ep, headers={"Authorization": f"Bearer {ctok}"}).status_code == 403

    # Grant consent -> ALL 3 return 200
    client.put("/api/v1/athletes/me", headers={"Authorization": f"Bearer {atok}"}, json={"coach_data_sharing_consent": True})
    for ep in endpoints:
        assert client.get(ep, headers={"Authorization": f"Bearer {ctok}"}).status_code == 200

    # Withdraw consent -> ALL 3 immediately return 403 again
    client.put("/api/v1/athletes/me", headers={"Authorization": f"Bearer {atok}"}, json={"coach_data_sharing_consent": False})
    for ep in endpoints:
        assert client.get(ep, headers={"Authorization": f"Bearer {ctok}"}).status_code == 403
