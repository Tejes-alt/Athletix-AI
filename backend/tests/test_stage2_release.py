"""Long-running heartbeat integration tests for AccountDeletionWorker and ExportWorker."""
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


class _RelMemDB(_MemDB):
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
def reldb(tmp_path, monkeypatch):
    d = _RelMemDB()
    for name in ("users", "sessions", "refresh_tokens", "relationships", "export_jobs"):
        _patch_lt_lte(getattr(d, name))
    email_service.clear_outbox()
    monkeypatch.setattr(auth_repository, "db", lambda: d)
    monkeypatch.setattr(get_settings(), "export_storage_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(get_settings(), "export_ttl_hours", 1)
    return d, tmp_path / "exports"


def test_deletion_heartbeat_renews_during_long_run_and_cleans_export_artifact(reldb):
    d, export_dir = reldb
    export_dir.mkdir(parents=True, exist_ok=True)
    _register_verified("keep2@example.com", "Keep Two")
    _register_verified("longdel@example.com", "Long Delete")
    keep_id = d.users.rows[0]["_id"]
    log = _login("longdel@example.com").json()
    tok, uid = log["access_token"], log["user"]["id"]

    # Create a real export artifact file on disk owned by longdel
    artifact = export_dir / "exp-owned.json"
    artifact.write_text('{"data":"secret"}', encoding="utf-8")
    d.export_jobs.rows.append({
        "_id": "exp-owned", "export_id": "exp-owned", "user_id": uid,
        "status": "ready", "artifact_path": str(artifact),
    })
    d.athlete_measurements.rows.append({"user_id": uid, "weight_kg": 71})
    d.athlete_measurements.rows.append({"user_id": keep_id, "weight_kg": 81})

    assert client.request("DELETE", "/api/v1/account", headers={"Authorization": f"Bearer {tok}"}, json={"confirmation": "DELETE", "password": STRONG_PW}).status_code == 200
    target = next(u for u in d.users.rows if u["_id"] == uid)
    target["delete_after"] = datetime.now(timezone.utc) - timedelta(seconds=5)

    # Make delete_many slow so deletion takes longer than the 0.3s lease
    orig_dm = d.athlete_measurements.delete_many

    async def slow_dm(q):
        await asyncio.sleep(0.32)
        return await orig_dm(q)

    d.athlete_measurements.delete_many = slow_dm

    async def go():
        claimed = await deletion_worker.claim_due_deletion("del-w1", lease_seconds=1)
        assert claimed is not None

        task = asyncio.create_task(
            deletion_worker.process_deletion_job(
                claimed, "del-w1", claimed["deletion_token"],
                lease_seconds=1, heartbeat_interval=0.07,
            )
        )
        await asyncio.sleep(0.18)
        # Competing worker CANNOT claim while heartbeat keeps lease valid!
        assert await deletion_worker.claim_due_deletion("del-w2", lease_seconds=1) is None

        res = await task
        assert res["status"] == "deleted"
        assert res["heartbeat_count"] >= 2
        assert res["deletion_progress"]["export_artifacts"] == "done"
        assert not artifact.exists()
        assert any(r.get("user_id") == keep_id for r in d.athlete_measurements.rows)

    asyncio.run(go())


def test_export_heartbeat_renews_during_long_run_and_blocks_competing_worker(reldb, monkeypatch):
    d, _ = reldb
    _register_verified("longexp@example.com", "Long Export")
    log = _login("longexp@example.com").json()
    tok, uid = log["access_token"], log["user"]["id"]

    cr = client.post("/api/v1/account/exports", headers={"Authorization": f"Bearer {tok}"})
    assert cr.status_code == 202
    eid = cr.json()["export_id"]

    orig_stream = export_service.stream_account_export

    async def slow_stream(user_id: str, batch_size: int = 100):
        async for chunk in orig_stream(user_id, batch_size=batch_size):
            await asyncio.sleep(0.04)
            yield chunk

    monkeypatch.setattr(export_service, "stream_account_export", slow_stream)

    async def go():
        claimed = await export_service.claim_next_export("exp-w1")
        assert claimed is not None

        task = asyncio.create_task(
            export_service.process_export_job(
                claimed, "exp-w1", claimed["export_token"],
                lease_seconds=1, heartbeat_interval=0.07,
            )
        )
        await asyncio.sleep(0.16)
        # Competing worker CANNOT claim the active export job!
        assert await export_service.claim_next_export("exp-w2") is None

        res = await task
        assert res["status"] == "ready"
        assert res["heartbeat_count"] >= 2

    asyncio.run(go())

    dl = client.get(f"/api/v1/account/exports/{eid}/download", headers={"Authorization": f"Bearer {tok}"})
    assert dl.status_code == 200 and dl.json()["export_format"] == "athletix.account.v3"
