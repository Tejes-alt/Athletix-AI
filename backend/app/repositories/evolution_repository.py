"""MongoDB repository and index setup for Stage 4 Athlete Evolution & Digital Twin."""
from app.repositories import auth_repository


def db():
    return auth_repository.db()


async def ensure_evolution_indexes(database=None) -> None:
    d = database if database is not None else db()
    await d.digital_twins.create_index("athlete_id", unique=True)
    await d.digital_twin_snapshots.create_index("snapshot_id", unique=True)
    await d.digital_twin_snapshots.create_index([("athlete_id", 1), ("version_number", 1)], unique=True)
    await d.digital_twin_events.create_index("event_id", unique=True)
    await d.digital_twin_events.create_index([("athlete_id", 1), ("created_at", -1)])
    await d.athlete_baselines.create_index(
        [("athlete_id", 1), ("category", 1), ("metric_name", 1), ("baseline_type", 1)], unique=True
    )
    await d.performance_insights.create_index("insight_id", unique=True)
    await d.performance_insights.create_index([("athlete_id", 1), ("created_at", -1)])
    await d.performance_forecasts.create_index("forecast_id", unique=True)
    await d.performance_forecasts.create_index([("athlete_id", 1), ("metric_name", 1), ("created_at", -1)])
    await d.athlete_goals.create_index("goal_id", unique=True)
    await d.athlete_goals.create_index([("athlete_id", 1), ("status", 1), ("target_date", 1)])
    await d.recovery_observations.create_index("observation_id", unique=True)
    await d.recovery_observations.create_index([("athlete_id", 1), ("observed_at", -1)])
    await d.athlete_milestones.create_index([("athlete_id", 1), ("milestone_key", 1)], unique=True)
    await d.athlete_reports.create_index("report_id", unique=True)
    await d.athlete_reports.create_index([("athlete_id", 1), ("created_at", -1)])
    await d.athlete_notifications.create_index("notification_id", unique=True)
    await d.athlete_notifications.create_index([("athlete_id", 1), ("read", 1), ("created_at", -1)])
    await d.coach_development_notes.create_index("note_id", unique=True)
    await d.coach_development_notes.create_index([("athlete_id", 1), ("coach_id", 1), ("created_at", -1)])
