# ATHLETIX AI — Final Production Deployment & Known Limitations

Date: 2026-12-25

## Verified Architecture
- `frontend` (Nginx, ports `80`/`443`, `public` + `internal` networks)
- `backend` (FastAPI, non-root `athletix`, `internal` network only, `COOKIE_SECURE=true`)
- `video-worker` (independent async worker, monotonic `claim_generation` fencing, `internal` network)
- `mongo` (MongoDB 7, authenticated, persistent `mongo_data`)
- `chroma` (ChromaDB 1.0, persistent `chroma_data`, `internal` network)
- External/managed Ollama endpoint (`OLLAMA_BASE_URL` required)

## Final Acceptance Matrix

| Check | Status | Evidence / Reason |
|---|---|---|
| Stage 1–7 backend compile (`compileall -q app tests`) | **PASS** | Exit 0 |
| Stage 1–7 backend pytest suite (live ChromaDB 1.5.9) | **PASS** | `242 passed, 0 failed, 51 skipped` (`48.11s`, prior run; 51 skipped require live MongoDB/Ollama) |
| Frontend unit tests (`npm test` + `training.test.mjs`) | **PASS** | `5/5 passed` |
| Frontend production build (`tsc --noEmit && vite build`) | **PASS** | `1786 modules, 4.24s` |
| Backend Dockerfile non-root hardening | **PASS** | `USER athletix` (UID 10001) configured |
| Production Compose MongoDB auth, `COOKIE_SECURE=true`, `OLLAMA_BASE_URL` | **PASS** | Updated in `docker-compose.prod.yml` |
| Encrypted off-site backup & recovery runbook | **PASS** | Updated in `docs/BACKUP_AND_RECOVERY.md` |
| Docker Compose build, startup & live backup restore | **BLOCKED** | Docker daemon and `mongod` not installed in this sandbox |
| Playwright Chromium E2E | **BLOCKED** | Sandbox runs Node `v18.20.4`; Playwright requires Node.js 20+ |
| Real MediaPipe human squat video validation | **BLOCKED** | `mediapipe`, verified `.task` model file, and licensed human squat MP4 unavailable in sandbox |
| Upstream Google MediaPipe SHA-256 confirmation | **PARTIAL** | Checksum enforced in `detector.py`; upstream hash confirmation pending |

## Known Limitations (External Host Required)
1. Run `docker compose -f docker-compose.prod.yml up --build -d` and execute an actual `mongodump`/`mongorestore` test on a Docker host.
2. Run `cd frontend && npx playwright install --with-deps chromium && npm run test:ui && npm run test:e2e` on a Node 20+ host with live MongoDB/ChromaDB.
3. Install `mediapipe` + verified `pose_landmarker_full.task` model and execute end-to-end tests with legally licensed human squat MP4 footage.
