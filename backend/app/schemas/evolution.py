"""Stage 4 Athlete Evolution, Performance Intelligence & Digital Twin Pydantic schemas."""
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field

GoalCategory = Literal[
    "strength", "endurance", "mobility", "consistency", "exercise_specific", "competition_prep", "personal"
]
GoalStatus = Literal["active", "completed", "paused", "stalled", "archived"]
ForecastMethod = Literal["auto", "linear", "moving_average", "exponential_smoothing"]
ReportType = Literal[
    "weekly", "monthly", "quarterly", "digital_twin", "goal_progress", "biomechanics", "consistency"
]
TimeRange = Literal["7d", "30d", "90d", "6m", "1y", "all"]


class DigitalTwinRecalculateRequest(BaseModel):
    event_type: str = Field(default="manual_recalculate", max_length=60)
    idempotency_key: str | None = Field(None, max_length=120)
    force_snapshot: bool = False


class GoalCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    category: GoalCategory
    exercise_id: str | None = Field(None, max_length=100)
    baseline_value: float = Field(ge=0, le=100000)
    target_value: float = Field(gt=0, le=100000)
    unit: str = Field(min_length=1, max_length=30)
    start_date: str | None = None
    target_date: str = Field(min_length=8, max_length=40)


class GoalUpdate(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, max_length=1000)
    target_value: float | None = Field(None, gt=0, le=100000)
    target_date: str | None = Field(None, min_length=8, max_length=40)
    current_value: float | None = Field(None, ge=0, le=100000)
    status: GoalStatus | None = None


class RecoveryObservationCreate(BaseModel):
    observed_at: str | None = None
    sleep_duration_hours: float | None = Field(None, ge=0, le=24)
    perceived_recovery: int | None = Field(None, ge=1, le=5)
    fatigue: int | None = Field(None, ge=1, le=5)
    soreness: int | None = Field(None, ge=1, le=5)
    readiness_score: int | None = Field(None, ge=1, le=5)
    resting_hr_bpm: int | None = Field(None, ge=30, le=220)
    subjective_stress: int | None = Field(None, ge=1, le=5)
    notes: str | None = Field(None, max_length=600)


class ForecastGenerateRequest(BaseModel):
    metric_name: Literal["weekly_volume_kg", "exercise_max_weight_kg", "exercise_est_1rm_kg", "weekly_sessions"] = "weekly_volume_kg"
    exercise_id: str | None = Field(None, max_length=100)
    horizon_weeks: Literal[2, 4, 8, 12] = 4
    method: ForecastMethod = "auto"


class ReportGenerateRequest(BaseModel):
    report_type: ReportType = "weekly"
    period_days: int | None = Field(None, ge=1, le=365)


class DevelopmentNoteCreate(BaseModel):
    note: str = Field(min_length=2, max_length=2000)
    category: Literal["evolution", "strength", "endurance", "mobility", "recovery", "biomechanics", "goal"] = "evolution"
    goal_id: str | None = None


class AIInsightRequest(BaseModel):
    focus: Literal[
        "weekly_review", "monthly_report", "strength_progression", "plateau_analysis",
        "goal_progress", "consistency", "weakness_identification", "training_adjustments", "twin_changes"
    ] = "weekly_review"
    period_days: int = Field(default=30, ge=7, le=365)


class AIInsightOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    summary: str = Field(min_length=5, max_length=1000)
    positive_developments: list[str] = Field(default_factory=list, max_length=8)
    areas_requiring_attention: list[str] = Field(default_factory=list, max_length=8)
    evidence: list[str] = Field(default_factory=list, max_length=10)
    relevant_measurements: dict[str, Any] = Field(default_factory=dict)
    recommendations: list[str] = Field(default_factory=list, max_length=8)
    confidence: Literal["low", "medium", "high"] = "medium"
    limitations: list[str] = Field(min_length=1, max_length=8)
    medical_diagnosis: Literal[False] = False
