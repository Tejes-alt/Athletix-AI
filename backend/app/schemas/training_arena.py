"""Stage 3 Training Arena Pydantic schemas (Exercise Library, Workout Builder, Plans, Sessions, Adaptive Engine, Analytics, Coach)."""
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

ExerciseCategory = Literal[
    "strength",
    "hypertrophy",
    "mobility",
    "flexibility",
    "conditioning",
    "plyometrics",
    "balance",
    "stability",
    "rehab_low_intensity",
]

DifficultyLevel = Literal["beginner", "intermediate", "advanced"]

ExerciseType = Literal["strength", "cardio", "timed", "mobility", "plyometric"]

MovementPattern = Literal[
    "squat", "hinge", "push", "pull", "lunge", "core", "carry", "locomotion", "mobility", "balance", "plyometric"
]

TrainingGoal = Literal[
    "strength",
    "hypertrophy",
    "general_fitness",
    "endurance",
    "speed",
    "power",
    "mobility",
    "athletic_conditioning",
    "sport_specific",
    "gpp",
]

PeriodizationStrategy = Literal["linear", "undulating", "block"]
TrainingPhaseType = Literal["foundation", "accumulation", "intensification", "deload", "performance"]
SessionStatus = Literal["scheduled", "in_progress", "paused", "completed", "skipped", "cancelled", "abandoned"]
PlanStatus = Literal["draft", "active", "paused", "completed", "archived"]
RecommendationStatus = Literal["pending", "accepted", "rejected", "deferred"]
RecommendationType = Literal[
    "increase_load",
    "maintain_load",
    "reduce_load",
    "adjust_reps",
    "adjust_sets",
    "swap_exercise",
    "add_recovery",
    "adjust_schedule",
    "reduce_volume",
    "repeat_phase",
    "stop_exercise_safety",
]


# ---------- Module A: Exercise Library ----------

class ExerciseBase(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(min_length=5, max_length=1000)
    instructions: list[str] = Field(min_length=1, max_length=20)
    category: ExerciseCategory
    primary_muscle_groups: list[str] = Field(min_length=1, max_length=8)
    secondary_muscle_groups: list[str] = Field(default_factory=list, max_length=10)
    equipment: list[str] = Field(default_factory=lambda: ["bodyweight"], max_length=8)
    difficulty: DifficultyLevel = "beginner"
    movement_pattern: MovementPattern = "squat"
    exercise_type: ExerciseType = "strength"
    supported_sports: list[str] = Field(default_factory=list, max_length=12)
    training_goals: list[TrainingGoal] = Field(default_factory=list, max_length=10)
    safety_considerations: list[str] = Field(default_factory=list, max_length=10)
    contraindication_notes: list[str] = Field(default_factory=list, max_length=8)
    media_url: str | None = Field(None, max_length=500)
    training_recommendations: str | None = Field(None, max_length=600)


class ExerciseCreate(ExerciseBase):
    slug: str | None = Field(None, min_length=2, max_length=120)
    visibility: Literal["global", "coach_private"] = "global"


class ExerciseUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, min_length=5, max_length=1000)
    instructions: list[str] | None = Field(None, min_length=1, max_length=20)
    category: ExerciseCategory | None = None
    primary_muscle_groups: list[str] | None = Field(None, min_length=1, max_length=8)
    secondary_muscle_groups: list[str] | None = Field(None, max_length=10)
    equipment: list[str] | None = Field(None, max_length=8)
    difficulty: DifficultyLevel | None = None
    movement_pattern: MovementPattern | None = None
    exercise_type: ExerciseType | None = None
    supported_sports: list[str] | None = None
    training_goals: list[TrainingGoal] | None = None
    safety_considerations: list[str] | None = None
    contraindication_notes: list[str] | None = None
    media_url: str | None = None
    training_recommendations: str | None = None
    is_active: bool | None = None


class ExerciseOut(ExerciseBase):
    exercise_id: str
    slug: str
    visibility: Literal["global", "coach_private"] = "global"
    owner_id: str | None = None
    is_active: bool = True
    created_at: str
    updated_at: str
    related_exercises: list[dict[str, Any]] = Field(default_factory=list)


# ---------- Module B: Workout Builder ----------

class ExercisePrescription(BaseModel):
    model_config = ConfigDict(extra="forbid")
    exercise_id: str = Field(min_length=1, max_length=100)
    exercise_name: str | None = Field(None, max_length=120)
    order: int = Field(default=0, ge=0, le=100)
    sets: int | None = Field(None, ge=1, le=20)
    reps: int | None = Field(None, ge=1, le=200)
    reps_range: str | None = Field(None, max_length=20)
    weight_kg: float | None = Field(None, ge=0, le=1000)
    duration_seconds: int | None = Field(None, ge=5, le=14400)
    distance_meters: float | None = Field(None, ge=0, le=100000)
    rest_seconds: int = Field(default=60, ge=0, le=600)
    tempo: str | None = Field(None, max_length=20)
    target_rpe: float | None = Field(None, ge=1, le=10)
    notes: str | None = Field(None, max_length=500)

    @model_validator(mode="after")
    def validate_has_metric(self):
        if self.sets is None and self.duration_seconds is None and self.distance_meters is None:
            raise ValueError("Prescription must include at least sets, duration_seconds, or distance_meters")
        if self.weight_kg is not None and self.weight_kg < 0:
            raise ValueError("weight_kg must be non-negative")
        return self


class WorkoutCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str = Field(default="", max_length=1000)
    objective: str = Field(default="general_fitness", max_length=100)
    sport: str = Field(default="general", max_length=60)
    exercises: list[ExercisePrescription] = Field(min_length=1, max_length=30)
    estimated_duration_minutes: int | None = Field(None, ge=5, le=300)
    visibility: Literal["private", "coach_shared"] = "private"
    is_template: bool = True


class WorkoutUpdate(BaseModel):
    name: str | None = Field(None, min_length=2, max_length=120)
    description: str | None = Field(None, max_length=1000)
    objective: str | None = Field(None, max_length=100)
    sport: str | None = Field(None, max_length=60)
    exercises: list[ExercisePrescription] | None = Field(None, min_length=1, max_length=30)
    estimated_duration_minutes: int | None = Field(None, ge=5, le=300)
    visibility: Literal["private", "coach_shared"] | None = None
    is_template: bool | None = None


# ---------- Module C: Intelligent Training Plans ----------

class PlanWorkoutDay(BaseModel):
    day_of_week: int = Field(ge=1, le=7)  # 1=Mon ... 7=Sun
    day_label: str = Field(min_length=2, max_length=40)
    title: str = Field(min_length=2, max_length=120)
    focus: str = Field(default="", max_length=120)
    is_recovery_day: bool = False
    estimated_minutes: int = Field(default=45, ge=0, le=240)
    exercises: list[ExercisePrescription] = Field(default_factory=list, max_length=25)
    notes: str | None = Field(None, max_length=500)


class TrainingPhase(BaseModel):
    phase_number: int = Field(ge=1, le=12)
    name: str = Field(min_length=2, max_length=80)
    phase_type: TrainingPhaseType
    start_week: int = Field(ge=1, le=24)
    end_week: int = Field(ge=1, le=24)
    intensity_guidance: str = Field(min_length=2, max_length=300)
    volume_multiplier: float = Field(default=1.0, ge=0.4, le=1.5)
    target_rpe_range: str = Field(default="7-8", max_length=20)
    focus_notes: str = Field(default="", max_length=400)


class TrainingPlanGenerateRequest(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=120)
    sport: str | None = Field(None, max_length=60)
    primary_goal: TrainingGoal | None = None
    secondary_goals: list[TrainingGoal] = Field(default_factory=list, max_length=4)
    experience_level: DifficultyLevel | None = None
    duration_weeks: int = Field(default=4, ge=1, le=24)
    days_per_week: int | None = Field(None, ge=1, le=7)
    session_duration_minutes: int | None = Field(None, ge=15, le=180)
    available_equipment: list[str] | None = None
    preferred_exercises: list[str] = Field(default_factory=list, max_length=20)
    exercise_restrictions: list[str] = Field(default_factory=list, max_length=20)
    periodization_strategy: PeriodizationStrategy | None = None
    recovery_status: Literal["fresh", "normal", "fatigued", "recovering"] = "normal"
    coach_instructions: str | None = Field(None, max_length=1000)
    preview_only: bool = False
    athlete_id: str | None = None  # Coach assignment only; verified server-side


class TrainingPlanCreate(BaseModel):
    title: str = Field(min_length=2, max_length=120)
    goal: TrainingGoal
    secondary_goals: list[TrainingGoal] = Field(default_factory=list)
    sport: str = Field(default="general", max_length=60)
    experience_level: DifficultyLevel = "beginner"
    duration_weeks: int = Field(default=4, ge=1, le=24)
    days_per_week: int = Field(default=3, ge=1, le=7)
    periodization_strategy: PeriodizationStrategy = "linear"
    phases: list[TrainingPhase] = Field(default_factory=list)
    weekly_schedule: list[PlanWorkoutDay] = Field(min_length=1, max_length=7)
    progression_strategy: str = Field(default="Progressive overload with conservative load increments.", max_length=600)
    completion_criteria: str = Field(default="Complete at least 80% of scheduled sessions across all phases.", max_length=400)
    safety_notes: list[str] = Field(default_factory=list)
    athlete_id: str | None = None


class TrainingPlanUpdate(BaseModel):
    title: str | None = Field(None, min_length=2, max_length=120)
    goal: TrainingGoal | None = None
    secondary_goals: list[TrainingGoal] | None = None
    weekly_schedule: list[PlanWorkoutDay] | None = None
    phases: list[TrainingPhase] | None = None
    progression_strategy: str | None = Field(None, max_length=600)
    completion_criteria: str | None = Field(None, max_length=400)
    safety_notes: list[str] | None = None
    change_summary: str | None = Field(None, max_length=300)


class AIGeneratedPlanPayload(BaseModel):
    """Strict schema validated against LLM structured JSON output."""
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=2, max_length=120)
    progression_strategy: str = Field(min_length=5, max_length=600)
    weekly_schedule: list[PlanWorkoutDay] = Field(min_length=1, max_length=7)
    safety_notes: list[str] = Field(min_length=1, max_length=10)


# ---------- Module D: Training Sessions ----------

class SessionStartRequest(BaseModel):
    plan_id: str | None = None
    workout_id: str | None = None
    day_of_week: int | None = Field(None, ge=1, le=7)
    title: str | None = Field(None, max_length=120)
    exercises: list[ExercisePrescription] | None = None
    idempotency_key: str | None = Field(None, max_length=100)


class SetRecordRequest(BaseModel):
    exercise_id: str = Field(min_length=1, max_length=100)
    set_number: int = Field(ge=1, le=30)
    planned_reps: int | None = Field(None, ge=0, le=500)
    actual_reps: int | None = Field(None, ge=0, le=500)
    planned_weight_kg: float | None = Field(None, ge=0, le=1000)
    actual_weight_kg: float | None = Field(None, ge=0, le=1000)
    actual_duration_seconds: int | None = Field(None, ge=0, le=14400)
    actual_distance_meters: float | None = Field(None, ge=0, le=100000)
    rpe: float | None = Field(None, ge=1, le=10)
    notes: str | None = Field(None, max_length=500)
    completed: bool = True
    skipped: bool = False


class SessionPatchRequest(BaseModel):
    status: SessionStatus | None = None
    current_exercise_index: int | None = Field(None, ge=0, le=50)
    exercise_states: dict[str, str] | None = None
    notes: str | None = Field(None, max_length=1000)
    elapsed_seconds: int | None = Field(None, ge=0, le=86400)


class SessionCompleteRequest(BaseModel):
    fatigue_score: int | None = Field(None, ge=1, le=5)
    recovery_score: int | None = Field(None, ge=1, le=5)
    perceived_difficulty: int | None = Field(None, ge=1, le=10)
    pain_reported: bool = False
    pain_notes: str | None = Field(None, max_length=500)
    notes: str | None = Field(None, max_length=1000)
    elapsed_seconds: int | None = Field(None, ge=0, le=86400)


# ---------- Module E: Adaptive Engine ----------

class RecommendationDecisionRequest(BaseModel):
    reason: str | None = Field(None, max_length=400)


# ---------- Module G: Coach Training Notes ----------

class CoachNoteCreate(BaseModel):
    note: str = Field(min_length=2, max_length=2000)
    session_id: str | None = None
    plan_id: str | None = None
    category: Literal["general", "technique", "progression", "recovery", "schedule"] = "general"
