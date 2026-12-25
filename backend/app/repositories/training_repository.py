"""MongoDB repository and idempotent seed logic for Stage 3 Training Arena."""
from datetime import datetime, timezone
from app.repositories import auth_repository
from app.training.seed_exercises import SEED_EXERCISES


def db():
    return auth_repository.db()


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


async def ensure_training_indexes(database=None) -> None:
    d = database if database is not None else db()
    await d.exercises.create_index("exercise_id", unique=True)
    await d.exercises.create_index("slug", unique=True)
    await d.exercises.create_index([("category", 1), ("difficulty", 1)])
    await d.exercises.create_index([("is_active", 1), ("visibility", 1)])
    await d.workout_templates.create_index("workout_id", unique=True)
    await d.workout_templates.create_index([("owner_id", 1), ("updated_at", -1)])
    await d.training_plans.create_index("plan_id", unique=True)
    await d.training_plans.create_index([("athlete_id", 1), ("status", 1), ("created_at", -1)])
    await d.training_plans.create_index([("coach_id", 1), ("status", 1)])
    await d.training_plan_versions.create_index([("plan_id", 1), ("version_number", 1)], unique=True)
    await d.training_sessions.create_index("session_id", unique=True)
    await d.training_sessions.create_index([("athlete_id", 1), ("status", 1), ("scheduled_at", -1)])
    await d.training_sessions.create_index([("plan_id", 1), ("scheduled_at", -1)])
    await d.training_session_sets.create_index([("session_id", 1), ("exercise_id", 1), ("set_number", 1)], unique=True)
    await d.training_session_sets.create_index([("athlete_id", 1), ("exercise_id", 1), ("recorded_at", -1)])
    await d.training_feedback.create_index("feedback_id", unique=True)
    await d.training_feedback.create_index([("athlete_id", 1), ("session_id", 1)])
    await d.training_recommendations.create_index("recommendation_id", unique=True)
    await d.training_recommendations.create_index([("athlete_id", 1), ("status", 1), ("created_at", -1)])
    await d.personal_records.create_index([("athlete_id", 1), ("exercise_id", 1), ("record_type", 1)], unique=True)
    await d.coach_training_notes.create_index("note_id", unique=True)
    await d.coach_training_notes.create_index([("athlete_id", 1), ("coach_id", 1), ("created_at", -1)])
    await d.training_analytics.create_index([("athlete_id", 1), ("period_key", 1)], unique=True)


async def seed_exercises(database=None) -> int:
    """Idempotently seed the global exercise catalog without overwriting admin edits."""
    d = database if database is not None else db()
    ts = _now_iso()
    inserted = 0
    for item in SEED_EXERCISES:
        existing = await d.exercises.find_one({"exercise_id": item["exercise_id"]})
        if existing:
            continue
        doc = {
            **item,
            "media_url": item.get("media_url"),
            "visibility": "global",
            "owner_id": None,
            "is_active": True,
            "created_at": ts,
            "updated_at": ts,
        }
        await d.exercises.insert_one(doc)
        inserted += 1
    return inserted
