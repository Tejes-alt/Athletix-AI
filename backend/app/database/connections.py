import logging
import httpx
from pymongo import AsyncMongoClient
from app.core.config import get_settings

log = logging.getLogger(__name__)


async def mongo_ok() -> bool:
    s = get_settings()
    client = AsyncMongoClient(s.mongo_uri, serverSelectionTimeoutMS=800)
    try:
        # Ping the configured application database so least-privilege users scoped
        # strictly to MONGO_DB pass readiness without requiring admin-database access.
        await client[s.mongo_db].command("ping")
        return True
    except Exception as exc:
        log.warning("MongoDB unavailable: %s", type(exc).__name__)
        return False
    finally:
        await client.close()


async def chroma_ok() -> bool:
    try:
        async with httpx.AsyncClient(timeout=1) as client:
            response = await client.get(f"{get_settings().chroma_url}/api/v2/heartbeat")
        return response.is_success
    except httpx.HTTPError as exc:
        log.warning("ChromaDB unavailable: %s", type(exc).__name__)
        return False


async def ollama_embedding_status() -> dict:
    """Check whether Ollama is reachable and the configured embedding model is present."""
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=1.5) as client:
            r = await client.get(f"{s.ollama_base_url}/api/tags")
        if not r.is_success:
            return {"status": "unavailable", "embedding_model_ready": False}
        names = {m.get("name", "") for m in r.json().get("models", [])}
        ready = s.embedding_model in names or f"{s.embedding_model}:latest" in names
        return {"status": "healthy" if ready else "degraded", "embedding_model_ready": ready}
    except httpx.HTTPError as exc:
        log.warning("Ollama unavailable: %s", type(exc).__name__)
        return {"status": "unavailable", "embedding_model_ready": False}
