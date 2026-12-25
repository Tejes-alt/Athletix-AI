# API Design

Interactive OpenAPI schema is served at `/docs` when the backend runs.

## Health
- `GET /health/live` — Liveness probe (`200`, `status: "healthy"`, `version`).
- `GET /health/ready` — Readiness probe (`200` when MongoDB and ChromaDB respond, `503` otherwise).
- `GET /health` — Full dependency health (`overall`: `healthy` | `degraded` | `unavailable`, `services`, `dependencies` including Ollama embedding readiness, `llm_providers_configured`, and `knowledge_base` worker status + queue counts). Never exposes credentials or connection URIs.

## Core & Performance Lab
- `GET /api/v1/sports`, `GET /api/v1/athletes/me`
- `POST /api/v1/analysis/upload`, `POST /api/v1/analysis/squat`
- `GET /api/v1/analysis/history`, `GET|DELETE /api/v1/analysis/{id}`
- `GET /api/v1/analysis/compare?a&b`

## AI Coach
- `POST /api/v1/coach/chat` — Accepts `message`, `sport`, optional `conversation_id`, and either `assessment_id` or `compare_ids` (two distinct IDs). Returns validated `EvidenceFeedback` (`evidence_status`, `scientific_evidence`, `general_guidance`, `limitations`, `sources`).
- `POST /api/v1/coach/explain/{assessment_id}` — Logs usage with `category="explain"`.
- `GET /api/v1/coach/conversations?limit&skip`, `GET|DELETE /api/v1/coach/conversations/{id}`
- `GET /api/v1/coach/providers`

## Usage Analytics
- `GET /api/v1/usage?provider&model&status&start&end&limit&skip` — Paginated request log with `request_id`, `category`, `retry_count`, `duration_ms`, and token counts (null when unreported).
- `GET /api/v1/usage/summary?provider&model&status&start&end&tz` — Aggregated counts, `success_rate`, `retries`, `average_ms`, `min_ms`, `max_ms`, token totals, `by_day`, `by_provider`, `by_model`, and `failures`.
- `GET /api/v1/usage/assessments?start&end&tz&technique` — Athlete-scoped assessment analytics.

## Knowledge Base (Admin Auth: `X-Admin-Token` or `Authorization: Bearer <token>`)
- `POST /api/v1/knowledge` — Validates upload (PDF, TXT, DOCX, MD, HTML), persists original file, creates durable queued job, and returns **`202 Accepted`** immediately with `job_id`, `doc`, and `status: "queued"` (or `200` with `status: "duplicate"`).
- `GET /api/v1/knowledge?q&status&sport&topic&source_type&author&limit&skip` — Lists documents. Returns a plain array when `limit` is omitted, or `{items, total, limit, skip}` when paginated.
- `GET /api/v1/knowledge/{doc}` — Document details plus version history.
- `PATCH /api/v1/knowledge/{doc}` — Validated metadata edit across all chunks of the document in ChromaDB.
- `PATCH /api/v1/knowledge/{doc}/review` — Approve or reject (`reviewer` required). Approval returns `409` unless ingestion is `completed`.
- `DELETE /api/v1/knowledge/{doc}` — Blocked (`409`) while `processing`. Deletes vectors, restores superseded version if approved, and removes the MongoDB ingestion record.
- `GET /api/v1/knowledge/ingestions` — Lists ingestion jobs (raw bytes omitted).
- `GET /api/v1/knowledge/ingestions/{identifier}` — Job status by `job_id` or `doc`.
- `POST /api/v1/knowledge/ingestions/{doc}/retry` — Atomically requeues a failed job within retry limits (`409` if ineligible).
