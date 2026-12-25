"""Collection names and indexes: (fields, unique). Apply with ensure_indexes."""

def _ix(*fields: str, unique: bool = False):
    return ([(f, 1) for f in fields], unique)

COLLECTIONS = {
    "users": [_ix("email", unique=True)],
    "athlete_profiles": [_ix("user_id", unique=True)],
    "sports": [_ix("slug", unique=True)],
    "techniques": [_ix("sport_id", "slug", unique=True)],
    "assessments": [_ix("athlete_id", "created_at")],
    "comparisons": [_ix("athlete_id", "created_at")],
    "training_plans": [_ix("plan_id", unique=True), _ix("athlete_id", "status", "created_at"), _ix("coach_id", "status")],
    "training_plan_versions": [_ix("plan_id", "version_number", unique=True), _ix("plan_id", "created_at")],
    "training_sessions": [_ix("session_id", unique=True), _ix("athlete_id", "status", "scheduled_at"), _ix("plan_id", "scheduled_at")],
    "training_session_sets": [_ix("session_id", "exercise_id", "set_number", unique=True), _ix("athlete_id", "exercise_id", "recorded_at")],
    "training_feedback": [_ix("feedback_id", unique=True), _ix("athlete_id", "session_id", "created_at")],
    "training_recommendations": [_ix("recommendation_id", unique=True), _ix("athlete_id", "status", "created_at")],
    "training_analytics": [_ix("athlete_id", "period_key", unique=True)],
    "personal_records": [_ix("athlete_id", "exercise_id", "record_type", unique=True), _ix("athlete_id", "achieved_at")],
    "coach_training_notes": [_ix("note_id", unique=True), _ix("athlete_id", "coach_id", "created_at")],
    "workout_templates": [_ix("workout_id", unique=True), _ix("owner_id", "updated_at"), _ix("visibility", "sport")],
    "exercises": [_ix("exercise_id", unique=True), _ix("slug", unique=True), _ix("category", "difficulty"), _ix("is_active", "visibility")],
    "conversations": [_ix("athlete_id", "updated_at")],
    "knowledge_documents": [_ix("sport_id", "checksum", unique=True)],
    "progress_records": [_ix("athlete_id", "recorded_at")],
    "coach_feedback": [_ix("assessment_id")],
    "model_usage": [_ix("provider", "created_at"), _ix("athlete_id", "created_at"), _ix("request_id", unique=True)],
    "ingestions": [_ix("status", "next_retry_at", "uploaded_at"), _ix("status", "lease_expires_at"), _ix("job_id", unique=True)],
    "prompt_versions": [_ix("name", "version", unique=True)],
}

async def ensure_indexes(db) -> None:
    for name, indexes in COLLECTIONS.items():
        for keys, unique in indexes:
            await db[name].create_index(keys, unique=unique)
