"""Scalable persistent export job lifecycle & incremental streaming export service."""
import asyncio, json, logging, os, socket, uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import AsyncIterator
from app.core.config import get_settings
from app.repositories import auth_repository as repo
from app.services import auth_service, profile_service

log = logging.getLogger(__name__)
EXPORT_LEASE_SECONDS = 120
_export_wakeup: asyncio.Event | None = None


def get_export_wakeup() -> asyncio.Event:
    global _export_wakeup
    if _export_wakeup is None:
        _export_wakeup = asyncio.Event()
    return _export_wakeup


def notify_new_export() -> None:
    if _export_wakeup is not None:
        _export_wakeup.set()
MAX_EXPORT_RETRIES = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _json_default(obj):
    if hasattr(obj, "isoformat"):
        return obj.isoformat()
    return str(obj)


def _storage_dir() -> Path:
    d = Path(get_settings().export_storage_dir)
    d.mkdir(parents=True, exist_ok=True)
    return d


def _clean_job(job: dict | None) -> dict | None:
    if not job:
        return None
    out = {k: v for k, v in job.items() if k not in ("_id", "artifact_path", "export_token")}
    for k in ("created_at", "updated_at", "completed_at", "expires_at", "lease_expires_at"):
        if k in out and hasattr(out[k], "isoformat"):
            out[k] = out[k].isoformat()
    return out


async def _iter_batched(col, query: dict, proj: dict | None = None, batch_size: int = 100) -> AsyncIterator[dict]:
    skip = 0
    while True:
        cur = col.find(query, proj)
        if hasattr(cur, "skip"):
            cur = cur.skip(skip)
        if hasattr(cur, "limit"):
            cur = cur.limit(batch_size)
        batch = await cur.to_list(batch_size)
        if not batch:
            break
        for doc in batch:
            yield profile_service._clean_doc(doc)
        if len(batch) < batch_size:
            break
        skip += batch_size


async def stream_account_export(user_id: str, batch_size: int = 100) -> AsyncIterator[str]:
    """Stream complete account export as valid JSON incrementally without buffering the whole account in RAM."""
    d = repo.db()
    user = await d.users.find_one({"_id": user_id}, {"password_hash": 0})
    profile = await profile_service.get_athlete_profile(user_id)
    coach_profile = await profile_service.get_coach_profile(user_id)

    header = {
        "export_format": "athletix.account.v3",
        "exported_at": _now().isoformat(),
        "user": auth_service.public_user(user) if user else None,
        "athlete_profile": profile,
        "coach_profile": coach_profile,
    }
    yield json.dumps(header, default=_json_default)[:-1]

    # Collect plan IDs belonging to or authored by this user so training_plan_versions export is complete
    owned_plan_ids: list[str] = []
    tp_col = getattr(d, "training_plans", None)
    if tp_col is not None:
        plan_docs = await tp_col.find(
            {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}, {"created_by": user_id}]},
            {"plan_id": 1, "_id": 0},
        ).to_list(1000)
        owned_plan_ids = sorted({pd["plan_id"] for pd in plan_docs if pd.get("plan_id")})

    version_query: dict = {"changed_by": user_id}
    if owned_plan_ids:
        version_query = {"$or": [{"changed_by": user_id}, {"plan_id": {"$in": owned_plan_ids}}]}

    sections = [
        ("measurements", getattr(d, "athlete_measurements", None), {"user_id": user_id}, None),
        ("privacy_consents", getattr(d, "privacy_consents", None), {"user_id": user_id}, None),
        ("relationships", getattr(d, "relationships", None), {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}]}, None),
        ("assessments", getattr(d, "assessments", None), {"athlete_id": user_id}, {"_id": 0}),
        ("conversations", getattr(d, "conversations", None), {"athlete_id": user_id}, {"_id": 0}),
        ("custom_exercises", getattr(d, "exercises", None), {"owner_id": user_id, "visibility": "coach_private"}, {"_id": 0}),
        ("workout_templates", getattr(d, "workout_templates", None), {"owner_id": user_id}, {"_id": 0}),
        ("training_plans", tp_col, {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}, {"created_by": user_id}]}, {"_id": 0}),
        ("training_plan_versions", getattr(d, "training_plan_versions", None), version_query, {"_id": 0}),
        ("training_sessions", getattr(d, "training_sessions", None), {"athlete_id": user_id}, {"_id": 0}),
        ("training_session_sets", getattr(d, "training_session_sets", None), {"athlete_id": user_id}, {"_id": 0}),
        ("training_feedback", getattr(d, "training_feedback", None), {"athlete_id": user_id}, {"_id": 0}),
        ("training_recommendations", getattr(d, "training_recommendations", None), {"$or": [{"athlete_id": user_id}, {"decided_by": user_id}]}, {"_id": 0}),
        ("personal_records", getattr(d, "personal_records", None), {"athlete_id": user_id}, {"_id": 0}),
        ("coach_training_notes", getattr(d, "coach_training_notes", None), {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}]}, {"_id": 0}),
        ("training_analytics", getattr(d, "training_analytics", None), {"athlete_id": user_id}, {"_id": 0}),
        ("digital_twins", getattr(d, "digital_twins", None), {"athlete_id": user_id}, {"_id": 0}),
        ("digital_twin_snapshots", getattr(d, "digital_twin_snapshots", None), {"athlete_id": user_id}, {"_id": 0}),
        ("digital_twin_events", getattr(d, "digital_twin_events", None), {"athlete_id": user_id}, {"_id": 0}),
        ("athlete_baselines", getattr(d, "athlete_baselines", None), {"athlete_id": user_id}, {"_id": 0}),
        ("performance_insights", getattr(d, "performance_insights", None), {"athlete_id": user_id}, {"_id": 0}),
        ("performance_forecasts", getattr(d, "performance_forecasts", None), {"athlete_id": user_id}, {"_id": 0}),
        ("athlete_goals", getattr(d, "athlete_goals", None), {"athlete_id": user_id}, {"_id": 0}),
        ("recovery_observations", getattr(d, "recovery_observations", None), {"athlete_id": user_id}, {"_id": 0}),
        ("athlete_milestones", getattr(d, "athlete_milestones", None), {"athlete_id": user_id}, {"_id": 0}),
        ("athlete_reports", getattr(d, "athlete_reports", None), {"athlete_id": user_id}, {"_id": 0}),
        ("athlete_notifications", getattr(d, "athlete_notifications", None), {"athlete_id": user_id}, {"_id": 0}),
        ("coach_development_notes", getattr(d, "coach_development_notes", None), {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}]}, {"_id": 0}),
        ("video_assets", getattr(d, "video_assets", None), {"athlete_id": user_id}, {"_id": 0, "storage_path": 0}),
        ("video_processing_jobs", getattr(d, "video_processing_jobs", None), {"athlete_id": user_id}, {"_id": 0}),
        ("video_assessments", getattr(d, "video_assessments", None), {"athlete_id": user_id}, {"_id": 0}),
        ("assessment_comparisons", getattr(d, "assessment_comparisons", None), {"athlete_id": user_id}, {"_id": 0}),
        ("coach_technique_notes", getattr(d, "coach_technique_notes", None), {"$or": [{"athlete_id": user_id}, {"coach_id": user_id}]}, {"_id": 0}),
        ("research_projects", getattr(d, "research_projects", None), {"owner_id": user_id}, {"_id": 0}),
        ("research_hypotheses", getattr(d, "research_hypotheses", None), {"owner_id": user_id}, {"_id": 0}),
        ("research_experiments", getattr(d, "research_experiments", None), {"owner_id": user_id}, {"_id": 0}),
        ("research_datasets", getattr(d, "research_datasets", None), {"owner_id": user_id}, {"_id": 0}),
        ("research_analyses", getattr(d, "research_analyses", None), {"owner_id": user_id}, {"_id": 0}),
        ("research_findings", getattr(d, "research_findings", None), {"owner_id": user_id}, {"_id": 0}),
        ("research_reports", getattr(d, "research_reports", None), {"owner_id": user_id}, {"_id": 0}),
    ]
    for name, col, query, proj in sections:
        yield f',"{name}":['
        if col is None:
            yield "]"
            continue
        first = True
        async for item in _iter_batched(col, query, proj, batch_size=batch_size):
            if not first:
                yield ","
            yield json.dumps(item, default=_json_default)
            first = False
        yield "]"
    yield "}"


# ---------- Persistent Async Export Job Lifecycle ----------

async def create_export_job(user_id: str) -> dict:
    """Create a persistent 'queued' export job and return its ID immediately."""
    export_id = str(uuid.uuid4())
    ts = _now()
    job = {
        "_id": export_id,
        "export_id": export_id,
        "user_id": user_id,
        "status": "queued",
        "progress": 0,
        "format": "application/json",
        "retries": 0,
        "max_retries": MAX_EXPORT_RETRIES,
        "export_token": None,
        "lease_expires_at": None,
        "artifact_path": None,
        "size_bytes": None,
        "error_message": None,
        "created_at": ts,
        "updated_at": ts,
        "completed_at": None,
        "expires_at": None,
    }
    await repo.db().export_jobs.insert_one(job)
    await auth_service.log_audit("account.export_requested", user_id=user_id, details={"export_id": export_id})
    notify_new_export()
    return _clean_job(job)


async def list_export_jobs(user_id: str, limit: int = 20) -> list[dict]:
    rows = await repo.db().export_jobs.find({"user_id": user_id}).sort("created_at", -1).limit(limit).to_list(limit)
    return [_clean_job(r) for r in rows]


async def get_export_job(export_id: str, user_id: str) -> dict | None:
    rec = await repo.db().export_jobs.find_one({"export_id": export_id})
    if not rec:
        return None
    if rec["user_id"] != user_id:
        raise auth_service.AuthError("Not authorized to access this export job", 403)
    return _clean_job(rec)


async def get_export_artifact_path(export_id: str, user_id: str) -> Path:
    rec = await repo.db().export_jobs.find_one({"export_id": export_id})
    if not rec:
        raise auth_service.AuthError("Export job not found", 404)
    if rec["user_id"] != user_id:
        raise auth_service.AuthError("Not authorized to download this export", 403)
    if rec.get("status") != "ready":
        raise auth_service.AuthError("Export is not ready for download", 409)
    exp = rec.get("expires_at")
    if exp and exp < _now():
        raise auth_service.AuthError("Export has expired", 410)
    path = Path(rec.get("artifact_path") or "")
    if not path.is_file():
        raise auth_service.AuthError("Export artifact is no longer available", 410)
    return path


async def renew_export_lease(export_id: str, worker_id: str, token: str, lease_seconds: int = EXPORT_LEASE_SECONDS) -> bool:
    ts = _now()
    res = await repo.db().export_jobs.update_one(
        {"_id": export_id, "status": "processing", "worker_id": worker_id, "export_token": token},
        {"$set": {"lease_expires_at": ts + timedelta(seconds=lease_seconds), "updated_at": ts}},
    )
    return bool(getattr(res, "matched_count", 0))


async def claim_next_export(worker_id: str) -> dict | None:
    ts = _now()
    token = str(uuid.uuid4())
    lease_until = ts + timedelta(seconds=EXPORT_LEASE_SECONDS)
    col = repo.db().export_jobs
    candidates = await col.find({
        "$or": [
            {"status": "queued"},
            {"status": "processing", "lease_expires_at": {"$lt": ts}},
        ]
    }).limit(10).to_list(10)
    for row in candidates:
        res = await col.update_one(
            {"_id": row["_id"], "status": row["status"]},
            {
                "$set": {
                    "status": "processing",
                    "progress": 10,
                    "worker_id": worker_id,
                    "export_token": token,
                    "lease_expires_at": lease_until,
                    "updated_at": ts,
                }
            },
        )
        if getattr(res, "matched_count", 0):
            return await col.find_one({"_id": row["_id"], "export_token": token})
    return None


async def process_export_job(
    job: dict,
    worker_id: str,
    token: str,
    batch_size: int = 100,
    *,
    lease_seconds: int = EXPORT_LEASE_SECONDS,
    heartbeat_interval: float | None = None,
) -> dict:
    """Incrementally write export JSON to private disk storage with active lease heartbeat and fencing."""
    export_id = job["export_id"]
    uid = job["user_id"]
    col = repo.db().export_jobs
    target = _storage_dir() / f"{export_id}.json"
    tmp_target = _storage_dir() / f"{export_id}.{token[:8]}.tmp"
    hb_every = heartbeat_interval if heartbeat_interval is not None else max(1.0, lease_seconds / 3.0)
    lost_lease = asyncio.Event()
    heartbeat_count = 0

    heartbeat_failures = 0

    async def _hb_loop():
        nonlocal heartbeat_count, heartbeat_failures
        try:
            while True:
                await asyncio.sleep(hb_every)
                try:
                    ok = await renew_export_lease(export_id, worker_id, token, lease_seconds=lease_seconds)
                except Exception as exc:
                    heartbeat_failures += 1
                    log.warning("Export heartbeat error for %s (%d): %s", export_id, heartbeat_failures, type(exc).__name__)
                    if heartbeat_failures >= 2:
                        lost_lease.set()
                        return
                    continue
                if not ok:
                    lost_lease.set()
                    return
                heartbeat_failures = 0
                heartbeat_count += 1
        except asyncio.CancelledError:
            return

    hb_task = asyncio.create_task(_hb_loop())
    try:
        total_bytes = 0
        with open(tmp_target, "w", encoding="utf-8") as fh:
            async for chunk in stream_account_export(uid, batch_size=batch_size):
                if lost_lease.is_set():
                    tmp_target.unlink(missing_ok=True)
                    return {"export_id": export_id, "status": "lease_lost", "heartbeat_count": heartbeat_count}
                fh.write(chunk)
                total_bytes += len(chunk.encode("utf-8"))
        if lost_lease.is_set():
            tmp_target.unlink(missing_ok=True)
            return {"export_id": export_id, "status": "lease_lost", "heartbeat_count": heartbeat_count}
        os.replace(tmp_target, target)
        expires_at = _now() + timedelta(hours=get_settings().export_ttl_hours)
        res = await col.update_one(
            {"_id": export_id, "status": "processing", "export_token": token},
            {
                "$set": {
                    "status": "ready",
                    "progress": 100,
                    "artifact_path": str(target),
                    "size_bytes": total_bytes,
                    "worker_id": None,
                    "export_token": None,
                    "lease_expires_at": None,
                    "error_message": None,
                    "completed_at": _now(),
                    "expires_at": expires_at,
                    "updated_at": _now(),
                }
            },
        )
        if not getattr(res, "matched_count", 0):
            target.unlink(missing_ok=True)
            return {"export_id": export_id, "status": "lease_lost"}
        out = _clean_job(await col.find_one({"_id": export_id}))
        if out is not None:
            out["heartbeat_count"] = heartbeat_count
        return out
    except Exception as exc:
        tmp_target.unlink(missing_ok=True)
        await col.update_one(
            {"_id": export_id, "export_token": token},
            {
                "$set": {
                    "status": "failed",
                    "worker_id": None,
                    "export_token": None,
                    "lease_expires_at": None,
                    "error_message": f"Export generation failed ({type(exc).__name__})",
                    "updated_at": _now(),
                }
            },
        )
        return {"export_id": export_id, "status": "failed", "heartbeat_count": heartbeat_count}
    finally:
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass


async def retry_export_job(export_id: str, user_id: str) -> dict:
    col = repo.db().export_jobs
    rec = await col.find_one({"export_id": export_id})
    if not rec:
        raise auth_service.AuthError("Export job not found", 404)
    if rec["user_id"] != user_id:
        raise auth_service.AuthError("Not authorized to retry this export", 403)
    if rec.get("status") != "failed" or int(rec.get("retries", 0)) >= int(rec.get("max_retries", MAX_EXPORT_RETRIES)):
        raise auth_service.AuthError("Export job is not eligible for retry", 409)
    await col.update_one(
        {"_id": export_id, "status": "failed"},
        {
            "$set": {
                "status": "queued",
                "progress": 0,
                "retries": int(rec.get("retries", 0)) + 1,
                "error_message": None,
                "updated_at": _now(),
            }
        },
    )
    return _clean_job(await col.find_one({"_id": export_id}))


async def cleanup_expired_exports() -> int:
    """Expire ready exports past TTL and delete their private disk artifacts."""
    ts = _now()
    col = repo.db().export_jobs
    rows = await col.find({"status": "ready", "expires_at": {"$lt": ts}}).limit(100).to_list(100)
    cleaned = 0
    for r in rows:
        ap = r.get("artifact_path")
        if ap:
            Path(ap).unlink(missing_ok=True)
        await col.update_one(
            {"_id": r["_id"]},
            {"$set": {"status": "expired", "artifact_path": None, "updated_at": ts}},
        )
        cleaned += 1
    return cleaned


class ExportWorker:
    """Continuously running async worker that generates account exports and cleans up expired artifacts."""
    def __init__(self, worker_id: str | None = None, poll_interval: float | None = None):
        self.worker_id = worker_id or f"{socket.gethostname()[:16]}-exp-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._poll_override = poll_interval
        self._stop = asyncio.Event()
        self._task: asyncio.Task | None = None
        self.running = False
        self.processed_count = 0

    def status(self) -> dict:
        return {"worker_id": self.worker_id, "running": self.running, "processed_count": self.processed_count}

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self.running = True
        self._task = asyncio.create_task(self._loop(), name=f"export-worker-{self.worker_id}")

    async def stop(self, grace_seconds: float = 5.0) -> None:
        self._stop.set()
        notify_new_export()
        if self._task:
            try:
                await asyncio.wait_for(asyncio.shield(self._task), timeout=grace_seconds)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                self._task.cancel()
                try:
                    await self._task
                except asyncio.CancelledError:
                    pass
            self._task = None
        self.running = False

    async def run_once(self) -> bool:
        job = await claim_next_export(self.worker_id)
        if not job:
            return False
        res = await process_export_job(job, self.worker_id, job["export_token"])
        if res.get("status") == "ready":
            self.processed_count += 1
        return True

    async def _loop(self) -> None:
        wakeup = get_export_wakeup()
        while not self._stop.is_set():
            poll = self._poll_override if self._poll_override is not None else max(0.2, get_settings().export_poll_interval_seconds)
            try:
                handled = await self.run_once()
                if handled:
                    continue
                await cleanup_expired_exports()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                log.warning("Export worker error: %s", type(exc).__name__)
            if self._stop.is_set():
                break
            wakeup.clear()
            try:
                await asyncio.wait_for(wakeup.wait(), timeout=poll)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                if self._stop.is_set():
                    break


_export_worker: ExportWorker | None = None


def get_export_worker() -> ExportWorker:
    global _export_worker
    if _export_worker is None:
        _export_worker = ExportWorker()
    return _export_worker
