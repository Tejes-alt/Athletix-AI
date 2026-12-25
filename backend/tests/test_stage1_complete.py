"""Comprehensive Stage 1 completion, integrity regression, worker recovery, DOCX, health, and security tests."""
import asyncio, io, uuid, zipfile
from datetime import datetime, timedelta, timezone
import chromadb
import pytest
from docx import Document
from fastapi.testclient import TestClient
from app.core.config import get_settings
from app.main import app
from app.rag import ingestion, kb
from app.schemas.coach import CoachingFeedback as F
from app.services import evidence
from test_ingestion import FakeStore

client = TestClient(app)
TOKEN = "test-admin-token-long-enough-12345"
HDR = {"X-Admin-Token": TOKEN}
META = dict(title="Squat Mechanics", author="Smith", url="https://example.org/squat", topic="squat", sport="fitness", doi="10.1234/squat.2025", verified=False, review_status="pending", is_shared=True)


@pytest.fixture
def env(tmp_path, monkeypatch):
    store = FakeStore()
    col = kb.collection(chromadb.PersistentClient(str(tmp_path / "chroma")))
    s = get_settings()
    monkeypatch.setattr(s, "kb_admin_token", TOKEN)
    monkeypatch.setattr(s, "enable_ingestion_worker", False)
    monkeypatch.setattr(s, "embedding_cache_path", str(tmp_path / "cache.db"))
    monkeypatch.setattr(s, "ingestion_retry_base_seconds", 0.0)
    monkeypatch.setattr(ingestion, "records", lambda: store)
    monkeypatch.setattr(kb, "collection", lambda client=None: col)

    async def fake_embed(texts, kind):
        return [[1.0, 0.0] for _ in texts]

    monkeypatch.setattr(kb, "embed", fake_embed)
    return store, col


def _make_docx_bytes(paragraphs: list[str], table_rows: list[list[str]] | None = None) -> bytes:
    doc = Document()
    for p in paragraphs:
        doc.add_paragraph(p)
    if table_rows:
        tbl = doc.add_table(rows=len(table_rows), cols=len(table_rows[0]))
        for i, row in enumerate(table_rows):
            for j, cell_val in enumerate(row):
                tbl.cell(i, j).text = cell_val
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ---------- 1. Explicit Integrity Regression Tests ----------

def test_regression_approval_blocked_unless_ingestion_completed(env):
    store, col = env
    doc = asyncio.run(kb.ingest("a.txt", b"Knee angle evidence.", META, col))["doc"]
    for status in ("queued", "processing", "failed"):
        store.d[doc] = {"_id": doc, "status": status}
        r = client.patch(f"/api/v1/knowledge/{doc}/review", headers=HDR, json={"approve": True, "reviewer": "Alice"})
        assert r.status_code == 409, f"Expected 409 when status={status}, got {r.status_code}"
    store.d[doc]["status"] = "completed"
    r = client.patch(f"/api/v1/knowledge/{doc}/review", headers=HDR, json={"approve": True, "reviewer": "Alice"})
    assert r.status_code == 200 and r.json()["approved"] is True


def test_regression_delete_removes_ingestion_record_and_restores_superseded(env):
    store, col = env
    v1 = asyncio.run(kb.ingest("v1.txt", b"Version one squat guidance.", META, col))["doc"]
    store.d[v1] = {"_id": v1, "status": "completed"}
    assert client.patch(f"/api/v1/knowledge/{v1}/review", headers=HDR, json={"approve": True, "reviewer": "Alice"}).status_code == 200

    v2 = asyncio.run(kb.ingest("v2.txt", b"Version two squat guidance.", META, col, replaces=v1))["doc"]
    store.d[v2] = {"_id": v2, "status": "completed"}
    assert client.patch(f"/api/v1/knowledge/{v2}/review", headers=HDR, json={"approve": True, "reviewer": "Alice"}).status_code == 200

    # v1 is superseded, v2 is active
    assert [s["text"] for s in asyncio.run(kb.retrieve("squat", col))] == ["Version two squat guidance."]

    # Delete active v2 -> removes Mongo ingestion record AND restores v1 as approved!
    assert client.delete(f"/api/v1/knowledge/{v2}", headers=HDR).status_code == 204
    assert v2 not in store.d
    assert [s["text"] for s in asyncio.run(kb.retrieve("squat", col))] == ["Version one squat guidance."]


def test_regression_truncated_doi_rejected():
    sources = [dict(
        id="S1", title="T", author="A", url="https://example.org/p",
        doi="10.1234/squat.2025", published="2025", page=1,
        text="Full DOI is 10.1234/squat.2025.", reference="[S1] A, T. https://example.org/p",
    )]
    # Exact DOI is allowed
    evidence.check(F(summary="Confirmed by 10.1234/squat.2025 [S1]."), sources)
    # Truncated DOI prefix and incomplete suffix must be rejected
    for bad in ("See 10.1234/squat [S1].", "See 10.1234/ [S1].", "See 10.1234/squat.202 [S1]."):
        with pytest.raises(ValueError, match="Unsupported DOI or URL"):
            evidence.check(F(summary=bad), sources)


# ---------- 2. DOCX Extraction & Upload Validation ----------

def test_docx_extraction_paragraphs_and_tables(env):
    _, col = env
    raw = _make_docx_bytes(
        ["Squat depth depends on ankle dorsiflexion."],
        [["Joint", "Observation"], ["Knee", "Tracks over toes"]],
    )
    out = kb.pages("study.docx", raw)
    joined = " ".join(t for _, t in out)
    assert "ankle dorsiflexion" in joined
    assert "Knee | Tracks over toes" in joined

    res = asyncio.run(kb.ingest("study.docx", raw, META, col))
    assert not res["duplicate"] and res["chunks"] >= 1


def test_upload_validation_security():
    with pytest.raises(ValueError, match="empty"):
        kb.validate_upload("a.txt", b"")
    with pytest.raises(ValueError, match="PDF"):
        kb.validate_upload("fake.pdf", b"not a pdf", "application/pdf")
    with pytest.raises(ValueError, match="DOCX"):
        kb.validate_upload("fake.docx", b"not a zip", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    # Valid zip missing word/document.xml
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr("hello.txt", "hi")
    with pytest.raises(ValueError, match="word/document.xml"):
        kb.validate_upload("bad.docx", buf.getvalue())
    # Binary null bytes disguised as txt
    with pytest.raises(ValueError, match="Binary"):
        kb.validate_upload("bin.txt", b"abc\x00def")
    # Path traversal sanitized
    assert kb.sanitize_filename("../../etc/passwd.txt") == "passwd.txt"
    assert kb.sanitize_filename("C:\\secret\\report.pdf") == "report.pdf"
    # Invalid metadata DOI / URL
    with pytest.raises(ValueError, match="DOI"):
        kb.validate_doi("not-a-doi")
    with pytest.raises(ValueError, match="URL"):
        kb.validate_url("ftp://example.org/file")


# ---------- 3. Background Upload (202), Worker Fencing, Lease Recovery ----------

def test_upload_returns_202_immediately_and_job_is_durable(env):
    store, col = env
    r = client.post(
        "/api/v1/knowledge",
        headers=HDR,
        files={"file": ("notes.txt", b"Hip hinge cues for squats.", "text/plain")},
        data={"title": "Hip Hinge", "author": "Coach", "url": "https://example.org/hip", "topic": "squat"},
    )
    assert r.status_code == 202
    body = r.json()
    assert body["status"] == "queued" and body["job_id"] and body["doc"]
    # Job exists in DB before any worker has run; Chroma is still empty
    assert body["doc"] in store.d and store.d[body["doc"]]["status"] == "queued"
    assert len(col.get()["ids"]) == 0

    # Job detail endpoint hides raw bytes
    detail = client.get(f"/api/v1/knowledge/ingestions/{body['job_id']}", headers=HDR)
    assert detail.status_code == 200
    assert "raw" not in detail.json() and detail.json()["status"] == "queued"


def test_fencing_token_prevents_old_worker_overwrite(env):
    store, col = env

    async def go():
        enq = await ingestion.enqueue("doc.txt", b"Stable biomechanics content.", META)
        doc = enq["doc"]
        w1 = await ingestion.claim_next("worker-1", lease_seconds=1)
        assert w1 is not None
        old_token = w1["lease_token"]

        # Simulate expired lease taken over by worker-2
        store.d[doc]["lease_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=10)
        w2 = await ingestion.claim_next("worker-2", lease_seconds=60)
        assert w2 is not None and w2["worker_id"] == "worker-2" and w2["lease_token"] != old_token

        # Old worker tries to update state and heartbeat with stale token -> blocked!
        assert await ingestion.put(doc, owner_worker="worker-1", owner_token=old_token, stage="stale") is False
        assert await ingestion.heartbeat(doc, "worker-1", old_token) is False
        assert store.d[doc]["worker_id"] == "worker-2"

        # Active worker heartbeat succeeds
        assert await ingestion.heartbeat(doc, "worker-2", w2["lease_token"]) is True

    asyncio.run(go())


def test_recover_stale_requeues_or_fails_on_exhaustion(env):
    store, _ = env

    async def go():
        enq = await ingestion.enqueue("s.txt", b"Content for recovery.", META)
        doc = enq["doc"]
        store.d[doc].update(
            status="processing", worker_id="dead", lease_token="old",
            lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=5), retries=0, max_retries=2,
        )
        assert await ingestion.recover_stale() == 1
        assert store.d[doc]["status"] == "queued" and store.d[doc]["retries"] == 1

        # Exhaust retries -> transitions to failed
        store.d[doc].update(
            status="processing", lease_token="old2",
            lease_expires_at=datetime.now(timezone.utc) - timedelta(seconds=5), retries=2, max_retries=2,
        )
        assert await ingestion.recover_stale() == 1
        assert store.d[doc]["status"] == "failed" and store.d[doc]["error_category"] == "interrupted"

    asyncio.run(go())


# ---------- 4. Document Administration (Detail, Metadata Edit, Search/Pagination) ----------

def test_knowledge_admin_detail_metadata_edit_and_pagination(env):
    store, col = env
    for i in range(3):
        d = asyncio.run(kb.ingest(f"d{i}.txt", f"Squat study number {i}.".encode(), {**META, "title": f"Study {i}"}, col))["doc"]
        store.d[d] = {"_id": d, "status": "completed"}

    # Paginated listing
    page = client.get("/api/v1/knowledge?limit=2&skip=0", headers=HDR).json()
    assert page["total"] == 3 and len(page["items"]) == 2
    target = page["items"][0]["doc"]

    # Detail includes version history
    det = client.get(f"/api/v1/knowledge/{target}", headers=HDR)
    assert det.status_code == 200 and len(det.json()["versions"]) == 1

    # Metadata edit validates DOI and updates ChromaDB
    bad = client.patch(f"/api/v1/knowledge/{target}", headers=HDR, json={"doi": "invalid"})
    assert bad.status_code == 422
    ok = client.patch(f"/api/v1/knowledge/{target}", headers=HDR, json={"title": "Renamed Study", "doi": "10.9999/renamed"})
    assert ok.status_code == 200 and ok.json()["title"] == "Renamed Study" and ok.json()["doi"] == "10.9999/renamed"


# ---------- 5. Health Endpoints & Security Headers ----------

def test_health_endpoints_and_security_headers(monkeypatch):
    async def ok():
        return True

    async def down():
        return False

    async def ollama_ok():
        return {"status": "healthy", "embedding_model_ready": True}

    live = client.get("/health/live")
    assert live.status_code == 200 and live.json()["status"] == "healthy"
    assert live.headers["x-content-type-options"] == "nosniff"
    assert live.headers["x-frame-options"] == "DENY"

    monkeypatch.setattr("app.main.mongo_ok", ok)
    monkeypatch.setattr("app.main.chroma_ok", down)
    monkeypatch.setattr("app.main.ollama_embedding_status", ollama_ok)
    assert client.get("/health/ready").status_code == 503
    h = client.get("/health").json()
    assert h["status"] == "degraded" and h["overall"] == "degraded"
    assert "mongo_uri" not in str(h)

    monkeypatch.setattr(get_settings(), "enable_ingestion_worker", False)
    monkeypatch.setattr("app.main.chroma_ok", ok)
    assert client.get("/health/ready").status_code == 200
    # Readiness must return 503 if Ollama embedding model is unavailable
    async def ollama_down():
        return {"status": "degraded", "embedding_model_ready": False}
    monkeypatch.setattr("app.main.ollama_embedding_status", ollama_down)
    r503 = client.get("/health/ready")
    assert r503.status_code == 503
    assert r503.json()["dependencies"]["ollama"]["embedding_model_ready"] is False


def test_admin_auth_bearer_and_prod_token_check(env, monkeypatch):
    assert client.get("/api/v1/knowledge").status_code == 403
    assert client.get("/api/v1/knowledge", headers={"Authorization": f"Bearer {TOKEN}"}).status_code == 200
    s = get_settings()
    monkeypatch.setattr(s, "app_env", "production")
    monkeypatch.setattr(s, "kb_admin_token", "short")
    assert client.get("/api/v1/knowledge", headers={"X-Admin-Token": "short"}).status_code == 503


def test_model_router_tracks_request_id_category_and_retry(monkeypatch):
    from app.genai import model_router
    s = get_settings()
    monkeypatch.setattr(s, "ai_primary_provider", "ollama")
    monkeypatch.setattr(s, "ai_fallback_providers", "")
    monkeypatch.setattr(s, "ollama_model", "test-model")
    monkeypatch.setattr(s, "ai_max_retries", 1)

    recorded, calls = [], []

    async def fake_provider(settings, system, prompt, schema):
        calls.append(1)
        if len(calls) == 1:
            return "not-json", 10, 5
        return "ok-json", 12, 8

    async def fake_record(row):
        recorded.append(row)

    monkeypatch.setitem(model_router.PROVIDERS, "ollama", fake_provider)

    def parse(text):
        if text != "ok-json":
            raise ValueError("bad json")
        return {"ok": True}

    out, meta = asyncio.run(
        model_router.generate(s, "sys", "prompt", {}, parse, fake_record, category="explain")
    )
    assert out == {"ok": True} and meta["provider"] == "ollama"
    assert len(recorded) == 2
    assert recorded[0]["category"] == "explain" and recorded[0]["retry_count"] == 0 and recorded[0]["status"] == "invalid_response"
    assert recorded[1]["category"] == "explain" and recorded[1]["retry_count"] == 1 and recorded[1]["status"] == "ok"
    assert recorded[0]["request_id"] != recorded[1]["request_id"]


# ---------- Final Defect Correction Regression Tests ----------

def test_expired_worker_cannot_commit_or_schedule_retry_on_reassigned_job(env):
    store, col = env

    async def go():
        enq = await ingestion.enqueue("race.txt", b"Biomechanics race test.", META)
        doc = enq["doc"]
        w1 = await ingestion.claim_next("worker-1", lease_seconds=1)
        old_token = w1["lease_token"]

        # Simulate lease expiration and takeover by worker-2
        store.d[doc]["lease_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=5)
        w2 = await ingestion.claim_next("worker-2", lease_seconds=60)
        assert w2["worker_id"] == "worker-2" and w2["lease_token"] != old_token

        # Old worker tries to finish job via process_job -> MUST abort with lease_lost and not touch worker-2's state
        out = await ingestion.process_job(w1, "worker-1", old_token, col=col)
        assert out["status"] == "lease_lost"
        assert store.d[doc]["worker_id"] == "worker-2"
        assert store.d[doc]["status"] == "processing"
        # No orphaned pending vectors left behind
        assert len(col.get()["ids"]) == 0

    asyncio.run(go())


def test_atomic_deletion_blocks_worker_completion_and_preserves_other_docs(env):
    store, col = env

    async def go():
        other = await kb.ingest("other.txt", b"Other active squat doc.", {**META, "title": "Other"}, col)
        kb.review(col, other["doc"], True, "alice")

        enq = await ingestion.enqueue("del.txt", b"Doc deleted mid-flight.", {**META, "title": "ToDelete"})
        doc = enq["doc"]
        rec = await ingestion.claim_next("worker-1")

        # Cannot delete while actively processing
        state, _ = await ingestion.begin_delete(doc)
        assert state == "processing"
        assert client.delete(f"/api/v1/knowledge/{doc}", headers=HDR).status_code == 409

        # Once status is queued, atomic begin_delete transitions to 'deleting' and blocks claiming
        store.d[doc]["status"] = "queued"
        store.d[doc]["worker_id"] = None
        store.d[doc]["lease_token"] = None
        state2, _ = await ingestion.begin_delete(doc)
        assert state2 == "deleting"
        assert await ingestion.claim_next("worker-2") is None
        assert await ingestion.finish_delete(doc) is True
        assert doc not in store.d
        # Other active doc is completely untouched
        assert [s["text"] for s in await kb.retrieve("squat", col)] == ["Other active squat doc."]

    asyncio.run(go())


def test_legacy_document_without_ingestion_record_cannot_be_approved(env):
    _, col = env
    doc = asyncio.run(kb.ingest("legacy.txt", b"Legacy unrecorded doc.", META, col))["doc"]
    r = client.patch(f"/api/v1/knowledge/{doc}/review", headers=HDR, json={"approve": True, "reviewer": "spoof"})
    assert r.status_code == 409
    assert "Legacy document" in r.json()["detail"]


def test_authenticated_admin_identity_overrides_spoofed_reviewer(env, monkeypatch):
    import json
    store, col = env
    s = get_settings()
    alice_tok = "alice-super-secret-token-123456"
    monkeypatch.setattr(s, "kb_admin_tokens", json.dumps({"alice": alice_tok}))

    doc = asyncio.run(kb.ingest("auth.txt", b"Authenticated review doc.", META, col))["doc"]
    store.d[doc] = {"_id": doc, "status": "completed"}

    r = client.patch(
        f"/api/v1/knowledge/{doc}/review",
        headers={"X-Admin-Token": alice_tok},
        json={"approve": True, "reviewer": "eve-spoofed"},
    )
    assert r.status_code == 200
    assert r.json()["reviewer"] == "alice"
    saved = col.get(where={"doc": doc}, include=["metadatas"])["metadatas"][0]
    assert saved["reviewer"] == "alice"


def test_unified_kb_listing_includes_unindexed_jobs(env):
    store, col = env
    # One completed doc in ChromaDB + MongoDB
    done = asyncio.run(kb.ingest("done.txt", b"Completed doc.", {**META, "title": "Done"}, col))["doc"]
    store.d[done] = {"_id": done, "doc": done, "job_id": "j1", "filename": "done.txt", "status": "completed", "meta": {**META, "title": "Done"}, "chunks": 1}
    # One queued job NOT yet in ChromaDB
    enq = asyncio.run(ingestion.enqueue("pending.txt", b"Still queued doc.", {**META, "title": "Pending Job"}))

    r = client.get("/api/v1/knowledge?include_jobs=true&limit=10&skip=0", headers=HDR)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    by_id = {item["doc"]: item for item in body["items"]}
    assert by_id[done]["ingestion_status"] == "completed"
    assert by_id[enq["doc"]]["ingestion_status"] == "queued"

    # Filter specifically by ingestion_status=queued
    fq = client.get("/api/v1/knowledge?include_jobs=true&ingestion_status=queued", headers=HDR).json()
    assert len(fq) == 1 and fq[0]["doc"] == enq["doc"]


def test_worker_reports_degraded_when_startup_recovery_fails(monkeypatch):
    from app.rag.worker import IngestionWorker
    w = IngestionWorker("w-init-fail")
    w.running = True

    async def boom():
        raise RuntimeError("mongo down")

    monkeypatch.setattr(ingestion, "ensure_indexes", boom)
    ok = asyncio.run(w._try_initialize())
    assert ok is False
    st = w.status()
    assert st["status"] == "degraded" and st["initialized"] is False and st["ready"] is False and st["last_error"] is not None


# ---------- Final Verification Regression Tests (Items 1, 3, 4, 5) ----------

def test_expired_lease_blocks_unclaimed_worker_completion_failure_and_heartbeat(env):
    store, col = env

    async def go():
        enq = await ingestion.enqueue("exp.txt", b"Lease expiry enforcement test.", META)
        doc = enq["doc"]
        w1 = await ingestion.claim_next("worker-1", lease_seconds=1)
        token = w1["lease_token"]

        # Lease expires, NO other worker claims it yet
        store.d[doc]["lease_expires_at"] = datetime.now(timezone.utc) - timedelta(seconds=5)

        # Heartbeat renewal MUST fail after lease expiration
        assert await ingestion.heartbeat(doc, "worker-1", token) is False
        # Direct update MUST fail after lease expiration
        assert await ingestion.put(doc, owner_worker="worker-1", owner_token=token, stage="late") is False
        # process_job completion MUST abort with lease_lost and leave zero orphaned vectors
        out = await ingestion.process_job(w1, "worker-1", token, col=col)
        assert out["status"] == "lease_lost"
        assert len(col.get()["ids"]) == 0
        assert store.d[doc]["status"] == "processing"

    asyncio.run(go())


def test_concurrent_delete_ownership_token_and_rollback(env):
    store, _ = env

    async def go():
        enq = await ingestion.enqueue("cdel.txt", b"Concurrent delete test.", META)
        doc = enq["doc"]
        store.d[doc]["status"] = "completed"

        # Two simultaneous deletion attempts -> exactly ONE acquires ownership
        (s1, r1), (s2, r2) = await asyncio.gather(ingestion.begin_delete(doc), ingestion.begin_delete(doc))
        statuses = sorted([s1, s2])
        assert statuses == ["already_deleting", "deleting"]
        owner_rec = r1 if s1 == "deleting" else r2
        delete_token = owner_rec["delete_token"]

        # Wrong delete token CANNOT finish or roll back deletion
        assert await ingestion.finish_delete(doc, "wrong-token") is False
        assert await ingestion.rollback_delete(doc, "wrong-token", "completed") is False
        assert store.d[doc]["status"] == "deleting"

        # Owner CAN roll back on failure, then re-acquire and finish cleanly
        assert await ingestion.rollback_delete(doc, delete_token, "completed") is True
        assert store.d[doc]["status"] == "completed"

        s3, r3 = await ingestion.begin_delete(doc)
        assert s3 == "deleting"
        assert await ingestion.finish_delete(doc, r3["delete_token"]) is True
        assert doc not in store.d

    asyncio.run(go())


def test_db_level_ingestion_pagination_and_filtering(env):
    store, _ = env
    for i in range(5):
        asyncio.run(
            ingestion.enqueue(
                f"paper_{i}.txt",
                f"Biomechanics paper content {i}.".encode(),
                {**META, "title": f"Biomechanics {i}", "topic": "squat" if i % 2 == 0 else "deadlift"},
            )
        )
    # Mark first two as failed
    keys = sorted(store.d.keys())
    store.d[keys[0]]["status"] = "failed"
    store.d[keys[1]]["status"] = "failed"

    r = client.get("/api/v1/knowledge/ingestions?limit=2&skip=0", headers=HDR)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 5 and len(body["items"]) == 2 and body["limit"] == 2 and body["skip"] == 0

    rf = client.get("/api/v1/knowledge/ingestions?status=failed&limit=10", headers=HDR).json()
    assert rf["total"] == 2 and all(item["status"] == "failed" for item in rf["items"])

    rq = client.get("/api/v1/knowledge/ingestions?q=Biomechanics%203&limit=10", headers=HDR).json()
    assert rq["total"] == 1 and rq["items"][0]["meta"]["title"] == "Biomechanics 3"


def test_large_collection_600_docs_paginates_past_500_without_chroma_scan(env):
    store, _ = env
    base_ts = datetime(2026, 1, 1, tzinfo=timezone.utc)
    for i in range(600):
        doc_id = f"doc{i:04d}"
        store.d[doc_id] = {
            "_id": doc_id,
            "doc": doc_id,
            "job_id": f"job-{i}",
            "filename": f"file_{i}.txt",
            "status": "completed" if i % 2 == 0 else "queued",
            "review_status": "approved" if i % 4 == 0 else "pending",
            "stage": "completed" if i % 2 == 0 else "queued",
            "progress": 100 if i % 2 == 0 else 0,
            "chunks": 1 if i % 2 == 0 else 0,
            "uploaded_at": base_ts + timedelta(seconds=i),
            "meta": {
                "title": f"Study {i}",
                "author": "Author A" if i % 3 == 0 else "Author B",
                "url": "https://example.org/s",
                "topic": "squat",
                "sport": "fitness",
            },
        }

    # Fetch page well past the old 500-item cap
    r = client.get("/api/v1/knowledge?include_jobs=true&limit=25&skip=550", headers=HDR)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 600 and len(body["items"]) == 25 and body["skip"] == 550
    # Most recent uploaded_at first: skip 550 starts at doc0049
    assert body["items"][0]["doc"] == "doc0049"

    # Filter by review_status=approved (every 4th doc = 150 total)
    ra = client.get("/api/v1/knowledge?include_jobs=true&status=approved&limit=10&skip=0", headers=HDR).json()
    assert ra["total"] == 150 and all(x["review_status"] == "approved" for x in ra["items"])


def test_document_detail_works_without_indexed_vectors(env):
    enq = asyncio.run(ingestion.enqueue("unindexed.txt", b"Waiting for worker.", {**META, "title": "Queued Doc"}))
    r = client.get(f"/api/v1/knowledge/{enq['doc']}", headers=HDR)
    assert r.status_code == 200
    body = r.json()
    assert body["doc"] == enq["doc"] and body["ingestion_status"] == "queued" and body["chunks"] == 0


def test_recover_deleting_cleans_stale_partial_deletions(env):
    store, col = env
    doc = asyncio.run(kb.ingest("stale_del.txt", b"Orphaned vector doc.", META, col))["doc"]
    store.d[doc] = {
        "_id": doc,
        "doc": doc,
        "status": "deleting",
        "delete_token": "tok-123",
        "updated_at": datetime.now(timezone.utc) - timedelta(minutes=10),
    }
    assert len(col.get(where={"doc": doc})["ids"]) == 1
    cleaned = asyncio.run(ingestion.recover_deleting())
    assert cleaned == 1
    assert doc not in store.d
    assert len(col.get(where={"doc": doc})["ids"]) == 0
