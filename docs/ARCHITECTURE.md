# Architecture

```
React 18 (Vite; nginx in Docker) -> FastAPI (lifespan manages IngestionWorker)
  ├── api -> services -> repositories -> MongoDB
  │                    -> genai.model_router -> Gemini | Groq | Ollama
  ├── api/knowledge -> rag.ingestion (durable MongoDB queue) -> rag.worker (async)
  │                                                           -> rag.kb (PDF/TXT/DOCX/MD/HTML)
  │                                                           -> Ollama (nomic-embed-text) + SQLite cache
  │                                                           -> ChromaDB (per-model cosine collection)
  └── vision + biomechanics (MediaPipe squat photo analysis)
```

- `core`: Pydantic Settings (`config.py`) with chunking, worker lease/heartbeat/retry, and file-size validation.
- `prompts`: Versioned system prompts. User, assessment, and retrieved source data are wrapped in an HTML-escaped `<data>` block separate from instructions.
- `genai`: Provider adapters (Gemini, Groq, Ollama), router (retries invalid responses only, falls back across providers, records `request_id`, `category`, `retry_count`), structured schema validation, and metadata-only health checks (60 s cache).
- `rag`:
  - `kb.py`: Upload validation (magic bytes, MIME type, size, binary-in-text guard, path-traversal sanitization), DOCX extraction (paragraphs and tables in document order), sentence-aware chunking with overlap, SQLite per-model embedding cache, idempotent ChromaDB `upsert`, version family tracking, approval/rejection/superseded-version restoration, and approved-only retrieval.
  - `ingestion.py`: Durable MongoDB-backed job store (`queued`, `processing`, `completed`, `failed`, `duplicate`) with atomic claiming, unique `lease_token` fencing, heartbeats, expired lease recovery, transient vs. permanent failure classification, exponential backoff retries, and partial vector cleanup.
  - `worker.py`: Async background worker started/stopped inside FastAPI `lifespan`, with startup recovery of interrupted jobs and graceful shutdown.
- `safety`: Deterministic user-message warnings, key/prompt leak rejection, dangerous-advice filter, and unsupported progress-claim blocker.
- `training`: Reserved package for future roadmap stages.
