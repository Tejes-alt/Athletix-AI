# Scientific RAG & Knowledge Base

## Setup
1. Install Ollama and pull the embedding model: `ollama pull nomic-embed-text`
2. Set a strong `KB_ADMIN_TOKEN` in `backend/.env` (>= 24 characters outside `development`).
3. Start services: `docker compose up --build` (or run MongoDB, ChromaDB, backend, and frontend locally).

## Supported Formats & Validation
- PDF (`.pdf`): `%PDF-` header, MIME check, `pypdf` text extraction.
- DOCX (`.docx`): ZIP + `word/document.xml` validation, 50 MB uncompressed safety cap, paragraph and table extraction in document order (`python-docx`).
- TXT/MD (`.txt`, `.md`): UTF-8 decoding, null-byte binary rejection.
- HTML (`.html`, `.htm`): Strips `script`, `style`, `nav`, `aside`, `footer`, `form`, `noscript`, `iframe`, `svg`, `template`.
- Filenames are sanitized to prevent path traversal; metadata validates required fields, URL schemes (`http://`, `https://`, or valid DOI), and DOI syntax.

## Asynchronous Background Ingestion
1. `POST /api/v1/knowledge` validates the upload, persists the original bytes in MongoDB (`ingestions`), creates a `queued` job with a unique `job_id`, wakes the worker, and returns **`202 Accepted`** immediately.
2. `IngestionWorker` atomically claims one job via `find_one_and_update`, assigns a unique `lease_token`, and sets `lease_expires_at`.
3. A background heartbeat extends `lease_expires_at` every `INGESTION_HEARTBEAT_SECONDS`. Every state update enforces `owner_worker` + `owner_token` fencing so an expired worker cannot overwrite a reassigned job.
4. On failure, pending partial vectors are removed. Transient failures (`embedding`, `indexing`, `interrupted`) auto-requeue with exponential backoff up to `INGESTION_MAX_RETRIES`; permanent failures (`validation`) transition directly to `failed`.
5. On startup, `recover_stale()` requeues jobs whose leases expired (or marks them `failed` if retries are exhausted). Graceful shutdown cancels active tasks and returns interrupted jobs to `queued`.

## Retrieval & Citation Validation
- Retrieval filters strictly on `verified: True` (approved documents only) and drops passages above `RETRIEVAL_MAX_DISTANCE`, deduplicating identical chunk texts.
- `app/services/evidence.py` validates every `[S#]` citation ID against retrieved sources and rejects any unknown URL or DOI—including truncated DOI prefixes (e.g., `10.1234/squat` or `10.1234/`)—that does not match a retrieved source verbatim.
- Responses separate `scientific_evidence` claims, `general_guidance`, `limitations`, and `sources` (`evidence_status`: `supported` | `partially_supported` | `general_guidance_only` | `insufficient_evidence`).

## Administration & Integrity
- Approval is blocked (`409`) unless ingestion status is `completed`.
- Deletion is blocked (`409`) while `processing`; deleting an approved version removes its vectors, removes its MongoDB ingestion record, and restores the newest superseded version.
- `PATCH /api/v1/knowledge/{doc}` updates validated metadata across all chunks of that document.
