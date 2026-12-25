"""Stage 2 Final Patch tests: independent deletion worker config & full async export job lifecycle."""
import asyncio, json
from datetime import datetime, timedelta, timezone
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from app.core.config import Settings, get_settings
from app.main import app
from app.repositories import auth_repository
from app.services import email_service, export_service
from test_stage2 import _MemCol, _MemDB, _login, _register_verified

client = TestClient(app)


class _PatchMemDB(_MemDB):
    def __init__(self):
        super().__init__()
        self.export_jobs = _MemCol(unique_fields=("export_id",))


def _patch_lt(col):
    orig = col._match

    def _match(r, q):
        for k, v in q.items():
            if isinstance(v, dict) and "$lt" in v:
                val = r.get(k)
                if val is None or not (val < v["$lt"]):
                    return False
        cleaned = {}
        for k, v in q.items():
            if isinstance(v, dict):
                rest = {op: val for op, val in v.items() if op != "$lt"}
                if rest:
                    cleaned[k] = rest
            else:
                cleaned[k] = v
        return orig(r, cleaned)

    col._match = _match


@pytest.fixture
def patchdb(tmp_path, monkeypatch):
    d = _PatchMemDB()
    _patch_lt(d.export_jobs)
    email_service.clear_outbox()
    monkeypatch.setattr(auth_repository, "db", lambda: d)
    monkeypatch.setattr(get_settings(), "export_storage_dir", str(tmp_path / "exports"))
    monkeypatch.setattr(get_settings(), "export_ttl_hours", 1)
    return d, tmp_path / "exports"


def test_independent_account_deletion_worker_config():
    s1 = Settings(enable_ingestion_worker=False, enable_account_deletion_worker=True)
    assert s1.enable_ingestion_worker is False and s1.enable_account_deletion_worker is True
    s2 = Settings(enable_ingestion_worker=True, enable_account_deletion_worker=False)
    assert s2.enable_ingestion_worker is True and s2.enable_account_deletion_worker is False


def test_export_job_full_lifecycle_concurrency_ownership_download_expiry_and_retry(patchdb):
    d, export_dir = patchdb
    _register_verified("owner@example.com", "Owner User")
    _register_verified("other@example.com", "Other User")
    owner_log = _login("owner@example.com").json()
    owner_tok, owner_id = owner_log["access_token"], owner_log["user"]["id"]
    other_tok = _login("other@example.com").json()["access_token"]
    owner_hdr = {"Authorization": f"Bearer {owner_tok}"}
    other_hdr = {"Authorization": f"Bearer {other_tok}"}

    # Seed 600 measurements for owner
    for i in range(600):
        d.athlete_measurements.rows.append({
            "measurement_id": f"m{i}", "user_id": owner_id, "height_cm": 176.0, "weight_kg": 72.0,
            "measured_at": datetime.now(timezone.utc),
        })

    # 1. Create persistent queued job (returns 202 immediately)
    cr = client.post("/api/v1/account/exports", headers=owner_hdr)
    assert cr.status_code == 202
    job = cr.json()
    eid = job["export_id"]
    assert job["status"] == "queued" and "artifact_path" not in job

    async def go():
        # 2. Atomic claim: two workers compete, exactly ONE wins
        c1, c2 = await asyncio.gather(
            export_service.claim_next_export("exp-w1"),
            export_service.claim_next_export("exp-w2"),
        )
        winners = [c for c in (c1, c2) if c is not None]
        assert len(winners) == 1
        claimed = winners[0]

        # 3. Incrementally write export to private disk storage
        done = await export_service.process_export_job(claimed, claimed["worker_id"], claimed["export_token"], batch_size=100)
        assert done["status"] == "ready" and done["size_bytes"] > 1000
        assert "artifact_path" not in done and "export_token" not in done

    asyncio.run(go())

    # 4. Status & ownership enforcement
    assert client.get(f"/api/v1/account/exports/{eid}", headers=other_hdr).status_code == 403
    assert client.get(f"/api/v1/account/exports/{eid}/download", headers=other_hdr).status_code == 403
    st = client.get(f"/api/v1/account/exports/{eid}", headers=owner_hdr)
    assert st.status_code == 200 and st.json()["status"] == "ready"

    # 5. Authenticated download returns valid JSON with ALL 600 measurements and 0 secrets
    dl = client.get(f"/api/v1/account/exports/{eid}/download", headers=owner_hdr)
    assert dl.status_code == 200
    payload = dl.json()
    assert payload["export_format"] == "athletix.account.v3"
    assert len(payload["measurements"]) == 600
    assert "password_hash" not in dl.text

    # 6. Expiration & artifact cleanup deletes file from disk
    artifact = Path(d.export_jobs.rows[0]["artifact_path"])
    assert artifact.is_file()
    d.export_jobs.rows[0]["expires_at"] = datetime.now(timezone.utc) - timedelta(minutes=5)
    assert asyncio.run(export_service.cleanup_expired_exports()) == 1
    assert not artifact.exists()
    assert d.export_jobs.rows[0]["status"] == "expired"
    assert client.get(f"/api/v1/account/exports/{eid}/download", headers=owner_hdr).status_code == 409

    # 7. Retry after failure transitions failed -> queued
    d.export_jobs.rows[0]["status"] = "failed"
    d.export_jobs.rows[0]["retries"] = 0
    rt = client.post(f"/api/v1/account/exports/{eid}/retry", headers=owner_hdr)
    assert rt.status_code == 200 and rt.json()["status"] == "queued" and rt.json()["retries"] == 1
