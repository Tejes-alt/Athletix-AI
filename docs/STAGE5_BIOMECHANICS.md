# ATHLETIX AI — Stage 5: Advanced Biomechanics, Computer Vision, Video Analysis & Multi-Sport Intelligence

Version: `5.0.0`

## Core Capabilities Implemented
1. **Computer Vision & Video Pipeline (`app/vision/video_pipeline.py`)**:
   - Real OpenCV (`cv2 4.11.0`) video validation (`mp4`, `mov`, `webm`), file-size & duration limits, SHA-256 checksum, resolution checks, Laplacian blur detection, brightness quality checks, and timestamp-preserving bounded frame sampling.
   - Secure non-public storage under `private_videos/` with path-traversal guards (`storage_path` never returned in API responses).
   - Uses MediaPipe Pose when installed; when unavailable, explicitly sets `model_status: "pose_model_unavailable"` and `provenance: "unavailable"` instead of fabricating landmarks or angles.
2. **Reusable Biomechanics Engine (`app/biomechanics/engine.py`)**:
   - Extends `app.vision.angle_calculator.calculate_angle` for shoulder, elbow, hip, knee, ankle, and trunk inclination angles with confidence checks and zero-length vector guards.
   - Hysteresis-based repetition segmentation, eccentric/concentric phase timing, ROM estimation, and tempo consistency scoring.
   - Non-medical movement pattern detection (`limited_rom`, `rep_inconsistency`, `asymmetry_*`).
3. **Exercise-Specific Plugin Analyzers (`app/biomechanics/analyzers.py`)**:
   - `squat`, `deadlift`, `push_up`, `lunge`, `shoulder_press` — each specifying required landmarks, valid camera views, target ROM, confidence thresholds, analyzer version, and limitations.
4. **Multi-Sport Plugin Registry (`app/biomechanics/sports_registry.py`)**:
   - `gym_strength`, `football`, `basketball`, `cricket`, `athletics` — each defining supported movements, recommended camera views, recording guidance, limitations, and analyzer version.
5. **AI Biomechanics Coach (`app/biomechanics/ai_coach.py`)**:
   - Grounded interpretation via `app.genai.model_router.generate` with strict `AIBiomechanicsExplanation` validation (`medical_diagnosis: false`) and deterministic fallback.
6. **Digital Twin Integration & Assessment Comparison**:
   - Completed video assessments trigger idempotent Digital Twin recalculation events (`va:{assessment_id}`).
   - Compatibility-checked comparison flags differing exercises, model versions, or camera views.
7. **Privacy Lifecycle**:
   - All Stage 5 collections (`video_assets`, `video_processing_jobs`, `video_assessments`, `pose_landmark_sequences`, `biomechanics_observations`, `assessment_comparisons`, `coach_technique_notes`) integrated into account export (`export_service.py`) and deletion (`deletion_worker.py`), including safe physical video file removal on disk and coach PII anonymization on surviving technique notes.

## API Endpoints (`/api/v1`)
- Video Analysis: `POST /video-analysis/upload`, `POST /video-analysis/analyze`, `GET /video-analysis/jobs/{job_id}`, `POST /video-analysis/jobs/{job_id}/cancel`, `GET /video-analysis/history`, `GET /video-analysis/{assessment_id}`
- Sport Registry: `GET /biomechanics/sports`, `GET /biomechanics/sports/{sport_id}/movements`, `GET /biomechanics/sports/{sport_id}/recording-guidance`
- Biomechanics: `GET /biomechanics/history`, `GET /biomechanics/{id}`, `GET /biomechanics/{id}/timeline`, `GET /biomechanics/{id}/observations`, `POST /biomechanics/compare`, `GET /biomechanics/comparisons/{id}`, `POST /biomechanics/{id}/explain`, `POST /biomechanics/{id}/recommendations`
- Coach Workspace: `GET /coaches/athletes/{athlete_id}/biomechanics`, `GET /coaches/athletes/{athlete_id}/video-assessments`, `POST /coaches/athletes/{athlete_id}/technique-notes`

## Frontend Routes
- `/video-analysis` — Upload, recording guidance, job status & assessment history
- `/biomechanics` — Movement overview, confidence, limitations & AI explain
- `/biomechanics/compare` — Compatibility-checked assessment comparison
- `/sports` — Multi-sport plugin profiles

## Verified Test Results (2026-12-25)
- `python3 -m compileall -q app tests`: **PASS**
- `tests/test_stage5_biomechanics.py`: **3/3 passed** (real OpenCV MP4 encoding, upload, SHA-256, corruption rejection, idempotent job, Digital Twin update, comparison warnings, coach consent, export & video disk cleanup)
- Full backend suite (`CHROMA_URL=http://127.0.0.1:8001 pytest -q`): **233 passed, 0 failed, 51 skipped** (after `va_assets.find` guard in `deletion_worker.py` re-verified via `test_stage2_accepted.py` 2/2 passed)
- Frontend unit tests (`npm test` + `training.test.mjs`): **5/5 passed**
- Production build (`tsc --noEmit && vite build`): **PASS** (1,785 modules, 4.39s)
- Playwright Chromium E2E: **BLOCKED** (sandbox runs Node v18.20.4; Playwright requires Node 20+)
- Docker Compose integration: **NOT TESTED** (Docker daemon not installed)
- MediaPipe Pose extraction: **Not installed in this sandbox** (explicitly reported as `pose_model_unavailable`; no fabricated landmarks)
