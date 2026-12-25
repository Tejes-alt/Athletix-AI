"""Real background-loop E2E acceptance tests for ExportWorker and AccountDeletionWorker."""
import asyncio
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.main import app
from app.repositories import auth_repository
from app.services import deletion_worker, email_service, export_service
from test_stage2 import STRONG_PW, _MemCol, _MemDB, _login, _register_verified

client = TestClient(app)


class _AcceptedMemDB(_MemDB):
    def __init__(self):
        super().__init__()
        self.assessment_images = _MemCol()
        self.model_usage = _MemCol()
        self.export_jobs = _MemCol(unique_fields=("export_id",))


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
def acdb(tmp_path, monkeypatch):
    d = _AcceptedMemDB()
    for name in ("users", "sessions", "refresh_tokens", "relationships", "export_jobs"):
        _patch_lt_lte(getattr(d, name))
    email_service.clear_outbox()
    monkeypatch.setattr(auth_repository, "db", lambda: d)
    monkeypatch.setattr(get_settings(), "export_storage_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(get_settings(), "export_ttl_hours", 1)
    return d, tmp_path / "exports"


def test_real_export_worker_loop_end_to_end(acdb):
    d, _ = acdb
    _register_verified("exp-e2e@example.com", "Export Athlete")
    _register_verified("intruder@example.com", "Other User")
    login = _login("exp-e2e@example.com").json()
    tok, uid = login["access_token"], login["user"]["id"]
    other_tok = _login("intruder@example.com").json()["access_token"]
    hdr = {"Authorization": f"Bearer {tok}"}
    other_hdr = {"Authorization": f"Bearer {other_tok}"}

    # Seed data across multiple collections
    d.athlete_measurements.rows.append({"measurement_id": "m1", "user_id": uid, "height_cm": 180.0, "weight_kg": 75.0, "measured_at": datetime.now(timezone.utc)})
    d.assessments.rows.append({"assessment_id": "a1", "athlete_id": uid, "status": "assessed"})
    d.conversations.rows.append({"conversation_id": "c1", "athlete_id": uid, "messages": []})

    # Request export via real API
    r = client.post("/api/v1/account/exports", headers=hdr)
    assert r.status_code == 202
    eid = r.json()["export_id"]
    assert r.json()["status"] == "queued"

    async def run_worker_lifecycle():
        worker = export_service.ExportWorker("e2e-exp-worker", poll_interval=0.05)
        await worker.start()
        try:
            # Wait for the REAL background worker loop to process the job automatically!
            for _ in range(60):
                st = client.get(f"/api/v1/account/exports/{eid}", headers=hdr).json()
                if st["status"] == "ready":
                    break
                await asyncio.sleep(0.05)
            else:
                pytest.fail("ExportWorker did not automatically process queued job to 'ready'")

            # Cross-user download blocked
            assert client.get(f"/api/v1/account/exports/{eid}/download", headers=other_hdr).status_code == 403

            # Owner downloads artifact and verifies contents
            dl = client.get(f"/api/v1/account/exports/{eid}/download", headers=hdr)
            assert dl.status_code == 200
            body = dl.json()
            assert body["export_format"] == "athletix.account.v3"
            assert len(body["measurements"]) == 1
            assert len(body["assessments"]) == 1
            assert len(body["conversations"]) == 1
            assert "password_hash" not in dl.text

            # Simulate expiration -> wait for REAL worker loop to delete artifact automatically!
            artifact = Path(d.export_jobs.rows[0]["artifact_path"])
            assert artifact.is_file()
            d.export_jobs.rows[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)
            for _ in range(60):
                if d.export_jobs.rows[0]["status"] == "expired" and not artifact.exists():
                    break
                await asyncio.sleep(0.05)
            else:
                pytest.fail("ExportWorker did not automatically expire and delete artifact")
            assert worker.processed_count == 1
        finally:
            await worker.stop(grace_seconds=2.0)

    asyncio.run(run_worker_lifecycle())


def test_real_deletion_worker_loop_end_to_end_and_lease_renewal(acdb):
    d, _ = acdb
    _register_verified("stay@example.com", "Stay User")
    _register_verified("go@example.com", "Go User")
    stay_id = d.users.rows[0]["_id"]
    go_log = _login("go@example.com").json()
    go_tok, go_id = go_log["access_token"], go_log["user"]["id"]

    d.athlete_measurements.rows.append({"user_id": go_id, "weight_kg": 70})
    d.athlete_measurements.rows.append({"user_id": stay_id, "weight_kg": 80})

    # Request deletion via real API
    assert client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {go_tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW}).status_code == 200

    async def run_deletion_loop():
        worker = deletion_worker.AccountDeletionWorker("e2e-del-worker", poll_interval=0.05)
        await worker.start()
        try:
            # Wait briefly -> grace period MUST prevent deletion
            await asyncio.sleep(0.15)
            go_row = next(u for u in d.users.rows if u["_id"] == go_id)
            assert go_row["status"] == "pending_deletion"

            # Advance grace period -> REAL background worker loop deletes automatically!
            go_row["delete_after"] = datetime.now(timezone.utc) - timedelta(seconds=10)
            for _ in range(60):
                if go_row["status"] == "deleted" and worker.processed_count >= 1:
                    break
                await asyncio.sleep(0.05)
            else:
                pytest.fail("AccountDeletionWorker did not automatically delete eligible account")

            assert not any(r.get("user_id") == go_id for r in d.athlete_measurements.rows)
            assert any(r.get("user_id") == stay_id for r in d.athlete_measurements.rows)
            assert worker.processed_count == 1
        finally:
            await worker.stop(grace_seconds=2.0)

        # Verify lease renewal succeeds only for owning worker + token
        stay_row = next(u for u in d.users.rows if u["_id"] == stay_id)
        stay_row.update({
            "status": "deletion_processing",
            "deletion_worker_id": "owner-w",
            "deletion_token": "tok-abc",
            "deletion_lease_expires_at": datetime.now(timezone.utc) + timedelta(seconds=30),
        })
        assert await deletion_worker.renew_deletion_lease(stay_id, "stale-w", "tok-abc") is False
        assert await deletion_worker.renew_deletion_lease(stay_id, "owner-w", "wrong-tok") is False
        assert await deletion_worker.renew_deletion_lease(stay_id, "owner-w", "tok-abc") is True

    asyncio.run(run_deletion_loop())
