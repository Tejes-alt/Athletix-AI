# ATHLETIX AI — Stage 6: Research Lab, Scientific Experimentation & Performance Discovery

Version: `6.0.0`

## Implemented Modules
- **Schemas (`app/research/schemas.py`)**: Projects, hypotheses, experiments, versioned protocols, cohorts, pseudonymous participants, datasets, analyses, power analysis, findings, collaboration roles (`owner`, `researcher`, `collaborator`, `reviewer`, `observer`), and AI assistant.
- **Statistical Engine (`app/research/statistics.py`)**: Deterministic NumPy (`2.1.3`), SciPy (`1.15.2`), and pandas (`2.2.3`) implementation: descriptive statistics, paired/independent t-tests (auto Welch when Levene p < 0.05), Mann-Whitney U, Wilcoxon signed-rank, one-way ANOVA (eta-squared), Pearson/Spearman correlation, simple linear regression, chi-square, Shapiro-Wilk normality checks, Bonferroni / Holm / Benjamini-Hochberg FDR multiple-comparison corrections, and normal-approximation power/sample-size estimation.
- **Data Quality & Safe CSV (`app/research/data_quality.py`)**: UTF-8 CSV parsing (10 MB / 5,000-row bounds), formula/CSV injection neutralization on export, duplicate/missing/IQR-outlier reporting without deleting raw observations.
- **AI Research Assistant (`app/research/assistant.py`)**: Reuses `app.genai.model_router.generate` with strict `ResearchAssistantOutput` validation (`medical_diagnosis: false`, zero fabricated DOIs/citations/numbers) and grounded deterministic fallback.
- **Report Generator (`app/research/reports.py`)**: Generates downloadable PDF (`%PDF-1.4`) and structured JSON reports from persisted project data.
- **Repository, Service & API (`app/repositories/research_repository.py`, `app/services/research_service.py`, `app/api/research.py`)**: Full `/api/v1/research/*` REST API with project-level RBAC, preregistered protocol freeze requiring `deviation_reason` for edits, hypothesis `supported`/`not_supported` requiring a linked statistical `analysis_id`, and privacy lifecycle integration (`export_service.py` + `deletion_worker.py`).
- **Frontend (`frontend/src/pages/ResearchLab.tsx`)**: Live `/research` workspace connected to backend endpoints.

## Verified Test Results (2026-12-25)
- `python3 -m compileall -q app tests`: **PASS**
- `tests/test_stage6_research.py`: **3/3 passed** (verified against independent SciPy reference calculations, CSV injection guard, protocol freeze/deviations, RBAC/observer isolation, PDF/JSON reports, export inclusion)
- Full Stage 1–6 backend regression (`CHROMA_URL=http://127.0.0.1:8001 pytest -q`): **241 passed, 0 failed, 51 skipped** (`48.36s`; 51 skipped require live MongoDB/Ollama)
- Frontend unit tests (`npm test` + `training.test.mjs`): **5/5 passed**
- Production build (`tsc --noEmit && vite build`): **PASS** (`1786 modules, 4.24s`)
- Playwright Chromium E2E: **BLOCKED** (sandbox runs Node `v18.20.4`; Playwright requires Node 20+)
- Docker Compose integration: **BLOCKED** (Docker daemon not installed in sandbox)
