"""Persistent, recoverable background worker for automatic account deletion after grace period."""
import asyncio, logging, os, socket, uuid
from datetime import datetime, timedelta, timezone
import httpx
from pymongo.asynchronous.database import AsyncDatabase
from pymongo.errors import ConnectionFailure, PyMongoError
from app.repositories import auth_repository as repo
from app.services import auth_service

log = logging.getLogger(__name__)
DELETION_LEASE_SECONDS = 120
MAX_DELETION_RETRIES = 3

# Complete inventory of user-owned collections to delete during permanent account deletion.
# Shared platform resources (shared ingestions and Knowledge Base vectors) are intentionally EXCLUDED.
# assessment_images, personal vectors and personal ingestion records have dedicated handlers below.
USER_OWNED_COLLECTIONS: list[tuple[str, str]] = [
    ("athlete_profiles", "user_id"),
    ("coach_profiles", "user_id"),
    ("athlete_measurements", "user_id"),
    ("assessments", "athlete_id"),
    ("conversations", "athlete_id"),
    ("model_usage", "athlete_id"),
    ("sessions", "user_id"),
    ("refresh_tokens", "user_id"),
    ("email_verification_tokens", "user_id"),
    ("password_reset_tokens", "user_id"),
    ("privacy_consents", "user_id"),
    ("export_jobs", "user_id"),
    ("workout_templates", "owner_id"),
    ("training_plans", "athlete_id"),
    ("training_sessions", "athlete_id"),
    ("training_session_sets", "athlete_id"),
    ("training_feedback", "athlete_id"),
    ("training_recommendations", "athlete_id"),
    ("personal_records", "athlete_id"),
    ("coach_training_notes", "athlete_id"),
    ("training_analytics", "athlete_id"),
    ("digital_twins", "athlete_id"),
    ("digital_twin_snapshots", "athlete_id"),
    ("digital_twin_events", "athlete_id"),
    ("athlete_baselines", "athlete_id"),
    ("performance_insights", "athlete_id"),
    ("performance_forecasts", "athlete_id"),
    ("athlete_goals", "athlete_id"),
    ("recovery_observations", "athlete_id"),
    ("athlete_milestones", "athlete_id"),
    ("athlete_reports", "athlete_id"),
    ("athlete_notifications", "athlete_id"),
    ("coach_development_notes", "athlete_id"),
    ("video_assets", "athlete_id"),
    ("video_processing_jobs", "athlete_id"),
    ("video_assessments", "athlete_id"),
    ("pose_landmark_sequences", "athlete_id"),
    ("biomechanics_observations", "athlete_id"),
    ("assessment_comparisons", "athlete_id"),
    ("coach_technique_notes", "athlete_id"),
    ("research_projects", "owner_id"),
    ("research_hypotheses", "owner_id"),
    ("research_experiments", "owner_id"),
    ("research_cohorts", "owner_id"),
    ("research_participants", "owner_id"),
    ("research_datasets", "owner_id"),
    ("research_analyses", "owner_id"),
    ("research_findings", "owner_id"),
    ("research_reports", "owner_id"),
    ("research_assistant_conversations", "user_id"),
]




def _safe_unlink_within_root(file_path: str, allowed_root) -> bool:
    """Delete file_path ONLY if its resolved absolute path is strictly inside allowed_root."""
    from pathlib import Path
    if not file_path:
        return False
    root = Path(allowed_root).resolve()
    target = Path(file_path).resolve()
    try:
        target.relative_to(root)
    except ValueError:
        log.warning("Blocked path-traversal deletion attempt outside storage root")
        return False
    if target.is_file():
        target.unlink(missing_ok=True)
        return True
    return False


def now() -> datetime:
    return datetime.now(timezone.utc)


class OwnershipConflict(RuntimeError):
    """Records disagree about who owns a resource. Needs an operator; never guessed."""


class ResourceBusy(RuntimeError):
    """A worker is still writing this user's data; try again later."""


TRANSIENT_ERRORS = (ConnectionError, TimeoutError, ConnectionFailure, httpx.TransportError, ResourceBusy)


def _is_transient(exc: Exception) -> bool:
    from app.rag import kb
    return isinstance(exc, (*TRANSIENT_ERRORS, kb.VectorStoreUnavailable))


async def _delete_assessment_images(d, uid: str, known_ids: list, remember, batch: int = 500) -> int:
    """Images are linked by assessment_id; newer ones also carry athlete_id. Image bytes live in the document."""
    rows = await d.assessments.find({"athlete_id": uid}, {"_id": 0}).to_list(None)
    ids = sorted(set(known_ids) | {r["assessment_id"] for r in rows if r.get("assessment_id")})
    await remember(ids)  # survives retries even if the assessment records disappear (e.g. TTL expiry)
    foreign: set = set()
    for i in range(0, len(ids), batch):
        found = await d.assessments.find({"assessment_id": {"$in": ids[i:i + batch]}}).to_list(None)
        foreign |= {r["assessment_id"] for r in found if r.get("athlete_id") != uid}
    queries = [{"assessment_id": {"$in": ids[i:i + batch]}} for i in range(0, len(ids), batch)]
    doomed, conflicts = {}, set()
    for query in [*queries, {"athlete_id": uid}]:
        for img in await d.assessment_images.find(query, {"data": 0}).to_list(None):
            key = img.get("assessment_id")
            if img.get("athlete_id") not in (None, uid) or key in foreign:
                conflicts.add(img["_id"])
            else:
                doomed[img["_id"]] = True
    keys = list(doomed)
    for i in range(0, len(keys), batch):
        await d.assessment_images.delete_many({"_id": {"$in": keys[i:i + batch]}})
        if await d.assessment_images.find({"_id": {"$in": keys[i:i + batch]}}, {"data": 0}).to_list(1):
            raise RuntimeError("Assessment images remained after deletion")
    if conflicts:
        raise OwnershipConflict(f"{len(conflicts)} assessment image(s) have contradictory ownership")
    return len(keys)


def _ingestion_records(d):
    if isinstance(d, AsyncDatabase):
        from app.rag import ingestion
        return ingestion.records()
    return getattr(d, "ingestions", None)  # test doubles


async def _delete_personal_knowledge(d, uid: str) -> None:
    """Queued/stored personal files (raw bytes live in ingestion records) and their vectors."""
    from app.rag import kb, ownership
    records = _ingestion_records(d)
    if records is not None:
        mine = {"meta.owner_id": uid}
        # stop workers from claiming this user's jobs before touching vectors
        for status in ("queued", "completed", "failed", "duplicate", "deleting"):
            await records.update_many({**mine, "status": status}, {"$set": {"status": "owner_deleting"}})
        await records.update_many({**mine, "status": "processing", "lease_expires_at": {"$lt": now()}},
                                  {"$set": {"status": "owner_deleting"}})
        if await records.count_documents({**mine, "status": "processing"}):
            raise ResourceBusy("A personal document is still being indexed")
    if isinstance(d, AsyncDatabase):
        await ownership.reconcile()  # adopt historical chunks whose owner is recoverable from the records
    await asyncio.to_thread(kb.delete_user_vectors, uid)
    if records is not None:
        await records.delete_many({"meta.owner_id": uid})


async def requeue_failed_deletion(uid: str) -> bool:
    res = await repo.db().users.update_one(
        {"_id": uid, "status": "deletion_failed"},
        {"$set": {"status": "pending_deletion", "delete_after": now(), "deletion_retries": 0, "updated_at": now()}},
    )
    return bool(getattr(res, "matched_count", 0))


async def renew_deletion_lease(uid: str, worker_id: str, token: str, lease_seconds: int = DELETION_LEASE_SECONDS) -> bool:
    ts = now()
    res = await repo.db().users.update_one(
        {"_id": uid, "status": "deletion_processing", "deletion_worker_id": worker_id, "deletion_token": token},
        {"$set": {"deletion_lease_expires_at": ts + timedelta(seconds=lease_seconds), "updated_at": ts}},
    )
    return bool(getattr(res, "matched_count", 0))


async def claim_due_deletion(worker_id: str, lease_seconds: int = DELETION_LEASE_SECONDS) -> dict | None:
    """Atomically claim one eligible account whose grace period has passed (or whose deletion lease expired)."""
    ts = now()
    lease_until = ts + timedelta(seconds=lease_seconds)
    token = str(uuid.uuid4())
    d = repo.db()
    rows = await d.users.find({
        "$or": [
            {"status": "pending_deletion", "delete_after": {"$lte": ts}},
            {"status": "deletion_processing", "deletion_lease_expires_at": {"$lt": ts}},
        ]
    }).limit(10).to_list(10)
    for row in rows:
        uid = row["_id"]
        res = await d.users.update_one(
            {
                "_id": uid,
                "status": row["status"],
            },
            {
                "$set": {
                    "status": "deletion_processing",
                    "deletion_worker_id": worker_id,
                    "deletion_token": token,
                    "deletion_lease_expires_at": lease_until,
                    "updated_at": ts,
                }
            },
        )
        if getattr(res, "matched_count", 0):
            return await d.users.find_one({"_id": uid, "deletion_token": token})
    return None


async def process_deletion_job(
    user_doc: dict,
    worker_id: str,
    token: str,
    *,
    lease_seconds: int = DELETION_LEASE_SECONDS,
    heartbeat_interval: float | None = None,
) -> dict:
    """Idempotently delete/anonymize every user-owned resource with active lease heartbeat and fencing."""
    from pathlib import Path
    uid = user_doc["_id"]
    d = repo.db()
    ts = now()
    progress: dict[str, str] = dict(user_doc.get("deletion_progress") or {})
    hb_every = heartbeat_interval if heartbeat_interval is not None else max(1.0, lease_seconds / 3.0)
    lost_lease = asyncio.Event()
    heartbeat_count = 0

    owner = await d.users.find_one({
        "_id": uid,
        "status": "deletion_processing",
        "deletion_worker_id": worker_id,
        "deletion_token": token,
    })
    if not owner or (owner.get("deletion_lease_expires_at") and owner["deletion_lease_expires_at"] < ts):
        return {"user_id": uid, "status": "lease_lost", "heartbeat_count": 0}

    heartbeat_failures = 0

    async def _hb_loop():
        nonlocal heartbeat_count, heartbeat_failures
        try:
            while True:
                await asyncio.sleep(hb_every)
                try:
                    ok = await renew_deletion_lease(uid, worker_id, token, lease_seconds=lease_seconds)
                except Exception as exc:
                    heartbeat_failures += 1
                    log.warning("Deletion heartbeat error for %s (%d): %s", uid, heartbeat_failures, type(exc).__name__)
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
        # Delete any private export artifact files on disk BEFORE dropping export_jobs docs
        if progress.get("export_artifacts") != "done":
            exp_col = getattr(d, "export_jobs", None)
            if exp_col is not None:
                exp_rows = await exp_col.find({"user_id": uid}).to_list(200)
                for er in exp_rows:
                    ap = er.get("artifact_path")
                    if ap:
                        from app.core.config import get_settings
                        _safe_unlink_within_root(ap, get_settings().export_storage_dir)
            progress["export_artifacts"] = "done"

        fence = {"_id": uid, "status": "deletion_processing", "deletion_token": token}

        async def save(**extra) -> None:
            res = await d.users.update_one(fence, {"$set": {"deletion_progress": dict(progress), **extra}})
            if not getattr(res, "matched_count", 0):
                lost_lease.set()

        async def remember(ids: list) -> None:
            await save(deletion_assessment_ids=ids)

        await save()
        # Mandatory resources: any failure raises, so the job stays incomplete and resumes here.
        # Images go first, while the assessments that prove their ownership still exist.
        if progress.get("assessment_images") != "done" and not lost_lease.is_set():
            await _delete_assessment_images(d, uid, owner.get("deletion_assessment_ids") or [], remember)
            progress["assessment_images"] = "done"
            await save()

        if progress.get("user_vectors") != "done" and not lost_lease.is_set():
            await _delete_personal_knowledge(d, uid)
            progress["user_vectors"] = "done"
            await save()

        # Stage 3: clean up athlete plan versions & coach private exercises BEFORE dropping training_plans
        if progress.get("stage3_training_cleanup") != "done" and not lost_lease.is_set():
            tp_col = getattr(d, "training_plans", None)
            tpv_col = getattr(d, "training_plan_versions", None)
            ex_col = getattr(d, "exercises", None)
            notes_col = getattr(d, "coach_training_notes", None)
            rec_col = getattr(d, "training_recommendations", None)

            # 1. Delete plan versions for plans owned by this athlete
            if tp_col is not None and tpv_col is not None:
                athlete_plans = await tp_col.find({"athlete_id": uid}).to_list(1000)
                athlete_plan_ids = [pl["plan_id"] for pl in athlete_plans if pl.get("plan_id")]
                if athlete_plan_ids:
                    await tpv_col.delete_many({"plan_id": {"$in": athlete_plan_ids}})
                # Anonymize surviving plan versions edited by this user (e.g., deleted coach)
                await tpv_col.update_many({"changed_by": uid}, {"$set": {"changed_by": "deleted-user"}})

            # 2. Preserve other athletes' training plans authored by a deleted coach; strip coach reference
            if tp_col is not None:
                await tp_col.update_many(
                    {"athlete_id": {"$ne": uid}, "coach_id": uid},
                    {"$set": {"coach_id": None, "updated_at": ts}},
                )
                await tp_col.update_many(
                    {"athlete_id": {"$ne": uid}, "created_by": uid},
                    {"$set": {"created_by": "deleted-user", "updated_at": ts}},
                )

            # 3. Delete coach-private custom exercises (never touch global catalog exercises)
            if ex_col is not None:
                await ex_col.delete_many({"owner_id": uid, "visibility": "coach_private"})

            # 4. Preserve other athletes' coach notes text, stripping deleted coach PII (coach_id & coach_name)
            if notes_col is not None:
                await notes_col.update_many(
                    {"athlete_id": {"$ne": uid}, "coach_id": uid},
                    {"$set": {"coach_id": None, "coach_name": "Deleted Coach"}},
                )

            # 4a. Delete athlete-owned video files on disk inside private_videos root
            va_assets = getattr(d, "video_assets", None)
            if va_assets is not None and hasattr(va_assets, "find"):
                from pathlib import Path as _P
                vroot = _P("private_videos").resolve()
                for vr in await va_assets.find({"athlete_id": uid}).to_list(200):
                    sp = vr.get("storage_path")
                    if sp and vroot.exists():
                        _safe_unlink_within_root(sp, vroot)

            # 4a2. Anonymize deleted coach PII in surviving coach_technique_notes
            tn_col = getattr(d, "coach_technique_notes", None)
            if tn_col is not None:
                await tn_col.update_many(
                    {"athlete_id": {"$ne": uid}, "coach_id": uid},
                    {"$set": {"coach_id": None, "coach_name": "Deleted Coach"}},
                )

                        # 4b. Anonymize deleted coach PII in surviving coach_development_notes
            dnotes_col = getattr(d, "coach_development_notes", None)
            if dnotes_col is not None:
                await dnotes_col.update_many(
                    {"athlete_id": {"$ne": uid}, "coach_id": uid},
                    {"$set": {"coach_id": None, "coach_name": "Deleted Coach"}},
                )

                        # 5. Anonymize recommendation decisions made by this user on surviving athlete records
            if rec_col is not None:
                await rec_col.update_many(
                    {"athlete_id": {"$ne": uid}, "decided_by": uid},
                    {"$set": {"decided_by": "deleted-user"}},
                )

            progress["stage3_training_cleanup"] = "done"
            await save()

        # Delete all user-owned collections safely and track progress per collection
        for col_name, id_field in USER_OWNED_COLLECTIONS:
            if lost_lease.is_set():
                return {"user_id": uid, "status": "lease_lost", "heartbeat_count": heartbeat_count}
            if progress.get(col_name) == "done":
                continue
            col = getattr(d, col_name, None)
            if col is None:
                try:
                    col = d[col_name]
                except Exception:
                    progress[col_name] = "done"
                    continue
            if hasattr(col, "delete_many"):
                await col.delete_many({id_field: uid})
            else:
                await col.delete_one({id_field: uid})
            progress[col_name] = "done"
            await save()

        # Revoke any lingering relationships without deleting the other user's records
        if progress.get("relationships") != "done":
            rel_col = getattr(d, "relationships", None)
            if rel_col is not None:
                await rel_col.update_many(
                    {"$or": [{"athlete_id": uid}, {"coach_id": uid}]},
                    {"$set": {"status": "revoked", "revoked_by": uid, "revoked_at": ts, "updated_at": ts}},
                )
            progress["relationships"] = "done"

        if lost_lease.is_set():
            return {"user_id": uid, "status": "lease_lost", "heartbeat_count": heartbeat_count}
        # Anonymize the user record while retaining anonymized audit trail
        res = await d.users.update_one(
            {"_id": uid, "status": "deletion_processing", "deletion_token": token},
            {
                "$set": {
                    "email": f"deleted-{uid}@anonymized.local",
                    "full_name": "Deleted User",
                    "username": None,
                    "password_hash": "",
                    "status": "deleted",
                    "deletion_progress": progress,
                    "deletion_assessment_ids": [],
                    "deletion_last_error": None,
                    "deletion_worker_id": None,
                    "deletion_token": None,
                    "deletion_lease_expires_at": None,
                    "deleted_at": ts,
                    "updated_at": ts,
                }
            },
        )
        if not getattr(res, "matched_count", 0):
            return {"user_id": uid, "status": "lease_lost"}
        details = {"collections": len(USER_OWNED_COLLECTIONS)}
        if isinstance(d, AsyncDatabase):
            # documents whose owner could not be established are reported, never claimed as cleaned
            details["unresolved_vector_documents"] = await d.vector_ownership_unresolved.count_documents({})
        await auth_service.log_audit("account.deleted_permanently", user_id=uid, details=details)
        return {"user_id": uid, "status": "deleted", "deletion_progress": progress, "heartbeat_count": heartbeat_count}
    except Exception as exc:
        retries = int(user_doc.get("deletion_retries", 0)) + 1
        retry_at = ts + timedelta(seconds=min(60 * (2 ** (retries - 1)), 3600))
        # outages are retried indefinitely (capped backoff); anything else needs an operator after a few tries
        next_status = "pending_deletion" if _is_transient(exc) or retries < MAX_DELETION_RETRIES else "deletion_failed"
        log.warning("Deletion incomplete for %s: %s (%s)", uid, type(exc).__name__, next_status)
        await d.users.update_one(
            {"_id": uid, "deletion_token": token},
            {
                "$set": {
                    "status": next_status,
                    "delete_after": retry_at if next_status == "pending_deletion" else None,
                    "deletion_retries": retries,
                    "deletion_progress": progress,
                    "deletion_last_error": type(exc).__name__,
                    "deletion_worker_id": None,
                    "deletion_token": None,
                    "deletion_lease_expires_at": None,
                    "updated_at": ts,
                }
            },
        )
        return {"user_id": uid, "status": next_status, "error": type(exc).__name__, "heartbeat_count": heartbeat_count}
    finally:
        hb_task.cancel()
        try:
            await hb_task
        except asyncio.CancelledError:
            pass


class AccountDeletionWorker:
    def __init__(self, worker_id: str | None = None, poll_interval: float = 30.0):
        self.worker_id = worker_id or f"{socket.gethostname()[:16]}-del-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self.poll_interval = poll_interval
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
        self._task = asyncio.create_task(self._loop(), name=f"deletion-worker-{self.worker_id}")

    async def stop(self, grace_seconds: float = 5.0) -> None:
        self._stop.set()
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
        job = await claim_due_deletion(self.worker_id)
        if not job:
            return False
        res = await process_deletion_job(job, self.worker_id, job["deletion_token"])
        if res.get("status") == "deleted":
            self.processed_count += 1
        return True

    async def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                handled = await self.run_once()
                if handled:
                    continue
            except asyncio.CancelledError:
                break
            except PyMongoError as exc:
                log.warning("Deletion worker DB error: %s", type(exc).__name__)
            except Exception as exc:
                log.warning("Deletion worker error: %s", type(exc).__name__)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=self.poll_interval)
            except (asyncio.TimeoutError, asyncio.CancelledError):
                if self._stop.is_set():
                    break


_deletion_worker: AccountDeletionWorker | None = None


def get_deletion_worker() -> AccountDeletionWorker:
    global _deletion_worker
    if _deletion_worker is None:
        _deletion_worker = AccountDeletionWorker()
    return _deletion_worker
