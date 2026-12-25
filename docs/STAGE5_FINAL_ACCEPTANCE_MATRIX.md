# ATHLETIX AI — Stage 5 Final Acceptance Matrix

| Requirement | Status | Evidence |
|---|---|---|
| Atomic job claiming | **PASS** | `test_atomic_claim_and_stale_worker_fencing` (exact 1 of 2 concurrent claims wins) |
| Lease renewal | **PASS** | `_set_progress` extends `lease_expires_at` conditioned on `(job_id, lease_token, claim_generation)` |
| Fencing against stale workers | **PASS** | `test_atomic_claim_and_stale_worker_fencing` (`claim_generation` 1 → 2; stale write `matched_count == 0`) |
| Idempotency uniqueness | **PASS** | Compound unique partial index `(athlete_id, idempotency_key)` + `DuplicateKeyError` handler + `test_idempotency_uniqueness_per_athlete` |
| Sport-exercise compatibility | **PASS** | `validate_sport_exercise()` + `test_strict_sport_exercise_compatibility_matrix` (`422` structured payload) |
| Model integrity | **PARTIAL** | SHA-256 verification implemented in `detector.py`; upstream official Google checksum confirmation unavailable in sandbox |
| Actual human pose detection | **BLOCKED** | `mediapipe` package, `.task` model, and licensed human squat video not available in sandbox |
| Actual squat analysis | **PARTIAL** | Geometric/phase/rep logic & worker verified; real human-video run blocked by missing MediaPipe + dataset |
| Joint-angle validation | **PASS** | `test_no_silent_squat_fallback_and_geometry` |
| Real repetition segmentation | **PARTIAL** | Hysteresis segmentation tested on synthetic cosine trajectory; awaiting real human squat video |
| Worker restart recovery | **PASS** | Expired lease reclaim tested in `test_atomic_claim_and_stale_worker_fencing` |
| Cancellation | **PASS** | `queued -> cancelled` and `cancellation_requested` checkpoints verified |
| Frontend upload workflow | **PASS** | `VideoAnalysis.tsx` built cleanly (`tsc --noEmit && vite build`, 1,785 modules) |
| Playwright E2E | **BLOCKED** | Node `v18.20.4`; Playwright requires Node 20+ |
| Docker integration | **BLOCKED** | Docker daemon not installed (`docker-compose.yml` defines `video-worker` + `videos_data`) |
| Stage 1–4 regression | **PASS** | `235` runnable tests passing with live ChromaDB 1.5.9 (`51` skipped require live MongoDB/Ollama) |
