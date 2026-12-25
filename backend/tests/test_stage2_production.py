"""Production failure/recovery tests for AccountDeletionWorker and ExportWorker heartbeats (Tests C, D, E)."""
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


class _ProdMemDB(_MemDB):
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
def proddb(tmp_path, monkeypatch):
    d = _ProdMemDB()
    for name in ("users", "sessions", "refresh_tokens", "relationships", "export_jobs"):
        _patch_lt_lte(getattr(d, name))
    email_service.clear_outbox()
    monkeypatch.setattr(auth_repository, "db", lambda: d)
    monkeypatch.setattr(get_settings(), "export_storage_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(get_settings(), "export_ttl_hours", 1)
    return d, tmp_path / "exports"


# ---------- Deletion Worker Tests C, D, E ----------

def test_deletion_heartbeat_db_failure_aborts_safely(proddb, monkeypatch):
    d, _ = proddb
    _register_verified("dbfail@example.com", "DB Fail User")
    log = _login("dbfail@example.com").json()
    tok, uid = log["access_token"], log["user"]["id"]
    client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW})
    row = next(u for u in d.users.rows if u["_id"] == uid)
    row["delete_after"] = datetime.now(timezone.utc) - timedelta(seconds=5)

    async def boom(*_, **__):
        raise RuntimeError("simulated mongo outage")

    monkeypatch.setattr(deletion_worker, "renew_deletion_lease", boom)
    orig_dm = d.athlete_measurements.delete_many

    async def slow_dm(q):
        await asyncio.sleep(0.28)
        return await orig_dm(q)

    d.athlete_measurements.delete_many = slow_dm

    async def go():
        claimed = await deletion_worker.claim_due_deletion("del-w1", lease_seconds=1)
        res = await deletion_worker.process_deletion_job(claimed, "del-w1", claimed["deletion_token"], lease_seconds=1, heartbeat_interval=0.05)
        assert res["status"] == "lease_lost"
        # Must NOT falsely mark user as deleted
        assert row["status"] != "deleted"

    asyncio.run(go())


def test_deletion_ownership_loss_stops_original_worker(proddb):
    d, _ = proddb
    _register_verified("stolen@example.com", "Stolen Lease")
    log = _login("stolen@example.com").json()
    tok, uid = log["access_token"], log["user"]["id"]
    client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW})
    row = next(u for u in d.users.rows if u["_id"] == uid)
    row["delete_after"] = datetime.now(timezone.utc) - timedelta(seconds=5)

    orig_dm = d.athlete_measurements.delete_many

    async def slow_dm(q):
        await asyncio.sleep(0.25)
        return await orig_dm(q)

    d.athlete_measurements.delete_many = slow_dm

    async def go():
        claimed = await deletion_worker.claim_due_deletion("del-w1", lease_seconds=1)
        old_token = claimed["deletion_token"]
        task = asyncio.create_task(
            deletion_worker.process_deletion_job(claimed, "del-w1", old_token, lease_seconds=1, heartbeat_interval=0.05)
        )
        await asyncio.sleep(0.06)
        # External worker takes over ownership token
        row["deletion_worker_id"] = "del-w2"
        row["deletion_token"] = "new-owner-token"
        res = await task
        assert res["status"] == "lease_lost"
        assert row["deletion_worker_id"] == "del-w2"
        assert row["status"] == "deletion_processing"

    asyncio.run(go())


def test_deletion_crash_recovery_after_expired_lease(proddb):
    d, _ = proddb
    _register_verified("crash@example.com", "Crash User")
    log = _login("crash@example.com").json()
    tok, uid = log["access_token"], log["user"]["id"]
    client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW})
    row = next(u for u in d.users.rows if u["_id"] == uid)
    row["delete_after"] = datetime.now(timezone.utc) - timedelta(seconds=5)

    async def go():
        c1 = await deletion_worker.claim_due_deletion("dead-worker", lease_seconds=1)
        assert c1 is not None
        # Simulate crash: lease expires
        row["deletion_lease_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)
        c2 = await deletion_worker.claim_due_deletion("recovery-worker", lease_seconds=30)
        assert c2 is not None and c2["deletion_worker_id"] == "recovery-worker"
        res = await deletion_worker.process_deletion_job(c2, "recovery-worker", c2["deletion_token"])
        assert res["status"] == "deleted"

    asyncio.run(go())


# ---------- Export Worker Tests C, D, E ----------

def test_export_heartbeat_db_failure_cleans_tmp_and_aborts(proddb, monkeypatch):
    d, export_dir = proddb
    _register_verified("expfail@example.com", "Export Fail")
    tok = _login("expfail@example.com").json()["access_token"]
    eid = client.post("/api/v1/account/exports", headers={"Authorization": f"Bearer {tok}"}).json()["export_id"]

    async def boom(*_, **__):
        raise RuntimeError("simulated mongo outage")

    monkeypatch.setattr(export_service, "renew_export_lease", boom)
    orig_stream = export_service.stream_account_export

    async def slow_stream(user_id: str, batch_size: int = 100):
        async for chunk in orig_stream(user_id, batch_size=batch_size):
            await asyncio.sleep(0.05)
            yield chunk

    monkeypatch.setattr(export_service, "stream_account_export", slow_stream)

    async def go():
        claimed = await export_service.claim_next_export("exp-w1")
        res = await export_service.process_export_job(claimed, "exp-w1", claimed["export_token"], lease_seconds=1, heartbeat_interval=0.05)
        assert res["status"] == "lease_lost"
        # No lingering .tmp artifacts and job NOT marked ready
        assert not list(export_dir.glob("*.tmp"))
        assert d.export_jobs.rows[0]["status"] != "ready"

    asyncio.run(go())


def test_export_crash_recovery_after_expired_lease(proddb):
    d, _ = proddb
    _register_verified("expcrash@example.com", "Export Crash")
    tok = _login("expcrash@example.com").json()["access_token"]
    eid = client.post("/api/v1/account/exports", headers={"Authorization": f"Bearer {tok}"}).json()["export_id"]

    async def go():
        c1 = await export_service.claim_next_export("dead-exp")
        assert c1 is not None
        d.export_jobs.rows[0]["lease_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)
        c2 = await export_service.claim_next_export("recovery-exp")
        assert c2 is not None and c2["worker_id"] == "recovery-exp"
        res = await export_service.process_export_job(c2, "recovery-exp", c2["export_token"])
        assert res["status"] == "ready"

    asyncio.run(go())
