"""MongoDB repository and indexes for Stage 5 Video Analysis & Multi-Sport Biomechanics."""
from app.repositories import auth_repository


def db():
    return auth_repository.db()


async def ensure_biomechanics_indexes(database=None) -> None:
    d = database if database is not None else db()
    await d.video_assets.create_index("asset_id", unique=True)
    await d.video_assets.create_index([("athlete_id", 1), ("created_at", -1)])
    await d.video_processing_jobs.create_index("job_id", unique=True)
    await d.video_processing_jobs.create_index([("athlete_id", 1), ("status", 1), ("created_at", -1)])
    await d.video_processing_jobs.create_index([("status", 1), ("lease_expires_at", 1), ("created_at", 1)])
    await d.video_processing_jobs.create_index(
        [("athlete_id", 1), ("idempotency_key", 1)],
        unique=True,
        partialFilterExpression={"idempotency_key": {"$type": "string"}},
    )
    await d.video_assessments.create_index("assessment_id", unique=True)
    await d.video_assessments.create_index([("athlete_id", 1), ("exercise", 1), ("created_at", -1)])
    await d.pose_landmark_sequences.create_index("assessment_id", unique=True)
    await d.biomechanics_observations.create_index("observation_id", unique=True)
    await d.biomechanics_observations.create_index([("assessment_id", 1), ("timestamp_s", 1)])
    await d.assessment_comparisons.create_index("comparison_id", unique=True)
    await d.assessment_comparisons.create_index([("athlete_id", 1), ("created_at", -1)])
    await d.coach_technique_notes.create_index("note_id", unique=True)
    await d.coach_technique_notes.create_index([("athlete_id", 1), ("coach_id", 1), ("created_at", -1)])
