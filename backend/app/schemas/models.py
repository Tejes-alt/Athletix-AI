from typing import Any, Literal
from pydantic import BaseModel


class Sport(BaseModel):
    slug: str
    name: str
    analysis_available: bool = False


class Athlete(BaseModel):
    id: str
    display_name: str
    mode: Literal["development", "authenticated"]


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    overall: Literal["healthy", "degraded", "unavailable"] = "degraded"
    version: str = "1.0.0"
    services: dict[str, bool]
    llm_providers_configured: list[str]
    dependencies: dict[str, Any] = {}
    knowledge_base: dict[str, Any] = {}
