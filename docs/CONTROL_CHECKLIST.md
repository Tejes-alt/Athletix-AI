# Stage 1 Release & Control Checklist

## Knowledge Base & Persistent Ingestion
- [x] PDF, TXT, DOCX (paragraphs + tables), Markdown, HTML ingestion
- [x] Secure upload validation (size, extension, empty, binary check, PDF/DOCX magic bytes, MIME match, path traversal sanitization)
- [x] Metadata validation (required fields, lengths, URL scheme, strict DOI regex)
- [x] Durable MongoDB job store (`queued`, `processing`, `completed`, `failed`, `duplicate`)
- [x] `POST /api/v1/knowledge` returns `202 Accepted` immediately with `job_id`
- [x] Atomic worker claiming, unique `lease_token` fencing, heartbeats, expired lease recovery
- [x] Transient vs permanent error classification, exponential backoff retries, max retry limit
- [x] Startup recovery & graceful shutdown via FastAPI `lifespan`
- [x] Idempotent vector indexing (`upsert`) & partial vector cleanup on failure
- [x] Document detail endpoint, metadata editing (`PATCH /{doc}`), server-side search/filter/pagination
- [x] Frontend active-job polling (auto-stops when idle), real progress bar, retry button, pagination, metadata editing

## Integrity Regression Verification
- [x] Approval blocked (`409`) unless ingestion status is `completed`
- [x] Deletion removes ingestion record from MongoDB and deletes vectors from ChromaDB
- [x] Superseded version restored on deletion or rejection of approved version
- [x] Truncated DOI values (e.g. `10.1234/squat`, `10.1234/`) rejected

## RAG, Evidence, Coach, Analytics & Health
- [x] Approved-only ChromaDB retrieval with duplicate suppression
- [x] Separate display of `scientific_evidence` claims and `general_guidance`
- [x] Analytics tracks `request_id`, `category`, `retry_count`, `success_rate`, `min_ms`/`max_ms`/`average_ms`
- [x] `/health/live`, `/health/ready`, and `/health` with `healthy`/`degraded`/`unavailable` statuses
- [x] Security headers (`X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy`) and restricted CORS
- [x] Admin auth accepts `X-Admin-Token` or `Authorization: Bearer`, enforces >= 24 chars outside development
- [x] No exposed secrets, no TODO/FIXME markers in `backend/app` or `frontend/src`

## External Service Verification Status
- [ ] Live MongoDB integration tests (45 skipped tests include live MongoDB/ChromaDB/Ollama/API key/Playwright tests)
- [ ] Live ChromaDB container integration
- [ ] Live Ollama / `nomic-embed-text` embedding generation
- [ ] Live Gemini / Groq API generation smoke tests
- [ ] Docker Compose build & runtime (`docker` binary unavailable in sandbox VM)
