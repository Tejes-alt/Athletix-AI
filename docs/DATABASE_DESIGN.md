# Database

Used today: `conversations` (last 200 messages each), `model_usage`, `assessments`, `assessment_images`.
Every query is scoped by `athlete_id`. API keys are never stored. Assessments and images expire (`RETENTION_DAYS`, default 90);
conversations and usage rows do not. Indexes are created by the repositories on first write or read.
`app/database/collections.py` also lists planned collections; `ensure_indexes` is not run at startup.
