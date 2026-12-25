"""Durable MongoDB-backed ingestion job queue with atomic claiming, leases, fencing tokens, retry backoff, and atomic deletion."""
import asyncio, hashlib, logging, uuid
from datetime import datetime, timedelta, timezone
import httpx
from pymongo import AsyncMongoClient, ReturnDocument
from pymongo.errors import DuplicateKeyError
from app.core.config import get_settings
from app.rag import kb

log = logging.getLogger(__name__)
MAX_RETRIES = 3
STALE = timedelta(minutes=15)
_client = None
_wakeup: asyncio.Event | None = None


def get_wakeup() -> asyncio.Event:
    global _wakeup
    if _wakeup is None:
        _wakeup = asyncio.Event()
    return _wakeup


def notify_new_job() -> None:
    if _wakeup is not None:
        _wakeup.set()


def records():
    global _client
    if _client is None:
        s = get_settings()
        _client = AsyncMongoClient(s.mongo_uri, serverSelectionTimeoutMS=1500, tz_aware=True)
    return _client.get_default_database(default=get_settings().mongo_db)["ingestions"]


async def ensure_indexes(col=None) -> None:
    col = col or records()
    await col.create_index([("status", 1), ("next_retry_at", 1), ("uploaded_at", 1)])
    await col.create_index([("status", 1), ("lease_expires_at", 1)])
    await col.create_index("job_id", unique=True, sparse=True)


def now() -> datetime:
    return datetime.now(timezone.utc)


def classify(e: BaseException) -> tuple[str, str]:
    if isinstance(e, UnicodeDecodeError):
        return "validation", "File is not valid UTF-8 text"
    if isinstance(e, ValueError):
        return "validation", str(e)[:200]
    if isinstance(e, asyncio.CancelledError):
        return "interrupted", "Processing was interrupted"
    if isinstance(e, httpx.HTTPError):
        return "embedding", "Embedding service or model unavailable"
    return "indexing", "Vector store or indexing failure"


def is_transient(category: str) -> bool:
    return category in ("embedding", "indexing", "interrupted")


def backoff_delay(retries: int) -> float:
    base = get_settings().ingestion_retry_base_seconds
    return min(base * (2 ** max(0, retries - 1)), 300.0)


async def put(doc: str, *, owner_worker: str | None = None, owner_token: str | None = None, **fields) -> bool:
    """Update a job record. Enforces worker identity, fencing token, processing status, and unexpired lease."""
    ts = now()
    query: dict = {"_id": doc}
    if owner_worker is not None and owner_token is not None:
        query["worker_id"] = owner_worker
        query["lease_token"] = owner_token
        query["status"] = "processing"
        query["lease_expires_at"] = {"$gte": ts}
    res = await records().update_one(query, {"$set": {**fields, "updated_at": ts}})
    return bool(getattr(res, "matched_count", 0))


async def enqueue(filename: str, raw: bytes, meta: dict, replaces: str = "", content_type: str | None = None) -> dict:
    """Validate upload, persist original file and create a durable queued job. Returns immediately."""
    safe_name = kb.validate_upload(filename, raw, content_type)
    clean_meta = kb.validate_metadata(meta)
    scope = kb.ownership(clean_meta)
    clean_meta = {**clean_meta, **scope}
    checksum = hashlib.sha256(raw).hexdigest()
    doc = kb.document_id(raw, scope.get("owner_id", ""))
    job_id = str(uuid.uuid4())
    ts = now()
    s = get_settings()

    doc_record = {
        "_id": doc,
        "doc": doc,
        "job_id": job_id,
        "checksum": checksum,
        "filename": safe_name,
        "raw": raw,
        "meta": clean_meta,
        "replaces": (replaces or "").strip(),
        "status": "queued",
        "stage": "queued",
        "review_status": "pending",
        "verified": False,
        "reviewer": None,
        "reviewed_at": None,
        "progress": 0,
        "chunks": 0,
        "expected_chunks": 0,
        "total_chunks": 0,
        "processed_chunks": 0,
        "retries": 0,
        "max_retries": s.ingestion_max_retries,
        "duplicates": 0,
        "worker_id": None,
        "lease_token": None,
        "lease_expires_at": None,
        "next_retry_at": None,
        "uploaded_at": ts,
        "processing_at": None,
        "completed_at": None,
        "failed_at": None,
        "updated_at": ts,
        "duration_ms": None,
        "error_category": None,
        "error_message": None,
        "embedding_model": s.embedding_model,
    }
    try:
        await records().insert_one(doc_record)
    except DuplicateKeyError:
        existing = await records().find_one({"_id": doc}, {"raw": 0})
        if existing and existing.get("status") in ("completed", "queued", "processing", "duplicate", "deleting"):
            if existing.get("status") == "deleting":
                raise ValueError("Document is currently being deleted; try again shortly")
            await records().update_one(
                {"_id": doc, "status": {"$ne": "deleting"}},
                {"$inc": {"duplicates": 1}, "$set": {"updated_at": ts}},
            )
            return {
                "doc": doc,
                "job_id": existing.get("job_id") or job_id,
                "duplicate": True,
                "status": "duplicate",
                "chunks": existing.get("chunks", 0),
                "progress": existing.get("progress", 0),
            }
        # Previously failed: allow re-upload to requeue atomically
        requeue_fields = {k: v for k, v in doc_record.items() if k not in ("_id", "uploaded_at", "duplicates")}
        updated = await records().find_one_and_update(
            {"_id": doc, "status": "failed"},
            {"$set": requeue_fields, "$inc": {"duplicates": 1}},
            return_document=ReturnDocument.AFTER,
        )
        if not updated:
            return {"doc": doc, "job_id": job_id, "duplicate": True, "status": "duplicate", "chunks": 0}
    notify_new_job()
    return {
        "doc": doc,
        "job_id": job_id,
        "duplicate": False,
        "status": "queued",
        "chunks": 0,
        "progress": 0,
        "filename": safe_name,
    }


async def claim_next(worker_id: str, lease_seconds: int | None = None) -> dict | None:
    """Atomically claim one queued job (or an expired processing lease) using a unique fencing token."""
    ts = now()
    lease_sec = lease_seconds if lease_seconds is not None else get_settings().ingestion_lease_seconds
    lease_until = ts + timedelta(seconds=lease_sec)
    token = str(uuid.uuid4())
    query = {
        "$or": [
            {"status": "queued", "$or": [{"next_retry_at": None}, {"next_retry_at": {"$lte": ts}}]},
            {"status": "processing", "lease_expires_at": {"$lt": ts}},
        ]
    }
    update = {
        "$set": {
            "status": "processing",
            "stage": "claimed",
            "worker_id": worker_id,
            "lease_token": token,
            "lease_expires_at": lease_until,
            "processing_at": ts,
            "updated_at": ts,
        }
    }
    return await records().find_one_and_update(
        query, update, sort=[("uploaded_at", 1)], return_document=ReturnDocument.AFTER
    )


async def heartbeat(doc: str, worker_id: str, lease_token: str, lease_seconds: int | None = None) -> bool:
    """Extend lease expiration only if this worker still owns the fencing token and job is still processing."""
    ts = now()
    lease_sec = lease_seconds if lease_seconds is not None else get_settings().ingestion_lease_seconds
    return await put(
        doc,
        owner_worker=worker_id,
        owner_token=lease_token,
        lease_expires_at=ts + timedelta(seconds=lease_sec),
    )


async def begin_delete(doc: str) -> tuple[str, dict | None]:
    """Atomically acquire exclusive deletion ownership using a unique delete_token.

    Returns:
      ("deleting", record_with_delete_token) — caller exclusively owns deletion and must call finish_delete() or rollback_delete().
      ("already_deleting", record) — another deletion request already owns this document.
      ("processing", record) — actively leased by a worker; caller must reject with 409.
      ("missing", None) — no Mongo ingestion record exists.
    """
    existing = await records().find_one({"_id": doc}, {"raw": 0})
    if not existing:
        return "missing", None
    cur_status = existing.get("status")
    if cur_status == "processing":
        return "processing", existing
    if cur_status == "deleting":
        return "already_deleting", existing
    delete_token = str(uuid.uuid4())
    claimed = await records().find_one_and_update(
        {"_id": doc, "status": {"$in": ["queued", "completed", "failed", "duplicate"]}},
        {
            "$set": {
                "status": "deleting",
                "stage": "deleting",
                "delete_token": delete_token,
                "previous_status": cur_status,
                "worker_id": None,
                "lease_token": None,
                "lease_expires_at": None,
                "next_retry_at": None,
                "updated_at": now(),
            }
        },
        return_document=ReturnDocument.AFTER,
    )
    if not claimed:
        cur = await records().find_one({"_id": doc}, {"raw": 0})
        if not cur:
            return "missing", None
        if cur.get("status") == "processing":
            return "processing", cur
        if cur.get("status") == "deleting":
            return "already_deleting", cur
        return "missing", None
    return "deleting", claimed


async def rollback_delete(doc: str, delete_token: str, previous_status: str) -> bool:
    """Restore previous document status if deletion cleanup fails; fenced by delete_token."""
    res = await records().update_one(
        {"_id": doc, "status": "deleting", "delete_token": delete_token},
        {
            "$set": {
                "status": previous_status,
                "stage": previous_status,
                "delete_token": None,
                "previous_status": None,
                "updated_at": now(),
            }
        },
    )
    return bool(getattr(res, "matched_count", 0))


async def finish_delete(doc: str, delete_token: str | None = None) -> bool:
    query: dict = {"_id": doc, "status": "deleting"}
    if delete_token is not None:
        query["delete_token"] = delete_token
    res = await records().delete_one(query)
    return bool(getattr(res, "deleted_count", 0))


async def _cleanup_pending_vectors(doc: str, col=None) -> None:
    try:
        col = col or await asyncio.to_thread(kb.collection)
        await asyncio.to_thread(col.delete, where={"$and": [{"doc": doc}, {"review_status": "pending"}]})
    except Exception:
        log.warning("Pending vector cleanup failed for %s", doc)


async def _owns_lease(doc: str, worker_id: str, lease_token: str) -> bool:
    rec = await records().find_one(
        {
            "_id": doc,
            "worker_id": worker_id,
            "lease_token": lease_token,
            "status": "processing",
            "lease_expires_at": {"$gte": now()},
        },
        {"_id": 1},
    )
    return rec is not None


async def process_job(rec: dict, worker_id: str, lease_token: str, col=None) -> dict:
    """Execute one claimed ingestion job with strict worker/fencing checks, heartbeats, retries, and cleanup."""
    doc = rec["_id"]
    started = now()
    hb_interval = get_settings().ingestion_heartbeat_seconds
    lost_lease = asyncio.Event()

    async def _hb_loop():
        try:
            while True:
                await asyncio.sleep(hb_interval)
                ok = await heartbeat(doc, worker_id, lease_token)
                if not ok:
                    lost_lease.set()
                    log.warning("Lost lease for job %s (worker=%s)", doc, worker_id)
                    return
        except asyncio.CancelledError:
            return

    async def step(stage: str, **counts):
        if lost_lease.is_set():
            raise RuntimeError("Lease lost during processing")
        ok = await put(doc, owner_worker=worker_id, owner_token=lease_token, stage=stage, **counts)
        if not ok:
            lost_lease.set()
            raise RuntimeError("Lease lost during processing")

    hb_task = asyncio.create_task(_hb_loop())
    try:
        out = await kb.ingest(rec["filename"], bytes(rec["raw"]), rec["meta"], col, rec.get("replaces", ""), step)
        # Final fencing check: if deleted or reassigned while indexing, clean up any pending vectors we just wrote
        if lost_lease.is_set() or not await _owns_lease(doc, worker_id, lease_token):
            log.warning("Skipped final commit for %s: lease lost or document deleted", doc)
            if not out["duplicate"]:
                await _cleanup_pending_vectors(doc, col)
            return {"doc": doc, "status": "lease_lost", "chunks": 0}
        duration_ms = int((now() - started).total_seconds() * 1000)
        done: dict = {
            "status": "duplicate" if out["duplicate"] else "completed",
            "stage": "completed",
            "progress": 100,
            "completed_at": now(),
            "duration_ms": duration_ms,
            "worker_id": None,
            "lease_token": None,
            "lease_expires_at": None,
            "next_retry_at": None,
            "error_category": None,
            "error_message": None,
        }
        if not out["duplicate"]:
            done["chunks"] = out["chunks"]
            done["total_chunks"] = out["chunks"]
            done["processed_chunks"] = out["chunks"]
        ok = await put(doc, owner_worker=worker_id, owner_token=lease_token, **done)
        if not ok:
            log.warning("Skipped final commit for %s: lease reassigned during commit", doc)
            if not out["duplicate"]:
                await _cleanup_pending_vectors(doc, col)
            return {"doc": doc, "status": "lease_lost", "chunks": 0}
        return {**out, "status": done["status"]}
    except asyncio.CancelledError:
        if not lost_lease.is_set() and await _owns_lease(doc, worker_id, lease_token):
            await _cleanup_pending_vectors(doc, col)
            await put(
                doc,
                owner_worker=worker_id,
                owner_token=lease_token,
                status="queued",
                stage="queued",
                worker_id=None,
                lease_token=None,
                lease_expires_at=None,
                next_retry_at=None,
                error_category="interrupted",
                error_message="Worker shut down; job requeued",
            )
        raise
    except Exception as e:
        if lost_lease.is_set() or not await _owns_lease(doc, worker_id, lease_token):
            log.warning("Job %s aborted after lease loss; not mutating state", doc)
            return {"doc": doc, "status": "lease_lost", "chunks": 0}
        await _cleanup_pending_vectors(doc, col)
        category, message = classify(e)
        retries = int(rec.get("retries", 0))
        max_retries = int(rec.get("max_retries", get_settings().ingestion_max_retries))
        duration_ms = int((now() - started).total_seconds() * 1000)
        log.warning("Ingestion %s failed (%s): %s", doc, category, type(e).__name__)
        if is_transient(category) and retries < max_retries:
            new_retries = retries + 1
            delay = backoff_delay(new_retries)
            ok = await put(
                doc,
                owner_worker=worker_id,
                owner_token=lease_token,
                status="queued",
                stage="retry_scheduled",
                retries=new_retries,
                next_retry_at=now() + timedelta(seconds=delay),
                worker_id=None,
                lease_token=None,
                lease_expires_at=None,
                duration_ms=duration_ms,
                error_category=category,
                error_message=message,
            )
            if not ok:
                return {"doc": doc, "status": "lease_lost", "chunks": 0}
            return {"doc": doc, "status": "queued", "retry_scheduled": True, "error_category": category}
        ok = await put(
            doc,
            owner_worker=worker_id,
            owner_token=lease_token,
            status="failed",
            stage="failed",
            failed_at=now(),
            worker_id=None,
            lease_token=None,
            lease_expires_at=None,
            next_retry_at=None,
            duration_ms=duration_ms,
            error_category=category,
            error_message=message,
        )
        if not ok:
            return {"doc": doc, "status": "lease_lost", "chunks": 0}
        return {"doc": doc, "status": "failed", "error_category": category, "error_message": message}
    finally:
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass


async def recover_stale() -> int:
    """Requeue processing jobs whose leases have expired (or mark failed if retries exhausted)."""
    ts = now()
    col = records()
    recovered = 0
    cursor = col.find({"status": "processing", "lease_expires_at": {"$lt": ts}}, {"raw": 0})
    rows = await cursor.to_list(200)
    for r in rows:
        doc = r["_id"]
        retries = int(r.get("retries", 0))
        max_retries = int(r.get("max_retries", get_settings().ingestion_max_retries))
        old_token = r.get("lease_token")
        q = {"_id": doc, "status": "processing", "lease_token": old_token}
        if retries < max_retries:
            res = await col.update_one(q, {
                "$set": {
                    "status": "queued",
                    "stage": "recovered",
                    "worker_id": None,
                    "lease_token": None,
                    "lease_expires_at": None,
                    "next_retry_at": ts,
                    "error_category": "interrupted",
                    "error_message": "Recovered after expired worker lease",
                    "updated_at": ts,
                },
                "$inc": {"retries": 1},
            })
        else:
            res = await col.update_one(q, {
                "$set": {
                    "status": "failed",
                    "stage": "failed",
                    "failed_at": ts,
                    "worker_id": None,
                    "lease_token": None,
                    "lease_expires_at": None,
                    "error_category": "interrupted",
                    "error_message": "Processing was interrupted and retry limit was reached",
                    "updated_at": ts,
                }
            })
        if getattr(res, "matched_count", 0):
            recovered += 1
    if recovered:
        notify_new_job()
    return recovered


async def retry(doc: str, col=None) -> dict | None:
    """Atomic manual retry: move a failed record back to queued (does not block the HTTP thread)."""
    max_retries = get_settings().ingestion_max_retries
    ts = now()
    rec = await records().find_one_and_update(
        {"_id": doc, "status": "failed", "retries": {"$lt": max_retries}},
        {
            "$set": {
                "status": "queued",
                "stage": "queued",
                "progress": 0,
                "worker_id": None,
                "lease_token": None,
                "lease_expires_at": None,
                "next_retry_at": None,
                "last_retry_at": ts,
                "updated_at": ts,
            },
            "$inc": {"retries": 1},
        },
        return_document=ReturnDocument.AFTER,
    )
    if not rec:
        return None
    await _cleanup_pending_vectors(doc, col)
    notify_new_job()
    return {"doc": doc, "job_id": rec.get("job_id"), "status": "queued", "retries": rec.get("retries", 0)}


async def get_job(identifier: str) -> dict | None:
    """Look up an ingestion record by job_id or doc ID (never exposes raw bytes)."""
    row = await records().find_one({"$or": [{"job_id": identifier}, {"_id": identifier}]}, {"raw": 0})
    if not row:
        return None
    return {**row, "id": row["_id"]}


async def queue_counts() -> dict:
    """Return live queue counts by status for health monitoring."""
    col = records()
    counts = {"queued": 0, "processing": 0, "completed": 0, "failed": 0, "duplicate": 0, "deleting": 0}
    for status in counts:
        counts[status] = await col.count_documents({"status": status})
    return counts


async def listing() -> list[dict]:
    await recover_stale()
    await records().update_many(
        {"status": "processing", "lease_expires_at": None, "updated_at": {"$lt": now() - STALE}},
        {"$set": {"status": "failed", "stage": "failed", "error_category": "interrupted", "error_message": "Processing was interrupted"}},
    )
    res = await query_jobs(limit=1000, skip=0)
    return res["items"]


async def query_jobs(
    *,
    q: str = "",
    ingestion_status: str = "",
    review_status: str = "",
    sport: str = "",
    topic: str = "",
    source_type: str = "",
    author: str = "",
    limit: int = 50,
    skip: int = 0,
) -> dict:
    """Database-level filtered, searched, sorted, and paginated query over ingestion records."""
    import re as _re
    await recover_stale()
    flt: dict = {"meta.owner_id": None}  # personal documents are not part of the shared Knowledge Base
    if ingestion_status:
        flt["status"] = ingestion_status
    if review_status:
        flt["review_status"] = review_status
    if sport:
        flt["meta.sport"] = sport
    if topic:
        flt["meta.topic"] = topic
    if source_type:
        flt["meta.source_type"] = source_type
    if author:
        flt["meta.author"] = author
    if q.strip():
        rx = {"$regex": _re.escape(q.strip()), "$options": "i"}
        flt["$or"] = [
            {"meta.title": rx},
            {"meta.author": rx},
            {"meta.topic": rx},
            {"meta.doi": rx},
            {"filename": rx},
        ]
    col = records()
    total = await col.count_documents(flt)
    cursor = col.find(flt, {"raw": 0}).sort([("uploaded_at", -1), ("_id", -1)])
    if hasattr(cursor, "skip"):
        cursor = cursor.skip(skip)
    if hasattr(cursor, "limit"):
        cursor = cursor.limit(limit)
    rows = await cursor.to_list(limit)
    return {"items": [{**r, "id": r["_id"]} for r in rows], "total": total, "limit": limit, "skip": skip}


async def sync_review(doc: str, approve: bool, reviewer: str, reviewed_at: datetime | None = None) -> None:
    """Persist review state in MongoDB so listing/filtering stay authoritative without scanning ChromaDB."""
    ts = reviewed_at or now()
    await records().update_one(
        {"_id": doc},
        {
            "$set": {
                "verified": approve,
                "review_status": "approved" if approve else "rejected",
                "reviewer": reviewer,
                "reviewed_at": ts,
                "updated_at": ts,
            }
        },
    )


async def sync_metadata(doc: str, updates: dict) -> None:
    """Mirror validated metadata edits into MongoDB ingestion record."""
    if not updates:
        return
    await records().update_one(
        {"_id": doc},
        {"$set": {**{f"meta.{k}": v for k, v in updates.items()}, "updated_at": now()}},
    )


async def recover_deleting() -> int:
    """Recover partial deletions left in 'deleting' state after an application restart."""
    cutoff = now() - timedelta(minutes=5)
    col = records()
    cursor = col.find({"status": "deleting", "updated_at": {"$lt": cutoff}}, {"raw": 0})
    rows = await cursor.to_list(100)
    recovered = 0
    for r in rows:
        doc = r["_id"]
        token = r.get("delete_token")
        try:
            chroma_col = await asyncio.to_thread(kb.collection)
            await asyncio.to_thread(chroma_col.delete, where={"doc": doc})
        except Exception:
            log.warning("Deferred deletion recovery cleanup failed for %s", doc)
            continue
        if await finish_delete(doc, token):
            recovered += 1
    return recovered
