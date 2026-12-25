# Vector ownership, deletion and upgrade notes

Every chunk carries `document_id`, `source_type`, `is_shared` and, for personal data, `owner_id`.
Ingestion rejects anything that is neither explicitly shared nor owned. No user-facing endpoint creates
personal documents yet; the pipeline accepts `owner_id` for when one does.

## Upgrading
1. Back up MongoDB and ChromaDB.
2. Start the backend. The `username` index is rebuilt, and the ingestion worker reconciles old vectors.
   Old shared documents are hidden from retrieval until reconciliation succeeds.
   With `ENABLE_INGESTION_WORKER=false`, run `python -m scripts.reconcile_vector_ownership` yourself.
3. Documents with no evidence of ownership are listed in `vector_ownership_unresolved`. They are kept,
   never retrieved, and never reported as deleted. Resolve each one:
   `python -m scripts.reconcile_vector_ownership --doc ID --shared` (or `--owner USER_ID`).

## Account deletion
The job stays `pending_deletion` while ChromaDB or MongoDB is unavailable (capped backoff, no limit).
Other errors end in `deletion_failed` after 3 attempts: `python -m scripts.retry_deletion [USER_ID]`.
Assessment images are stored inside MongoDB documents, not as files. Old images whose assessment is already
gone and that have no `athlete_id` cannot be attributed; they expire through the `expires_at` TTL index.

## Browser tests
Start MongoDB (and ChromaDB), then in `frontend/`: `npm ci && npm run test:e2e`.
Set `PYTHON` if the backend interpreter is not `python`.
