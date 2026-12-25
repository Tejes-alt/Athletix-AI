import logging
import httpx
from pymongo import AsyncMongoClient
from app.core.config import get_settings

log = logging.getLogger(__name__)


async def mongo_ok() -> bool:
    client = AsyncMongoClient(get_settings().mongo_uri, serverSelectionTimeoutMS=800)
    try:
        await client.admin.command("ping")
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
