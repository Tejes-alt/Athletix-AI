# Stage 3.4 release report (24 December 2026)

**Status: not fully verified.** The build machine had no network, Python web packages, MongoDB, ChromaDB, Docker or Ollama,
and no provider keys. Do the "Still to run" list before treating Stage 3 as closed.

## Bugs fixed
- "number" and "pop up" triggered urgent warnings; "I have no chest pain" did too.
- "I cannot breathe" triggered no warning. "My knee feels funny" triggered none.
- Prevention questions triggered symptom or risky warnings.
- Model output advising e.g. training through pain was not rejected.
- Docker: the backend could not reach Ollama on the host.
- Usage pagination had no tie-breaker for equal timestamps.
- UI: no empty states for Coach; no provider loading state; reversed date range showed a bare HTTP error;
  end-date filter could be an hour off across a clock change.

## Files created
`backend/tests/`: test_health_checks.py, test_safety.py, test_api_filters.py, test_injection.py, test_smoke_script.py.
`backend/scripts/verify_persistence.py`, `backend/.dockerignore`, `frontend/tests/ui.test.mjs`, this report.

## Files modified
`backend/app/safety/guard.py`, `services/coach_service.py`, `services/explain_service.py`, `repositories/usage_repository.py`,
`scripts/smoke_providers.py`, `frontend/src/pages/Coach.tsx`, `Usage.tsx`, `docker-compose.yml`,
`.github/workflows/ci.yml` (adds MongoDB), `.gitignore`, `README.md`, the files in `docs/`.

## Tests executed
| Suite | Result | How |
|---|---|---|
| test_safety.py | 41 passed, 0 failed | minimal stand-in runner, not pytest; real module |
| test_health_checks.py | 20 passed, 0 failed | same runner, with `httpx` and settings stubbed |
| frontend/tests/ui.test.mjs | 9 passed, 0 failed | Chromium; global React 19 and esbuild, router and icons stubbed, no CSS |
| All Python files | parse without syntax errors | |
| pytest suite, including all older tests | **not run** | packages unavailable |
| test_api_filters.py, test_injection.py, test_smoke_script.py | **not run** | packages unavailable |
| `npm run build` (type check, Vite) | **not run** | packages unavailable |

## Verification
- Real MongoDB (including restart persistence): **not verified**.
- ChromaDB: **not verified**. By reading the code, the app only calls its heartbeat; there is no RAG.
- Real Gemini, Groq, Ollama: **not verified**. Adapters were reviewed by reading only; no defect found, identifiers unchanged.
- Docker: **not verified**.
- Browser end-to-end with a real backend and model: **not verified**.

## Known limitations
See README. Also: Gemini output token counts come from `candidates_token_count`, which may leave out thinking tokens.
The dangerous-advice filter may reject some safe wording; the request then retries or falls back.

## Still to run
From the project root, following docs/SETUP.md:

    cd backend && pip install -r requirements.txt && python -m pytest -rs     # MongoDB running
    python -m scripts.smoke_providers
    python -m scripts.verify_persistence write    # restart the backend, then: ... check
    cd ../frontend && npm ci && npm run build
    cd .. && docker compose up --build -d && docker compose ps

Then the demonstration in docs/SETUP.md.
