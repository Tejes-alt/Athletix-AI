"""Pydantic v2 schemas for Stage 2 Authentication, RBAC, Athlete Profiles, Coach Relationships, and Admin."""
from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, Field, model_validator

Role = Literal["athlete", "coach", "admin"]
AccountStatus = Literal["active", "suspended", "pending_deletion"]
UnitSystem = Literal["metric", "imperial"]
ExperienceLevel = Literal["beginner", "intermediate", "advanced", "elite"]
RelationshipStatus = Literal["invited", "active", "rejected", "revoked", "expired"]

ROLE_PERMISSIONS: dict[str, set[str]] = {
    "athlete": {
        "profile:read_own", "profile:write_own",
        "assessments:read_own", "assessments:write_own",
        "coach:chat_own", "analytics:read_own",
        "relationships:respond", "account:manage_own",
    },
    "coach": {
        "profile:read_own", "profile:write_own",
        "coach:dashboard", "coach:invite",
        "athletes:read_assigned", "assessments:read_assigned",
        "relationships:manage_own", "account:manage_own",
    },
    "admin": {
        "profile:read_own", "profile:write_own",
        "admin:users", "admin:roles", "admin:audit", "admin:relationships",
        "kb:admin", "account:manage_own",
    },
}


# ---------- Auth ----------

class RegisterRequest(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    password_confirm: str = Field(min_length=10, max_length=128)
    username: str | None = Field(None, min_length=3, max_length=40)
    role: Role = "athlete"
    admin_verification_token: str | None = Field(None, max_length=256)
    accepted_terms: bool

    @model_validator(mode="after")
    def checks(self):
        if self.password != self.password_confirm:
            raise ValueError("Passwords do not match")
        if not self.accepted_terms:
            raise ValueError("You must accept the terms and privacy policy")
        return self


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=1, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: Literal["bearer"] = "bearer"
    expires_in: int
    csrf_token: str
    user: dict[str, Any]


class VerifyEmailRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)


class EmailOnlyRequest(BaseModel):
    email: str = Field(min_length=3, max_length=254)


class ResetPasswordRequest(BaseModel):
    token: str = Field(min_length=10, max_length=256)
    new_password: str = Field(min_length=10, max_length=128)
    new_password_confirm: str = Field(min_length=10, max_length=128)

    @model_validator(mode="after")
    def match(self):
        if self.new_password != self.new_password_confirm:
            raise ValueError("Passwords do not match")
        return self


class ChangePasswordRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=10, max_length=128)
    new_password_confirm: str = Field(min_length=10, max_length=128)

    @model_validator(mode="after")
    def match(self):
        if self.new_password != self.new_password_confirm:
            raise ValueError("Passwords do not match")
        return self


# ---------- Athlete Profile & Measurements ----------

class TrainingPreferences(BaseModel):
    training_days: list[str] = Field(default_factory=list, max_length=7)
    preferred_session_minutes: int | None = Field(None, ge=10, le=360)
    training_location: str = Field("", max_length=100)
    available_equipment: list[str] = Field(default_factory=list, max_length=40)
    training_intensity: Literal["low", "moderate", "high", "mixed", ""] = ""
    fitness_goals: list[str] = Field(default_factory=list, max_length=20)
    preferred_styles: list[str] = Field(default_factory=list, max_length=20)
    exercise_restrictions: list[str] = Field(default_factory=list, max_length=20)
    share_restrictions_with_coach: bool = False


class AthleteProfileUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=120)
    profile_picture_url: str | None = Field(None, max_length=500)
    date_of_birth: str | None = Field(None, max_length=20)
    gender: str | None = Field(None, max_length=40)
    country: str | None = Field(None, max_length=80)
    city: str | None = Field(None, max_length=80)
    preferred_language: str | None = Field(None, max_length=20)
    timezone: str | None = Field(None, max_length=64)
    unit_system: UnitSystem | None = None
    primary_sport: str | None = Field(None, max_length=60)
    secondary_sports: list[str] | None = Field(None, max_length=10)
    playing_position: str | None = Field(None, max_length=60)
    experience_level: ExperienceLevel | None = None
    years_of_experience: float | None = Field(None, ge=0, le=80)
    training_frequency_per_week: int | None = Field(None, ge=0, le=21)
    training_environment: str | None = Field(None, max_length=80)
    competitive_level: str | None = Field(None, max_length=60)
    dominant_hand: Literal["left", "right", "ambidextrous", ""] | None = None
    dominant_leg: Literal["left", "right", "both", ""] | None = None
    athletic_goals: list[str] | None = Field(None, max_length=15)
    coach_data_sharing_consent: bool | None = None


class MeasurementCreate(BaseModel):
    height: float | None = Field(None, gt=0)
    weight: float | None = Field(None, gt=0)
    unit_system: UnitSystem = "metric"
    chest_cm: float | None = Field(None, ge=30, le=220)
    waist_cm: float | None = Field(None, ge=30, le=220)
    hip_cm: float | None = Field(None, ge=30, le=220)
    body_fat_percent: float | None = Field(None, ge=2, le=70)
    measured_at: datetime | None = None
    notes: str = Field("", max_length=300)


# ---------- Coach & Relationships ----------

class CoachProfileUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=2, max_length=120)
    bio: str | None = Field(None, max_length=1000)
    specializations: list[str] | None = Field(None, max_length=20)
    certifications: list[str] | None = Field(None, max_length=20)
    years_experience: int | None = Field(None, ge=0, le=80)
    timezone: str | None = Field(None, max_length=64)


class InvitationCreate(BaseModel):
    athlete_email: str = Field(min_length=3, max_length=254)
    message: str = Field("", max_length=400)


class RelationshipCreate(BaseModel):
    coach_id: str | None = None
    athlete_id: str | None = None
    message: str = Field("", max_length=400)


# ---------- Admin & Account ----------

class AdminStatusUpdate(BaseModel):
    status: Literal["active", "suspended"]
    reason: str = Field("", max_length=300)


class AdminRoleUpdate(BaseModel):
    role: Role
    reason: str = Field("", max_length=300)


class AdminUserCreate(BaseModel):
    full_name: str = Field(min_length=2, max_length=120)
    email: str = Field(min_length=3, max_length=254)
    password: str = Field(min_length=10, max_length=128)
    username: str | None = Field(None, min_length=3, max_length=40)
    role: Role = "athlete"
    email_verified: bool = True


class AdminCoachAssign(BaseModel):
    coach_id: str = Field(min_length=1)
    athlete_id: str = Field(min_length=1)
    grant_consent: bool = False
    reason: str = Field("", max_length=300)


class AccountDeleteRequest(BaseModel):
    confirmation: Literal["DELETE"]
    password: str = Field(min_length=1, max_length=128)
