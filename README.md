# ATHLETIX AI — Stage 1 Foundation

AI-powered athlete performance, sports biomechanics, and evidence-aware coaching platform.

## Architecture & Stack
- **Backend**: Python 3.11+, FastAPI, Pydantic v2, PyMongo (Async), ChromaDB, MediaPipe, `pypdf`, `python-docx`
- **Frontend**: React 18, TypeScript, Vite, Tailwind CSS
- **Databases**: MongoDB (durable job queue, assessments, conversations, analytics) & ChromaDB (per-model vector collections)
- **Embeddings**: Ollama (`nomic-embed-text`) with SQLite SHA-256 embedding cache
- **AI Providers**: Gemini, Groq, Ollama with automatic fallback, timeouts, retries, and structured output validation
- **Deployment**: Docker Compose (`frontend`, `backend`, `mongo`, `chroma`)

## Stage 1 Capabilities
- **Performance Lab**: Squat photo analysis via MediaPipe pose landmarks, joint angle calculation, image quality checks, assessment history, deletion, and deterministic comparison.
- **Knowledge Base**: PDF, TXT, DOCX (including tables), Markdown, and HTML ingestion with magic-byte/MIME validation, path-traversal sanitization, SHA-256 deduplication, metadata validation (DOI/URL), version history, metadata editing, server-side search/filter/pagination, approval/rejection workflow, and superseded-version restoration.
- **Persistent Background Ingestion Worker**: Durable MongoDB-backed job queue (`queued`, `processing`, `completed`, `failed`, `duplicate`). `POST /api/v1/knowledge` validates, persists, and returns `202 Accepted` immediately with a `job_id`. Async worker uses atomic claiming, worker IDs, lease expiration, fencing tokens, heartbeats, exponential backoff retries, startup recovery, graceful shutdown, and partial vector cleanup.
- **Scientific RAG & Evidence Engine**: Approved-only retrieval from ChromaDB, duplicate-passage suppression, strict citation ID validation, truncated DOI/URL rejection, and explicit separation of cited claims, general coaching guidance, and limitations.
- **Usage Analytics**: Real persisted `model_usage` records with unique `request_id`, `category`, `retry_count`, `success_rate`, latency statistics (`average_ms`, `min_ms`, `max_ms`), date/provider/model/status filtering, and pagination. Never fabricates missing token counts or costs.
- **System & Dependency Health**: `/health/live`, `/health/ready`, and `/health` reporting `healthy`/`degraded`/`unavailable` for MongoDB, ChromaDB, Ollama embeddings, AI providers, and the KB ingestion worker & queue.

## Local Setup
1. Copy `backend/.env.example` to `backend/.env` and set placeholders (including a strong `KB_ADMIN_TOKEN` >= 24 chars outside development).
2. Backend:
   ```bash
   cd backend
   pip install -r requirements.txt
   uvicorn app.main:app --reload
   ```
3. Frontend:
   ```bash
   cd frontend
   npm ci
   npm run dev
   ```
4. Docker Compose:
   ```bash
   docker compose up --build
   ```

## Testing
- Backend: `cd backend && pytest` (191 passed, 45 skipped requiring live MongoDB/ChromaDB/Ollama/MediaPipe/provider keys in offline sandbox).
- Frontend unit tests: `cd frontend && npm test` (3/3 passed). Playwright browser tests require Playwright binaries.
- Frontend production build: `cd frontend && npm run build` (TypeScript + Vite build passing).

## Stage 2 Capabilities — Authentication & Athlete Management
- **Authentication**: Registration (Argon2id hashing, email normalization, password strength, terms acceptance), login with progressive temporary lockout, short-lived JWT access tokens, HttpOnly `SameSite` refresh cookies with rotation & reuse detection (revoking entire session family on reuse), CSRF double-submit verification, email verification, password reset & change (revoking sessions), and security audit events.
- **RBAC**: `athlete`, `coach`, and `admin` roles with backend-enforced dependencies (`require_user`, `require_roles`), preventing privilege escalation, self-role change, and self-suspension.
- **Athlete Profiles & Measurements**: Persistent profiles, dynamic completion percentage & missing-field identification, metric/imperial measurement history (canonical metric storage + BMI with non-diagnostic disclaimer), training preferences, privacy consent, machine-readable export (`/api/v1/account/export`), and safe account deletion (`/api/v1/account`).
- **Coach-Athlete Relationships**: Expiring invitations, accept/reject/revoke lifecycle, duplicate active prevention, authorized assigned-athlete dashboard, and strict AI Coach context isolation.
- **Frontend Pages**: `/login`, `/register`, `/verify-email`, `/forgot-password`, `/reset-password`, `/profile`, `/coach-dashboard`, `/admin`.
- **Test Status**: 216 backend tests passed, 45 skipped (live external services), 3/3 frontend unit tests passed, production build passing.

## Stage 3: Training Arena
Stage 3 (`v3.0.0`) adds the Exercise Library, Workout Builder, Intelligent Training Plans (with periodization and AI + deterministic fallback), Active Session Execution (set tracking, rest timer, idempotency), Deterministic Adaptive Engine (human-in-the-loop approval), Training Analytics & Personal Records, and Consent-Gated Coach Training Management.

See `docs/STAGE3_TRAINING_ARENA.md` for architecture, API endpoints, configurable thresholds, and collection ownership audit. See `docs/STAGE3_TEST_RESULTS.md` for verified release test results.

### Exact Verification Commands
```bash
# Backend tests (isolated in-memory + live DB tests when MongoDB/ChromaDB are running)
cd backend && python3 -m pytest tests/test_stage3_training.py -v
cd backend && python3 -m pytest -q

# Frontend install, build, and unit tests
cd frontend && npm ci && npm run build && npm test && node --test tests/training.test.mjs

# Browser E2E tests (requires Node.js 20+, MongoDB, and running backend/frontend)
cd frontend && npm run test:ui && npm run test:e2e

# Full stack via Docker Compose
docker compose up --build -d
```

## Stage 4: Athlete Evolution & Digital Twin
Stage 4 (`v4.0.0`) adds versioned Digital Twin profiles, performance baselines, explainable intelligence (progression/plateau/regression), statistical forecasting with 95% confidence intervals, goal intelligence, self-reported recovery & transparent readiness scoring, biomechanics evolution, grounded AI insights, downloadable PDF/JSON reports, milestones, notifications, and consent-gated coach performance intelligence.

See `docs/STAGE4_EVOLUTION.md` for architecture, database collections, API endpoints, and verified test results.

## Stage 5: Advanced Biomechanics, Video Analysis & Multi-Sport Intelligence
Stage 5 (`v5.0.0`) extends ATHLETIX AI with real OpenCV video validation & quality checks, secure non-public video storage, reusable joint-angle & rep-segmentation biomechanics engine, 5 exercise analyzers (`squat`, `deadlift`, `push_up`, `lunge`, `shoulder_press`), 5 sport profiles (`gym_strength`, `football`, `basketball`, `cricket`, `athletics`), compatibility-checked comparisons, grounded AI Biomechanics Coach, Digital Twin integration, and consent-gated coach technique notes.

See `docs/STAGE5_BIOMECHANICS.md` for architecture, endpoints, limitations, and verified test results.

## Stage 6: Research Lab, Scientific Experimentation & Performance Discovery
Stage 6 (`v6.0.0`) completes the full research workspace: projects, hypotheses (linked-analysis guard), experiments with preregistered protocol freeze & auditable deviations, cohorts & pseudonymous participants, safe CSV dataset import with data-quality scoring, deterministic NumPy/SciPy/pandas statistical engine (with assumption checks, multiple-comparison corrections, and power analysis), grounded AI Research Assistant, collaboration RBAC, and downloadable PDF/JSON reports.

See `docs/STAGE6_RESEARCH_LAB.md` for architecture, endpoints, and verified test results.

## Stage 7: Production Readiness, Hardening & Deployment
Stage 7 (`v7.0.0`) adds `X-Request-ID` correlation middleware, `Permissions-Policy` and production HSTS headers, `docker-compose.prod.yml` (isolated internal network, resource limits, persistent volumes, dedicated `video-worker`), deployment & backup guides (`docs/DEPLOYMENT.md`, `docs/BACKUP_AND_RECOVERY.md`), and `docs/PRODUCTION_READINESS_REPORT.md`.
