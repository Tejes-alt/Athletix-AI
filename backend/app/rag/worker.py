"""Async background worker that processes durable MongoDB ingestion jobs with graceful shutdown and readiness tracking."""
import asyncio, logging, os, socket, uuid
from datetime import datetime, timezone
from pymongo.errors import PyMongoError
from app.core.config import get_settings
from app.rag import ingestion, ownership

log = logging.getLogger(__name__)


class IngestionWorker:
    def __init__(self, worker_id: str | None = None):
        host = socket.gethostname()[:24]
        self.worker_id = worker_id or f"{host}-{os.getpid()}-{uuid.uuid4().hex[:6]}"
        self._task: asyncio.Task | None = None
        self._stop = asyncio.Event()
        self.running = False
        self.initialized = False
        self.ready = False
        self.current_job: str | None = None
        self.last_poll_at: datetime | None = None
        self.last_error: str | None = None
        self.processed_count = 0
        self.ownership_reconciled = False

    def status(self) -> dict:
        if not self.running:
            health = "unavailable"
        elif self.initialized and self.ready and not self.last_error:
            health = "healthy"
        else:
            health = "degraded"
        return {
            "worker_id": self.worker_id,
            "status": health,
            "running": self.running,
            "initialized": self.initialized,
            "ready": self.ready,
            "current_job": self.current_job,
            "last_poll_at": self.last_poll_at.isoformat() if self.last_poll_at else None,
            "processed_count": self.processed_count,
            "last_error": self.last_error,
        }

    async def start(self) -> None:
        if self._task and not self._task.done():
            return
        self._stop.clear()
        self.running = True
        self.initialized = False
        self.ready = False
        self.last_error = None
        self._task = asyncio.create_task(self._loop(), name=f"ingestion-worker-{self.worker_id}")
        log.info("Ingestion worker %s started", self.worker_id)

    async def stop(self, grace_seconds: float | None = None) -> None:
        """Stop claiming new jobs, allow active job to finish within grace period, then cancel safely."""
        grace = (
            grace_seconds
            if grace_seconds is not None
            else get_settings().ingestion_shutdown_grace_seconds
        )
        self._stop.set()
        ingestion.notify_new_job()
        task = self._task
        if task:
            try:
                await asyncio.wait_for(asyncio.shield(task), timeout=max(0.0, grace))
            except asyncio.TimeoutError:
                log.warning(
                    "Worker %s exceeded %.1fs shutdown grace period; cancelling active task",
                    self.worker_id,
                    grace,
                )
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
            except asyncio.CancelledError:
                pass
            self._task = None
        self.running = False
        self.ready = False
        self.current_job = None
        log.info("Ingestion worker %s stopped", self.worker_id)

    async def _try_initialize(self) -> bool:
        try:
            await ingestion.ensure_indexes()
            recovered = await ingestion.recover_stale()
            if recovered:
                log.info("Recovered %d interrupted ingestion job(s) on startup", recovered)
            cleaned = await ingestion.recover_deleting()
            if cleaned:
                log.info("Completed %d interrupted deletion(s) on startup", cleaned)
            self.initialized = True
            self.ready = True
            self.last_error = None
            return True
        except Exception as exc:
            self.initialized = False
            self.ready = False
            self.last_error = "database_unavailable" if isinstance(exc, PyMongoError) else type(exc).__name__
            log.warning("Worker %s initialization/recovery failed: %s", self.worker_id, type(exc).__name__)
            return False

    async def run_once(self) -> bool:
        """Attempt to claim and process a single job. Returns True if a job was handled."""
        if self._stop.is_set():
            return False
        self.last_poll_at = datetime.now(timezone.utc)
        rec = await ingestion.claim_next(self.worker_id)
        if not rec:
            return False
        doc = rec["_id"]
        token = rec["lease_token"]
        self.current_job = doc
        try:
            await ingestion.process_job(rec, self.worker_id, token)
            self.processed_count += 1
            self.last_error = None
            self.ready = True
        finally:
            self.current_job = None
        return True

    async def _loop(self) -> None:
        poll_interval = max(0.2, get_settings().ingestion_poll_interval_seconds)
        wakeup = ingestion.get_wakeup()

        while not self._stop.is_set():
            if not self.initialized:
                ok = await self._try_initialize()
                if not ok:
                    wakeup.clear()
                    try:
                        await asyncio.wait_for(wakeup.wait(), timeout=poll_interval)
                    except (asyncio.TimeoutError, asyncio.CancelledError):
                        if self._stop.is_set():
                            break
                    continue

            if not self.ownership_reconciled:
                try:  # until this succeeds, pre-upgrade shared documents stay hidden from retrieval
                    log.info("Vector ownership reconciliation: %s", await ownership.reconcile())
                    self.ownership_reconciled = True
                except Exception as exc:
                    log.warning("Vector ownership reconciliation deferred: %s", type(exc).__name__)

            try:
                handled = await self.run_once()
                if handled:
                    continue
                await ingestion.recover_stale()
                self.ready = True
                self.last_error = None
            except asyncio.CancelledError:
                break
            except PyMongoError as exc:
                self.ready = False
                self.last_error = "database_unavailable"
                log.warning("Worker %s database error: %s", self.worker_id, type(exc).__name__)
            except Exception as exc:
                self.ready = False
                self.last_error = type(exc).__name__
                log.warning("Worker %s unexpected error: %s", self.worker_id, type(exc).__name__)

            if self._stop.is_set():
                break
            wakeup.clear()
            try:
                await asyncio.wait_for(wakeup.wait(), timeout=poll_interval)
            except asyncio.TimeoutError:
                pass
            except asyncio.CancelledError:
                break


_worker: IngestionWorker | None = None


def get_worker() -> IngestionWorker:
    global _worker
    if _worker is None:
        _worker = IngestionWorker()
    return _worker
