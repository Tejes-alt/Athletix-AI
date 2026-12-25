import asyncio
import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.routes import router
from app.api.analysis import router as analysis_router
from app.api.coach import router as coach_router, usage as usage_router
from app.api.knowledge import router as knowledge_router
from app.api.auth import router as auth_router
from app.api.athletes import router as athletes_router, account_router
from app.api.coaches import router as coaches_router, rel_router as relationships_router
from app.api.admin import router as admin_router
from app.api.training import router as training_router
from app.api.evolution import router as evolution_router
from app.api.biomechanics import router as biomechanics_router
from app.api.research import router as research_router
from app.repositories import training_repository, evolution_repository, biomechanics_repository, research_repository
from app.repositories import auth_repository
from app.core.config import get_settings
from app.database.connections import chroma_ok, mongo_ok, ollama_embedding_status
from app.genai.providers import configured_providers
from app.rag import ingestion
from app.rag.worker import get_worker
from app.services.deletion_worker import get_deletion_worker
from app.services.export_service import get_export_worker
from app.schemas.models import Health

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("athletix")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        await auth_repository.ensure_auth_indexes()
        await training_repository.ensure_training_indexes()
        await training_repository.seed_exercises()
        await evolution_repository.ensure_evolution_indexes()
        await biomechanics_repository.ensure_biomechanics_indexes()
        await research_repository.ensure_research_indexes()
    except Exception as exc:
        log.warning("Auth index initialization skipped: %s", type(exc).__name__)
    worker = get_worker()
    deletion_worker = get_deletion_worker()
    export_worker = get_export_worker()
    if get_settings().enable_ingestion_worker:
        await worker.start()
    if get_settings().enable_account_deletion_worker:
        await deletion_worker.start()
    if get_settings().enable_export_worker:
        await export_worker.start()
    try:
        yield
    finally:
        if export_worker.running:
            await export_worker.stop()
        if deletion_worker.running:
            await deletion_worker.stop()
        if worker.running:
            await worker.stop()


app = FastAPI(title="ATHLETIX AI", version=get_settings().app_version, lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
    allow_credentials=True,
    allow_headers=["Authorization", "Content-Type", "X-Admin-Token", "X-CSRF-Token"],
)


import uuid as _uuid

@app.middleware("http")
async def security_headers(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or _uuid.uuid4().hex
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "DENY")
    response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
    if get_settings().app_env == "production":
        response.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    return response


app.include_router(router)
app.include_router(analysis_router)
app.include_router(coach_router)
app.include_router(usage_router)
app.include_router(knowledge_router)
app.include_router(auth_router)
app.include_router(athletes_router)
app.include_router(account_router)
app.include_router(coaches_router)
app.include_router(relationships_router)
app.include_router(admin_router)
app.include_router(training_router)
app.include_router(evolution_router)
app.include_router(biomechanics_router)
app.include_router(research_router)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.error("Unhandled error on %s", request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.get("/health/live")
async def health_live():
    return {"status": "healthy", "version": get_settings().app_version}


@app.get("/health/ready")
async def health_ready():
    s = get_settings()
    mongo, chroma, ollama = await asyncio.gather(mongo_ok(), chroma_ok(), ollama_embedding_status())
    worker_info = get_worker().status()
    worker_status = worker_info["status"] if s.enable_ingestion_worker else "disabled"
    worker_ok = (worker_status == "healthy") or (not s.enable_ingestion_worker)
    embedding_ok = bool(ollama["embedding_model_ready"])
    ready = bool(mongo and chroma and embedding_ok and worker_ok)
    return JSONResponse(
        {
            "status": "healthy" if ready else "unavailable",
            "version": s.app_version,
            "services": {"mongodb": mongo, "chromadb": chroma},
            "dependencies": {
                "mongodb": {"status": "healthy" if mongo else "unavailable"},
                "chromadb": {"status": "healthy" if chroma else "unavailable"},
                "ollama": ollama,
                "ingestion_worker": {
                    "status": worker_status,
                    "initialized": worker_info["initialized"],
                    "ready": worker_info["ready"],
                },
            },
        },
        status_code=200 if ready else 503,
    )


@app.get("/health", response_model=Health)
async def health():
    s = get_settings()
    mongo, chroma, ollama = await asyncio.gather(mongo_ok(), chroma_ok(), ollama_embedding_status())
    worker_info = get_worker().status()
    queue: dict = {"queued": None, "processing": None, "completed": None, "failed": None}
    if mongo:
        try:
            queue = await ingestion.queue_counts()
        except Exception as exc:
            log.warning("Queue count check failed: %s", type(exc).__name__)
    providers = configured_providers(s)
    both_db = bool(mongo and chroma)
    worker_status = worker_info["status"] if s.enable_ingestion_worker else "disabled"
    worker_ok = (worker_status == "healthy") or (not s.enable_ingestion_worker)
    if both_db and ollama["embedding_model_ready"] and worker_ok:
        overall = "healthy"
    elif mongo or chroma:
        overall = "degraded"
    else:
        overall = "unavailable"
    return Health(
        status="ok" if both_db else "degraded",
        overall=overall,
        version=s.app_version,
        services={"mongodb": mongo, "chromadb": chroma},
        llm_providers_configured=providers,
        dependencies={
            "mongodb": {"status": "healthy" if mongo else "unavailable"},
            "chromadb": {"status": "healthy" if chroma else "unavailable"},
            "ollama": ollama,
        },
        knowledge_base={
            "worker_status": worker_status,
            "worker_running": worker_info["running"],
            "worker_initialized": worker_info["initialized"],
            "worker_ready": worker_info["ready"],
            "worker_error": worker_info["last_error"],
            "processed_count": worker_info["processed_count"],
            "current_job": worker_info["current_job"],
            "queue": queue,
            "embedding_ready": bool(ollama["embedding_model_ready"]),
            "retrieval_ready": bool(chroma and ollama["embedding_model_ready"]),
        },
    )
