import asyncio
import logging
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from app.api.routes import router
from app.api.analysis import router as analysis_router
from app.api.coach import router as coach_router, usage as usage_router
from app.api.knowledge import router as knowledge_router
from app.core.config import get_settings
from app.database.connections import chroma_ok, mongo_ok
from app.genai.providers import configured_providers
from app.schemas.models import Health

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("athletix")
app = FastAPI(title="ATHLETIX AI", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=get_settings().cors_origins,
                   allow_methods=["*"], allow_headers=["*"])
app.include_router(router)
app.include_router(analysis_router)
app.include_router(coach_router)
app.include_router(usage_router)
app.include_router(knowledge_router)


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.error("Unhandled error on %s", request.url.path, exc_info=exc)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


@app.get("/health", response_model=Health)
async def health():
    mongo, chroma = await asyncio.gather(mongo_ok(), chroma_ok())
    return Health(status="ok" if mongo and chroma else "degraded",
                  services={"mongodb": mongo, "chromadb": chroma},
                  llm_providers_configured=configured_providers(get_settings()))
