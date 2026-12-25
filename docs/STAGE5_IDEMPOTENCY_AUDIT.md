# ATHLETIX AI — Stage 5 Idempotency Audit

Date: 2026-12-25

## Defects Fixed
1. **Canonical SHA-256 Request Fingerprinting (`app/services/video_biomechanics_service.py`)**
   - Added `compute_request_fingerprint(req)` hashing canonical sorted JSON of `asset_id`, `sport_id` (lowercased), `exercise` (lowercased), `camera_view` (lowercased), and `target_fps` (rounded to 2 decimals).
   - Stored as `request_fingerprint` on every `video_processing_jobs` document.
2. **HTTP 409 Conflict on Payload Mismatch**
   - Both pre-check and `DuplicateKeyError` recovery compare `existing.get("request_fingerprint")` with the computed fingerprint.
   - Same athlete + same key + same payload → returns the existing job (`202`).
   - Same athlete + same key + different payload → returns **HTTP `409 Conflict`** (`code: "idempotency_payload_mismatch"`).
   - Different athlete + same key → allowed independently via compound unique index `(athlete_id, idempotency_key)`.
