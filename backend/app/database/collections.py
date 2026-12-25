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
    "training_plans": [_ix("athlete_id", "created_at")],
    "training_sessions": [_ix("plan_id", "scheduled_at")],
    "exercises": [_ix("slug", unique=True)],
    "conversations": [_ix("athlete_id", "updated_at")],
    "knowledge_documents": [_ix("sport_id", "checksum", unique=True)],
    "progress_records": [_ix("athlete_id", "recorded_at")],
    "coach_feedback": [_ix("assessment_id")],
    "model_usage": [_ix("provider", "created_at")],
    "prompt_versions": [_ix("name", "version", unique=True)],
}

async def ensure_indexes(db) -> None:
    for name, indexes in COLLECTIONS.items():
        for keys, unique in indexes:
            await db[name].create_index(keys, unique=unique)
