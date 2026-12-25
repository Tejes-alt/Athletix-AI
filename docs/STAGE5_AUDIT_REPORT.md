# ATHLETIX AI — Stage 5 Audit & Correction Report

Date: 2026-12-25  
Version: `5.0.0`

## Defects Found & Fixed
1. **Synchronous HTTP-request video processing → Persistent Async Worker (`app/services/video_worker.py`)**
   - `POST /api/v1/video-analysis/analyze` now immediately validates capability and returns `202 Accepted` with `{job_id, assessment_id, status: "queued"}`.
   - Dedicated `VideoProcessingWorker` (`python -m app.services.video_worker`) performs atomic lease-based job claiming, stage-by-stage progress persistence (`validating` → `frame_extraction` → `pose_detection` → `biomechanics_calculation` → `assessment_generation` → `completed`), checkpoint-based cancellation (`cancellation_requested` → `cancelled`), configurable retries, and stale-lease recovery.
   - Added dedicated `video-worker` service + persistent `videos_data` volume in `docker-compose.yml`.
2. **Duplicate MediaPipe implementations → Unified Tasks API Detector (`app/vision/detector.py`)**
   - Removed the legacy `mp.solutions.pose.Pose` branch from `video_biomechanics_service.py`.
   - Unified all pose estimation behind `app.vision.detector` (MediaPipe Tasks `PoseLandmarker` with SHA-256 checksum verification, conservative multi-person selection via highest mean visibility, `detector_status()`, and safe `close()`) + `app.vision.landmark_extractor`.
3. **Silent fallback to `squat` analyzer → Strict HTTP 422 rejection**
   - Removed `EXERCISE_ANALYZERS.get(exercise, EXERCISE_ANALYZERS["squat"])`. Unknown/unsupported exercises now raise `ValueError` / return HTTP `422 Unprocessable Entity`.
4. **False completion when pose model unavailable → Honest failure state**
   - When MediaPipe or its model checksum is unavailable, the worker explicitly fails the job with `error_code: "pose_model_unavailable"` and creates NO fake completed assessment.
   - When zero human poses are detected across sampled frames, the worker explicitly fails with `error_code: "no_human_pose_detected"`.
5. **Authenticated video playback endpoint**
   - Added `GET /api/v1/video-analysis/assets/{asset_id}/stream` enforcing athlete ownership or active consented coach access, using `video_storage_dir` from config and strict path-traversal containment.
6. **Job retry & detector status endpoints**
   - Added `POST /api/v1/video-analysis/jobs/{job_id}/retry` and `GET /api/v1/video-analysis/detector/status`.
