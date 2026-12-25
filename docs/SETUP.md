# Setup & Deployment

Requires Python 3.11+ (3.12 in Docker), Node 18+ (22 in Docker), MongoDB 7, ChromaDB 1.0, and optionally Ollama with `nomic-embed-text`.

## Backend (Local)
```bash
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -m scripts.setup_model   # optional: MediaPipe pose model for squat analysis
uvicorn app.main:app --reload
```

## Frontend (Local)
```bash
cd frontend
npm ci
npm run dev   # http://localhost:5173
```

## Docker Compose
```bash
cp backend/.env.example backend/.env   # set KB_ADMIN_TOKEN (>= 24 chars in production) and provider keys
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl http://localhost:8000/health
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```
Nginx proxies `/api/`, `/health`, and `/health/` to the backend and allows uploads up to 12 MB (`client_max_body_size 12m`).

## Ollama Embeddings
```bash
ollama pull nomic-embed-text
```
Inside Docker on Linux, start Ollama with `OLLAMA_HOST=0.0.0.0 ollama serve` (or override `OLLAMA_DOCKER_URL`).

## Environment Variables
All variables are documented with placeholders in `backend/.env.example`, including:
- `APP_ENV`, `APP_VERSION`, `CORS_ORIGINS`
- `MONGO_URI`, `MONGO_DB`, `CHROMA_URL`
- `KB_ADMIN_TOKEN` (required for `/api/v1/knowledge`; >= 24 chars when `APP_ENV != development`)
- `ENABLE_INGESTION_WORKER`, `INGESTION_POLL_INTERVAL_SECONDS`, `INGESTION_LEASE_SECONDS`, `INGESTION_HEARTBEAT_SECONDS`, `INGESTION_MAX_RETRIES`, `INGESTION_RETRY_BASE_SECONDS`, `INGESTION_MAX_FILE_BYTES`
- `GEMINI_API_KEY`, `GEMINI_MODEL`, `GROQ_API_KEY`, `GROQ_MODEL`, `OLLAMA_BASE_URL`, `OLLAMA_MODEL`
- `EMBEDDING_MODEL`, `EMBEDDING_CACHE_PATH`, `RETRIEVAL_COUNT`, `RETRIEVAL_MAX_DISTANCE`, `CHUNK_SIZE`, `CHUNK_OVERLAP`

## Testing
```bash
# Backend (178 passed, 45 skipped without live external services)
cd backend && python3 -m pytest -rs

# Frontend unit test
cd frontend && node --test tests/markdown.test.mjs

# Frontend Playwright browser tests (optional; requires playwright + chromium)
cd frontend && npm install --no-save playwright@1 && npx playwright install chromium
node --test tests/ui.test.mjs tests/lab.test.mjs tests/stage36.test.mjs tests/knowledge.test.mjs

# Frontend TypeScript check + production build
cd frontend && npm run build
```

## Troubleshooting
- `/health/ready` returns `503`: verify MongoDB and ChromaDB are reachable.
- `/health` reports `degraded` with `embedding_ready: false`: run `ollama serve` and `ollama pull nomic-embed-text`.
- `403` on `/api/v1/knowledge`: pass `X-Admin-Token` or `Authorization: Bearer <token>`.
- `503` on `/api/v1/knowledge` outside development: set `KB_ADMIN_TOKEN` to at least 24 characters.
- `409` on approve or delete: wait for ingestion job to complete before approving, or finish processing before deleting.
