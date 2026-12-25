# Development Roadmap

## Stage 1 — Foundation (Implemented in Code)
- FastAPI + React/TypeScript/Vite/Tailwind foundation
- Squat photo biomechanics analysis (MediaPipe), history, deletion, and deterministic comparison
- AI Coach with conversation persistence, context attachment, provider routing/fallback (Gemini, Groq, Ollama), and safety guards
- Knowledge Base with PDF, TXT, DOCX (including tables), Markdown, and HTML ingestion
- Durable MongoDB-backed background ingestion worker (atomic claim, leases, fencing tokens, heartbeats, exponential backoff retries, startup recovery, graceful shutdown)
- Approved-only ChromaDB RAG retrieval, truncated DOI rejection, and evidence/guidance separation
- Usage analytics (`request_id`, `category`, `retry_count`, `success_rate`, latency min/avg/max, filters, pagination)
- Health monitoring (`/health/live`, `/health/ready`, `/health`)
- Admin auth hardening, security headers, CORS restrictions, and comprehensive documentation

*Remaining before declaring Stage 1 production-verified*: run live MongoDB, ChromaDB, Ollama (`nomic-embed-text`), Gemini/Groq smoke tests, MediaPipe photo inference test, Playwright E2E tests, and `docker compose up --build` in a target environment with those services available.

## Future Stages (Not Part of Stage 1)
- Full user authentication & RBAC (replacing shared `KB_ADMIN_TOKEN`)
- Multi-sport biomechanics models & video analysis
- Training plans, sessions, and longitudinal athlete progress tracking
- Dedicated full frontend visual redesign
- Research Lab, voice, and multilingual coaching
