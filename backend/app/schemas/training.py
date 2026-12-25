from datetime import datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from app.schemas.coach import Items, Sport

class TrainingRecommendation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    sport: Sport
    title: str = Field(min_length=1, max_length=120)
    rationale: str = Field(min_length=1, max_length=1000)
    exercises: Items = []
    sessions_per_week: int | None = Field(None, ge=1, le=7)
    session_minutes: int | None = Field(None, ge=5, le=240)
    safety_notes: Items = Field(min_length=1)
    limitations: Items = Field(min_length=1)

class AIAnalysisReport(BaseModel):
    model_config = ConfigDict(extra="forbid")
    assessment_id: str = Field(min_length=1)
    sport: Sport
    created_at: datetime
    summary: str = Field(min_length=1, max_length=1500)
    measured_angles: dict[str, float | None] = {}
    observations: Items = []
    recommendations: list[TrainingRecommendation] = Field([], max_length=5)
    confidence: Literal["low", "medium", "high"] | None = None
    medical_diagnosis: Literal[False] = False
    limitations: Items = Field(min_length=1)
