# Setup

Needs Python 3.12, Node 22, MongoDB 7. ChromaDB 1.0 is optional. All commands start at the project root.

## Backend
Linux/macOS:

    cd backend
    python3 -m venv .venv && source .venv/bin/activate
    pip install -r requirements.txt
    cp .env.example .env
    python -m scripts.setup_model      # optional: pose model, needed for squat analysis
    uvicorn app.main:app --reload

Windows PowerShell:

    cd backend
    py -3.12 -m venv .venv; .\.venv\Scripts\Activate.ps1
    pip install -r requirements.txt
    Copy-Item .env.example .env
    python -m scripts.setup_model
    uvicorn app.main:app --reload

## Frontend
In a second terminal: `cd frontend`, `npm ci`, `npm run dev`. Open http://localhost:5173.

## MongoDB
Install MongoDB Community locally, or:

    docker run -d --name athletix-mongo -p 27017:27017 -v athletix_mongo:/data/db mongo:7

## ChromaDB (connectivity only; no features use it yet)

    docker run -d --name athletix-chroma -p 8001:8000 chromadb/chroma:1.0.0

Without either service `/health` reports `degraded`. Without MongoDB, chat and history return 503.

## Environment
Edit `backend/.env` (never commit it). Variables are listed in `backend/.env.example`.
`RETENTION_DAYS`, `POSE_MODEL_PATH` and the `SQUAT_*` thresholds are read from the shell environment, not from `.env`.
Restart the backend after any change.

## Providers
- Gemini: key from Google AI Studio; set `GEMINI_API_KEY`, `GEMINI_MODEL`.
- Groq: key from the Groq console; set `GROQ_API_KEY`, `GROQ_MODEL`.
- Ollama: install, `ollama pull <model>`, set `OLLAMA_MODEL` (use the name shown by `ollama list`).

Order: `AI_PRIMARY_PROVIDER`, then `AI_FALLBACK_PROVIDERS`. Model names are passed through as written.
Check each provider's current quotas and terms; this project needs no paid API.

## Docker

    docker compose config --quiet
    docker compose up --build -d
    docker compose ps
    curl http://localhost:8000/health

Needs Docker Compose 2.24+. PowerShell: use `curl.exe`. MongoDB and ChromaDB ports are not published.
Inside Docker the backend reaches Ollama at `host.docker.internal:11434` (override with the shell variable
`OLLAMA_DOCKER_URL`). On Linux, start Ollama with `OLLAMA_HOST=0.0.0.0 ollama serve`, and firewall that port.

## Tests (mocked; no real model calls)

    cd backend && python -m pytest -rs

Database tests skip unless MongoDB answers on `MONGO_URI`; they use throwaway databases.
`TEST_PHOTO` (with the pose model) and `MONGO_TEST_URI` enable the real-inference and database tests.

Browser tests (API mocked), with `npm run dev` running:

    cd frontend
    npm install --no-save playwright@1
    npx playwright install chromium
    node --test tests/ui.test.mjs tests/lab.test.mjs tests/stage36.test.mjs tests/markdown.test.mjs

Set `CHROME_PATH` to use an installed Chrome instead of the Playwright download.

Type check and build: `npm run build`.

## Real-provider smoke test (uses quota)

    cd backend
    python -m scripts.smoke_providers

For each configured provider: health check, one generation, schema validation, model and token counts.
Exit code 0 only if all pass (`echo $?`, PowerShell `$LASTEXITCODE`). Unconfigured providers print SKIP.

## Persistence across restart
With MongoDB and the backend running: `python -m scripts.verify_persistence write`, restart the backend,
then `python -m scripts.verify_persistence check`.

## End-to-end demonstration
1. Start MongoDB, the backend and the frontend; run the smoke test.
2. Open AI Coach, choose a sport, send a message.
3. Confirm the reply shows a real provider and model, and the conversation appears on the left.
4. Restart the backend, reload the page, reopen the conversation.
5. Open Usage Analytics: the request is listed and provider status shown.
6. If the pose model is installed: Performance Lab, New Assessment, upload a squat photo, "Explain with AI".

## Troubleshooting
- `authentication_failed`: check the key. `model_unavailable`: check the exact model name.
- `rate_limited`: wait or use a fallback. `provider_unavailable` for Ollama: start `ollama serve`.
- `timeout` on local models: raise `AI_TIMEOUT_SECONDS`.
- `invalid_response`: bad JSON, an unmeasured angle, or output rejected by the safety checks.
- HTTP 503 from chat: all providers failed, or "Database unavailable". HTTP 429: wait a minute.
