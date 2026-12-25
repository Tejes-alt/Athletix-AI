# ATHLETIX AI — Stage 6 Acceptance Matrix & Test Results

Date: 2026-12-25

| Requirement | Status | Evidence |
|---|---|---|
| Real Bonferroni/Holm/FDR multiple-comparison corrections (raw & adjusted p-values) | **PASS** | `test_hypothesis_project_safety_bonferroni_and_consent_revocation` |
| Project-safe hypothesis validation (`404` missing, `403` cross-project, `400` incomplete) | **PASS** | `test_hypothesis_project_safety_bonferroni_and_consent_revocation` |
| Consent revocation excludes participant from future analyses | **PASS** | `POST /participants/{id}/revoke-consent` + `excluded_revoked_participants == 1` |
| Reproducible dataset SHA-256 provenance checksum | **PASS** | `dataset_checksum_sha256` persisted on dataset and analysis |
| Statistical accuracy vs independent SciPy reference outputs | **PASS** | `test_statistical_correctness_against_scipy` |
| CSV injection neutralization & data quality report | **PASS** | `test_csv_injection_neutralization_and_quality` |
| Full Stage 6 suite (`tests/test_stage6_research.py`) | **PASS** | `4 passed, 1 warning in 2.32s` |
| Frontend build (`tsc --noEmit && vite build`) | **PASS** | `1786 modules, 4.24s` (prior run, unchanged frontend) |
| Live Knowledge Base retrieval inside Research Assistant | **PARTIAL** | Uses `model_router` with deterministic fallback & zero fabricated citations; ChromaDB/Ollama retrieval untested without live Ollama embeddings |
| Playwright Chromium E2E | **BLOCKED** | Sandbox runs Node `v18.20.4`; Playwright requires Node 20+ |
| Docker Compose integration | **BLOCKED** | Docker daemon not installed in sandbox |
