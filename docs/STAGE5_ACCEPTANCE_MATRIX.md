# ATHLETIX AI — Stage 5 Acceptance Matrix

| Requirement | Status | Evidence / Reason |
|---|---|---|
| Async persistent video-processing worker (`queued`/`claimed`/`processing`/`retrying`/`completed`/`failed`/`cancellation_requested`/`cancelled`) | **PASS** | `app/services/video_worker.py`, `test_async_worker_lifecycle_cancel_retry_and_honest_failure` |
| Unified MediaPipe Tasks PoseLandmarker detector + SHA-256 verification + multi-person selection | **PASS** | `app/vision/detector.py`, `app/vision/landmark_extractor.py`, no legacy `mp.solutions.pose` duplicate |
| Strict `422` rejection for unsupported exercises (no silent squat fallback) | **PASS** | `analyzers.py` raises `ValueError`; API returns `422` (verified in test) |
| Honest failure (`pose_model_unavailable` / `no_human_pose_detected`) — no fake assessments | **PASS** | Verified in `test_async_worker_lifecycle_cancel_retry_and_honest_failure` |
| Authenticated non-public video streaming (`storage_path` never exposed) | **PASS** | `GET /api/v1/video-analysis/assets/{asset_id}/stream` (200 owner, 403 other user) |
| Job retry & checkpoint cancellation | **PASS** | `POST /jobs/{id}/cancel`, `POST /jobs/{id}/retry` verified in tests |
| Account deletion removes physical video files & DB rows | **PASS** | Verified in `test_async_worker_lifecycle_cancel_retry_and_honest_failure` |
| Digital Twin & Coach consent integration | **PASS** | Existing `access_control.require_coach_athlete_access()` enforced |
| Stage 1–4 regression (with live ChromaDB 1.5.9) | **PASS** | `232 passed, 0 failed, 51 skipped` (51 require live MongoDB/Ollama) |
| Frontend TypeScript + Vite production build | **PASS** | `1785 modules transformed`, zero errors |
| Real MediaPipe execution on legally licensed human squat videos | **BLOCKED** | `mediapipe` package, verified `.task` model file, and human squat videos not present in sandbox |
| Playwright Chromium E2E against live backend/DB | **BLOCKED** | Sandbox runs Node `v18.20.4`; Playwright requires Node.js 20+ |
| Docker Compose full-stack build & health checks | **BLOCKED** | Docker daemon not installed in sandbox (`docker-compose.yml` updated with `video-worker` and `videos_data`) |
