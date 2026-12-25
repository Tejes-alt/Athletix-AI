# ATHLETIX AI — Stage 5 Race-Condition Audit

Date: 2026-12-25

## Defects Fixed
1. **Stale Expired-Lease Reclamation (`app/services/video_worker.py`)**
   - `claim_next_job` now includes the exact previously observed `lease_token` and `lease_expires_at` alongside `job_id`, `status`, and `claim_generation` in the conditional atomic `update_one` filter.
   - If another worker renews the lease between scan and reclaim, the stale reclaim matches 0 documents and safely no-ops.
2. **Assessment Persistence Before Ownership Fence (`app/services/video_worker.py`)**
   - Added a fenced atomic transition (`status: "processing" -> "committing"`) conditioned on `{job_id, worker_id, lease_token, claim_generation}` **before** writing to `video_assessments` or `pose_landmark_sequences`.
   - If the worker lost ownership before commit, `matched_count == 0` aborts immediately with `status: "lease_lost"` and writes nothing.
   - Final completion update is fenced on `{job_id, worker_id, lease_token, claim_generation}`.
3. **Unique Index Safety (`app/repositories/biomechanics_repository.py`)**
   - Compound unique partial index on `(athlete_id, idempotency_key)` and recovery index `(status, lease_expires_at, created_at)` remain idempotent across restarts.
