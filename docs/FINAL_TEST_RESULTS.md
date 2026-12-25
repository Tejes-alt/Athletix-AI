# ATHLETIX AI — Final Test Results

All counts below are from actual executed commands in this environment.

## Backend Verification
- **Bytecode compile**: `python3 -m compileall -q app tests` → **PASS** (exit 0)
- **YAML parse check**: `docker-compose.prod.yml` and `.github/workflows/ci.yml` → **PASS** (exit 0)
- **Shell syntax check**: `bash -n scripts/backup.sh scripts/restore.sh infra/mongo/ensure-app-user.sh` → **PASS** (exit 0)
- **Full pytest suite (with live ChromaDB 1.5.9)**:
  `CHROMA_URL=http://127.0.0.1:8001 python3 -m pytest -q --tb=short -rs`
  - **Result**: `252 passed, 0 failed, 51 skipped, 4 warnings in 46.98s` (**PASS**)
  - **New sign-off suite (`tests/test_production_signoff.py`)**: 10/10 **PASS** (health live/ready matrices, app-DB ping, Nginx TLS config, Compose user separation, OpenSSL encrypt/decrypt/tamper rejection, `backup.sh`/`restore.sh` dry-run).
  - **Timing race fixed**: `tests/test_stage2_accepted.py::test_real_deletion_worker_loop_end_to_end_and_lease_renewal` waited for `status == "deleted"` before `run_once()` finished heartbeat teardown and incremented `worker.processed_count`. Updated wait condition to `go_row["status"] == "deleted" and worker.processed_count >= 1` (exact assertion `worker.processed_count == 1` preserved).

### Exact Breakdown of 51 Skipped Tests
- `tests/test_api_filters.py`: 11 skipped (`MongoDB not running`)
- `tests/test_mongo.py`: 2 skipped (`MONGO_TEST_URI not set`)
- `tests/test_real.py`: 2 skipped (`needs TEST_PHOTO and model`, `needs MONGO_TEST_URI`)
- `tests/test_stage2_rc_integration.py`: 6 skipped (`MONGO_TEST_URI not set`)
- `tests/test_stage33.py`: 2 skipped (`MongoDB not running`)
- `tests/test_stage36.py`: 28 skipped (`MongoDB not running`)
- **Total**: 51 skipped (50 require live MongoDB; 1 requires `TEST_PHOTO` + MediaPipe model). Zero silently suppressed failures.

## Frontend Verification
- **Unit tests**: `npm test && node --test tests/training.test.mjs` → **PASS** (5/5: `markdown.test.mjs` 3/3, `training.test.mjs` 2/2)
- **Production build**: `npm run build` (`tsc --noEmit && vite build`) → **PASS** (1,786 modules transformed in 4.05s)
- **Playwright Chromium E2E (`test:ui`, `test:e2e`)**: **BLOCKED** — sandbox Node.js is `v18.20.4`; `@playwright/test@1.63.0` requires Node.js 20+. Configured in `.github/workflows/ci.yml` on Node 22.

## External Stack & ML Verification
- `docker compose -f docker-compose.prod.yml config / up --build`: **BLOCKED** (Docker daemon unavailable in sandbox)
- Live MongoDB least-privilege auth & isolated `mongorestore`: **BLOCKED** (`mongod`/`mongosh` unavailable in sandbox)
- Live Ollama embedding model check: **BLOCKED** (Ollama unavailable in sandbox)
- Unmocked MediaPipe human squat video test: **BLOCKED** (`mediapipe` package, `.task` file, and licensed human squat MP4 unavailable in sandbox)
