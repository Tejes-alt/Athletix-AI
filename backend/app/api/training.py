"""Stage 3 Training Arena REST API router."""
from fastapi import APIRouter, Depends, Query
from app.api.deps import CurrentUser, require_user
from app.schemas.training_arena import (
    CoachNoteCreate,
    ExerciseCreate,
    ExerciseUpdate,
    RecommendationDecisionRequest,
    SessionCompleteRequest,
    SessionPatchRequest,
    SessionStartRequest,
    SetRecordRequest,
    TrainingPlanCreate,
    TrainingPlanGenerateRequest,
    TrainingPlanUpdate,
    WorkoutCreate,
    WorkoutUpdate,
)
from app.services import training_service as svc

router = APIRouter(prefix="/api/v1", tags=["training-arena"])


# ---------- Module A: Exercise Library ----------

@router.get("/exercises")
async def list_exercises(
    q: str = "",
    category: str = "",
    muscle: str = "",
    equipment: str = "",
    difficulty: str = "",
    sport: str = "",
    goal: str = "",
    include_inactive: bool = False,
    sort_by: str = "name",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_exercises(
        user, q=q, category=category, muscle=muscle, equipment=equipment,
        difficulty=difficulty, sport=sport, goal=goal, include_inactive=include_inactive,
        sort_by=sort_by, page=page, page_size=page_size,
    )


@router.get("/exercises/{exercise_id}")
async def get_exercise(exercise_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_exercise_detail(user, exercise_id)


@router.post("/exercises", status_code=201)
async def create_exercise(body: ExerciseCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_exercise(user, body)


@router.patch("/exercises/{exercise_id}")
async def update_exercise(exercise_id: str, body: ExerciseUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_exercise(user, exercise_id, body)


@router.delete("/exercises/{exercise_id}")
async def deactivate_exercise(exercise_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.deactivate_exercise(user, exercise_id)


# ---------- Module B: Workout Builder ----------

@router.get("/workouts")
async def list_workouts(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_workouts(user, page=page, page_size=page_size)


@router.post("/workouts", status_code=201)
async def create_workout(body: WorkoutCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_workout(user, body)


@router.get("/workouts/{workout_id}")
async def get_workout(workout_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_workout(user, workout_id)


@router.patch("/workouts/{workout_id}")
async def update_workout(workout_id: str, body: WorkoutUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_workout(user, workout_id, body)


@router.delete("/workouts/{workout_id}")
async def delete_workout(workout_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.delete_workout(user, workout_id)


@router.post("/workouts/{workout_id}/duplicate", status_code=201)
async def duplicate_workout(workout_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.duplicate_workout(user, workout_id)


# ---------- Module C: Intelligent Training Plans ----------

@router.get("/training/plans")
async def list_plans(
    athlete_id: str | None = None,
    status: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_plans(user, athlete_id=athlete_id, status=status, page=page, page_size=page_size)


@router.post("/training/plans", status_code=201)
async def create_plan(body: TrainingPlanCreate, user: CurrentUser = Depends(require_user)):
    return await svc.create_plan(user, body)


@router.post("/training/plans/generate", status_code=201)
async def generate_plan(body: TrainingPlanGenerateRequest, user: CurrentUser = Depends(require_user)):
    return await svc.generate_plan(user, body)


@router.get("/training/plans/{plan_id}")
async def get_plan(plan_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_plan(user, plan_id)


@router.patch("/training/plans/{plan_id}")
async def update_plan(plan_id: str, body: TrainingPlanUpdate, user: CurrentUser = Depends(require_user)):
    return await svc.update_plan(user, plan_id, body)


@router.post("/training/plans/{plan_id}/activate")
async def activate_plan(plan_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.transition_plan_status(user, plan_id, "active")


@router.post("/training/plans/{plan_id}/pause")
async def pause_plan(plan_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.transition_plan_status(user, plan_id, "paused")


@router.post("/training/plans/{plan_id}/complete")
async def complete_plan(plan_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.transition_plan_status(user, plan_id, "completed")


# ---------- Module D: Training Sessions ----------

@router.get("/training/sessions")
async def list_sessions(
    athlete_id: str | None = None,
    status: str = "",
    plan_id: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    user: CurrentUser = Depends(require_user),
):
    return await svc.list_sessions(user, athlete_id=athlete_id, status=status, plan_id=plan_id, page=page, page_size=page_size)


@router.post("/training/sessions/start", status_code=201)
async def start_session(body: SessionStartRequest, user: CurrentUser = Depends(require_user)):
    return await svc.start_session(user, body)


@router.get("/training/sessions/{session_id}")
async def get_session(session_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_session(user, session_id)


@router.patch("/training/sessions/{session_id}")
async def patch_session(session_id: str, body: SessionPatchRequest, user: CurrentUser = Depends(require_user)):
    return await svc.patch_session(user, session_id, body)


@router.post("/training/sessions/{session_id}/sets")
async def record_set(session_id: str, body: SetRecordRequest, user: CurrentUser = Depends(require_user)):
    return await svc.record_set(user, session_id, body)


@router.post("/training/sessions/{session_id}/pause")
async def pause_session(session_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.patch_session(user, session_id, SessionPatchRequest(status="paused"))


@router.post("/training/sessions/{session_id}/resume")
async def resume_session(session_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.patch_session(user, session_id, SessionPatchRequest(status="in_progress"))


@router.post("/training/sessions/{session_id}/complete")
async def complete_session(session_id: str, body: SessionCompleteRequest, user: CurrentUser = Depends(require_user)):
    return await svc.complete_session(user, session_id, body)


# ---------- Module E: Adaptive Recommendations ----------

@router.get("/training/recommendations")
async def list_recommendations(
    athlete_id: str | None = None,
    status: str = "",
    user: CurrentUser = Depends(require_user),
):
    return {"items": await svc.list_recommendations(user, athlete_id=athlete_id, status=status)}


@router.get("/training/recommendations/{recommendation_id}")
async def get_recommendation(recommendation_id: str, user: CurrentUser = Depends(require_user)):
    return await svc.get_recommendation(user, recommendation_id)


@router.post("/training/recommendations/{recommendation_id}/accept")
async def accept_recommendation(
    recommendation_id: str,
    body: RecommendationDecisionRequest = RecommendationDecisionRequest(),
    user: CurrentUser = Depends(require_user),
):
    return await svc.decide_recommendation(user, recommendation_id, "accepted", body.reason)


@router.post("/training/recommendations/{recommendation_id}/reject")
async def reject_recommendation(
    recommendation_id: str,
    body: RecommendationDecisionRequest = RecommendationDecisionRequest(),
    user: CurrentUser = Depends(require_user),
):
    return await svc.decide_recommendation(user, recommendation_id, "rejected", body.reason)


@router.post("/training/recommendations/{recommendation_id}/defer")
async def defer_recommendation(
    recommendation_id: str,
    body: RecommendationDecisionRequest = RecommendationDecisionRequest(),
    user: CurrentUser = Depends(require_user),
):
    return await svc.decide_recommendation(user, recommendation_id, "deferred", body.reason)


# ---------- Module F: Training Analytics & PRs ----------

@router.get("/training/analytics/overview")
async def analytics_overview(
    athlete_id: str | None = None,
    days: int = Query(30, ge=1, le=365),
    user: CurrentUser = Depends(require_user),
):
    return await svc.analytics_overview(user, athlete_id=athlete_id, days=days)


@router.get("/training/analytics/volume")
async def analytics_volume(
    athlete_id: str | None = None,
    days: int = Query(90, ge=1, le=365),
    plan_id: str = "",
    user: CurrentUser = Depends(require_user),
):
    return await svc.analytics_volume(user, athlete_id=athlete_id, days=days, plan_id=plan_id)


@router.get("/training/analytics/progression")
async def analytics_progression(
    exercise_id: str = Query(..., min_length=1),
    athlete_id: str | None = None,
    days: int = Query(180, ge=1, le=730),
    user: CurrentUser = Depends(require_user),
):
    return await svc.analytics_progression(user, exercise_id=exercise_id, athlete_id=athlete_id, days=days)


@router.get("/training/analytics/adherence")
async def analytics_adherence(
    athlete_id: str | None = None,
    days: int = Query(30, ge=1, le=365),
    user: CurrentUser = Depends(require_user),
):
    return await svc.analytics_adherence(user, athlete_id=athlete_id, days=days)


@router.get("/training/records")
async def list_records(
    athlete_id: str | None = None,
    exercise_id: str = "",
    user: CurrentUser = Depends(require_user),
):
    return {"items": await svc.list_personal_records(user, athlete_id=athlete_id, exercise_id=exercise_id)}


# ---------- Module G: Coach Training Management ----------

@router.get("/coach/training/athletes")
async def list_coach_athletes(user: CurrentUser = Depends(require_user)):
    return {"items": await svc.list_coach_athletes(user)}


@router.post("/coach/training/athletes/{athlete_id}/notes", status_code=201)
async def add_coach_note(athlete_id: str, body: CoachNoteCreate, user: CurrentUser = Depends(require_user)):
    return await svc.add_coach_note(user, athlete_id, body)


@router.get("/training/notes")
async def list_my_coach_notes(athlete_id: str | None = None, user: CurrentUser = Depends(require_user)):
    target = athlete_id or user.id
    return {"items": await svc.list_coach_notes(user, target)}
