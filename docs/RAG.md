# Knowledge base (RAG)
1. `ollama pull nomic-embed-text`
2. Set `KB_ADMIN_TOKEN` in `backend/.env`. Docker: confirm the backend service receives it.
3. `docker compose up --build`
4. Add a source (Windows: use `curl.exe`, on one line):
   `curl.exe -H "X-Admin-Token: TOKEN" -F file=@paper.pdf -F title=... -F author=... -F url=DOI -F topic=squat http://localhost:8000/api/v1/knowledge`
5. `GET` the same URL to list; `DELETE .../knowledge/{doc}` to remove.

New uploads are pending; only approved sources are retrieved. Approve on the Knowledge Base page. Reviewer names are self-declared and one shared token protects access. Re-ingest by deleting first. Tune `RETRIEVAL_MAX_DISTANCE` on your own documents.
Tests: `cd backend && python -m pytest`

## Evidence transparency (Stage 4.2.2, partial)
Coach replies carry `evidence_status`, `scientific_evidence`, `general_guidance`, `limitations` and `sources`, built by the server from the model's `[S#]` markers. Unknown citation IDs and DOIs/URLs absent from retrieved sources reject the reply. A citation does not prove the excerpt supports the claim.

Not yet implemented: ingestion states, progress and retry; health dashboard and health API changes. `KB_ADMIN_TOKEN` is a shared prototype safeguard, not user authentication.
