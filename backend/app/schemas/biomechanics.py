"""Stage 5 Video Analysis, Biomechanics & Multi-Sport Intelligence Pydantic schemas."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

JobStatus = Literal["queued", "validating", "preprocessing", "processing", "completed", "failed", "cancelled"]
ProvenanceType = Literal["measured", "estimated", "inferred", "ai_generated", "unavailable"]


class AnalyzeVideoRequest(BaseModel):
    asset_id: str = Field(min_length=1, max_length=100)
    sport_id: str = Field(default="gym_strength", min_length=1, max_length=60)
    exercise: str = Field(default="squat", min_length=1, max_length=60)
    camera_view: Literal["side", "front", "rear", "diagonal", "unknown"] = "side"
    target_fps: float = Field(default=10.0, ge=1.0, le=30.0)
    idempotency_key: str | None = Field(None, max_length=120)


class AssessmentCompareRequest(BaseModel):
    assessment_ids: list[str] = Field(min_length=2, max_length=4)


class TechniqueNoteCreate(BaseModel):
    note: str = Field(min_length=2, max_length=2000)
    assessment_id: str | None = None
    category: Literal["technique", "camera", "mobility", "consistency", "general"] = "technique"


class AIBiomechanicsExplanation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=5, max_length=1000)
    observed_strengths: list[str] = Field(default_factory=list, max_length=8)
    movement_observations: list[str] = Field(default_factory=list, max_length=8)
    supporting_measurements: dict[str, Any] = Field(default_factory=dict)
    potential_improvement_areas: list[str] = Field(default_factory=list, max_length=8)
    recommendations: list[str] = Field(default_factory=list, max_length=8)
    confidence: Literal["low", "medium", "high"] = "low"
    limitations: list[str] = Field(min_length=1, max_length=8)
    safety_notes: list[str] = Field(min_length=1, max_length=6)
    medical_diagnosis: Literal[False] = False
