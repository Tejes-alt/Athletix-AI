"""MongoDB repository and indexes for Stage 6 Research Lab."""
from app.repositories import auth_repository


def db():
    return auth_repository.db()


async def ensure_research_indexes(database=None) -> None:
    d = database if database is not None else db()
    await d.research_projects.create_index("project_id", unique=True)
    await d.research_projects.create_index([("owner_id", 1), ("status", 1), ("created_at", -1)])
    await d.research_hypotheses.create_index("hypothesis_id", unique=True)
    await d.research_hypotheses.create_index([("project_id", 1), ("status", 1)])
    await d.research_experiments.create_index("experiment_id", unique=True)
    await d.research_experiments.create_index([("project_id", 1), ("status", 1)])
    await d.research_protocols.create_index([("experiment_id", 1), ("version_number", 1)], unique=True)
    await d.research_cohorts.create_index("cohort_id", unique=True)
    await d.research_participants.create_index("participant_id", unique=True)
    await d.research_participants.create_index([("project_id", 1), ("pseudonym_id", 1)], unique=True)
    await d.research_datasets.create_index("dataset_id", unique=True)
    await d.research_datasets.create_index([("project_id", 1), ("created_at", -1)])
    await d.research_analyses.create_index("analysis_id", unique=True)
    await d.research_analyses.create_index([("project_id", 1), ("created_at", -1)])
    await d.research_findings.create_index("finding_id", unique=True)
    await d.research_findings.create_index([("project_id", 1), ("status", 1)])
    await d.research_collaborators.create_index([("project_id", 1), ("user_id", 1)], unique=True)
    await d.research_reports.create_index("report_id", unique=True)
    await d.research_reports.create_index([("project_id", 1), ("created_at", -1)])
    await d.research_activity.create_index([("project_id", 1), ("created_at", -1)])
    await d.research_assistant_conversations.create_index([("project_id", 1), ("created_at", -1)])
