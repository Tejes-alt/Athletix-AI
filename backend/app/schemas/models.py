from typing import Literal
from pydantic import BaseModel


class Sport(BaseModel):
    slug: str
    name: str
    analysis_available: bool = False


class Athlete(BaseModel):
    id: str
    display_name: str
    mode: Literal["development"]


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    services: dict[str, bool]
    llm_providers_configured: list[str]
