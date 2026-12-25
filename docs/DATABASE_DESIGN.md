# Database Design

## MongoDB Collections (Active in Stage 1)
- `assessments` — Athlete-scoped squat assessments (TTL via `RETENTION_DAYS`, default 90). Unique sparse index on `assessment_id`; index on `(athlete_id, created_at)`.
- `assessment_images` — Annotated image blobs stored separately from assessment documents (same TTL).
- `conversations` — Athlete-scoped AI Coach threads (capped to last 200 messages each). Unique sparse index on `conversation_id`; index on `(athlete_id, updated_at)`.
- `model_usage` — Per-attempt AI request telemetry (`request_id`, `category`, `provider`, `model`, `status`, `input_tokens`, `output_tokens`, `duration_ms`, `fallback`, `retry_count`, `created_at`). Unique sparse index on `request_id`; index on `(athlete_id, created_at)`.
- `ingestions` — Durable Knowledge Base job store. Keyed by `_id = sha256(raw)[:24]`, with unique sparse `job_id`, `checksum`, `filename`, `raw`, `meta`, `replaces`, `status` (`queued` | `processing` | `completed` | `failed` | `duplicate`), `stage`, `progress` (0–100), `chunks`, `total_chunks`, `processed_chunks`, `retries`, `max_retries`, `worker_id`, `lease_token`, `lease_expires_at`, `next_retry_at`, `error_category`, `error_message`, `embedding_model`, `duration_ms`, and lifecycle timestamps. Indexed on `(status, next_retry_at, uploaded_at)`, `(status, lease_expires_at)`, and `job_id`.

API keys and secrets are never stored in MongoDB.

## ChromaDB (Active in Stage 1)
- One cosine-space collection per embedding model: `kb_<sha256(embedding_model)[:12]>`, so vectors from different models never mix.
- Deterministic chunk IDs: `<doc>:<chunk_index>` written via `upsert` for idempotency on retry/recovery.
- Chunk metadata tracks `doc`, `root`, `replaces`, `version`, `checksum`, `page`, `verified`, `review_status` (`pending` | `approved` | `rejected` | `superseded`), `reviewer`, `reviewed_at`, `uploaded_at`, `added`, plus source bibliographic fields.

## SQLite Embedding Cache
- Local file at `EMBEDDING_CACHE_PATH` caching embeddings keyed by `sha256(embedding_model + "\0" + text)`. A broken cache only forces re-embedding.

## Planned Collections
`app/database/collections.py` also defines planned collections for future stages (`users`, `athlete_profiles`, `sports`, `techniques`, `comparisons`, `training_plans`, `training_sessions`, `exercises`, `knowledge_documents`, `progress_records`, `coach_feedback`, `prompt_versions`).
