# ATHLETIX AI — Frontend API Integration Report

> **Source of Truth:** FastAPI backend routers under `backend/app/api/`  
> **Auth Transport:** In-memory JWT access token + HttpOnly refresh cookie (`athletix_refresh`) + CSRF double-submit header (`X-CSRF-Token` from `athletix_csrf`), deduplicated single-flight refresh in `src/context/AuthContext.tsx`.

---

## 1. Centralized Helpers

- **`src/services/apiClient.ts`** — Typed `ApiError`, normalized `parseApiError`, `apiJson`, `jsonInit`, and `triggerBlobDownload` utilities.
- **`src/services/useApi.ts`** — Abortable hook for public/development GET endpoints (`/health`, `/api/v1/sports`, `/api/v1/athletes/me`, `/api/v1/analysis/history`, `/api/v1/usage/**`).
- **`src/context/AuthContext.tsx`** — `authFetch` transparently attaches `Authorization: Bearer <token>`, handles `401` with single-flight refresh rotation, and clears state cleanly on revocation.

---

## 2. Page-by-Page Backend Integration Matrix

| Frontend Page | Route | Real Backend Endpoints Connected | Data Policy |
| :--- | :--- | :--- | :--- |
| Global Shell | `*` | `GET /health`, `GET /api/v1/athletes/me`, `GET /api/v1/evolution/notifications`, `POST /api/v1/evolution/notifications/{id}/read`, `POST /api/v1/auth/logout` | Live status pill, real notifications, real role |
| Overview | `/` | `GET /api/v1/analysis/history`, `GET /api/v1/sports`, `GET /health`, `GET /api/v1/evolution/overview?range=`, `GET /api/v1/recovery/readiness`, `GET /api/v1/evolution/goals` | Shows `—` when unauthenticated or no records exist |
| AI Coach | `/coach` | `POST /api/v1/coach/chat`, `GET /api/v1/coach/conversations`, `GET /api/v1/coach/conversations/{id}`, `DELETE /api/v1/coach/conversations/{id}`, `GET /api/v1/analysis/history` | Distinguishes `Measured Data` vs `AI-Generated Guidance` |
| Training Arena | `/training` | `GET /api/v1/training/analytics/overview?days=30`, `POST /api/v1/training/sessions/start` | Real active plan schedule & session launch |
| Exercise Library | `/training/exercises` | `GET /api/v1/exercises` | Search & filter via backend |
| Workout Builder | `/training/workouts/new` | `GET/POST/DELETE /api/v1/workouts` | Real template persistence |
| Training Plans | `/training/plans`, `/training/plan` | `GET /api/v1/training/plans` | Route alias added for `/training/plan` |
| Generate Plan | `/training/plans/create` | `POST /api/v1/training/plans/generate` | Real plan generation |
| Active Workout | `/training/session/:sessionId` | `GET/PATCH /api/v1/training/sessions/{id}`, set recording & completion | Live tracking |
| Adaptive Engine | `/training/recommendations` | `GET /api/v1/training/recommendations` | Decision workflow |
| Training Analytics | `/training/analytics` | `GET /api/v1/training/analytics/volume` | Real volume & PRs |
| Athlete Evolution | `/athlete` | `GET /api/v1/evolution/overview?range=`, `GET /api/v1/evolution/trends?range=`, `POST /api/v1/evolution/insights/generate` | Interactive Recharts spline curves, zero fake points |
| Digital Twin | `/athlete/twin` | `GET /api/v1/digital-twin`, `GET /api/v1/digital-twin/history`, `GET /api/v1/digital-twin/compare`, `POST /api/v1/digital-twin/recalculate`, `POST /api/v1/digital-twin/snapshots/{id}/restore` | Provenance-tagged dimensions & snapshot restore |
| Performance Intelligence | `/athlete/intelligence` | `GET /api/v1/evolution/insights` | Progressions, plateaus, regressions |
| Forecasts | `/athlete/forecasts` | `GET /api/v1/evolution/forecasts`, `POST /api/v1/evolution/forecasts/generate` | Explicit 95% CI bands & limitations |
| Biomechanics | `/biomechanics` | `GET /api/v1/biomechanics/history`, `GET /api/v1/biomechanics/{id}/timeline`, `POST /api/v1/biomechanics/{id}/explain` | Real timeline phase angles & pose overlay |
| Video Analysis | `/video-analysis` | `GET /api/v1/video-analysis/detector/status`, `POST /api/v1/video-analysis/upload` (XHR progress), `POST /api/v1/video-analysis/analyze`, `GET /api/v1/video-analysis/jobs/{id}`, `POST .../cancel`, `POST .../retry`, `GET .../assets/{id}/stream`, `GET /api/v1/video-analysis/history`, `GET /api/v1/biomechanics/sports`, `GET .../recording-guidance` | Real upload progress, polling, cancel/retry, video sync |
| Assessment Compare | `/biomechanics/compare` | `GET /api/v1/biomechanics/history`, `POST /api/v1/biomechanics/compare` | Compatibility warnings surfaced |
| Sport Intelligence | `/sports` | `GET /api/v1/biomechanics/sports` | Supported movements & camera views |
| Recovery | `/athlete/recovery` | `GET /api/v1/recovery/readiness`, `GET /api/v1/recovery/history`, `POST /api/v1/recovery/observations` | Explicit self-reported data limitation notice |
| Research Lab | `/research` | `GET/POST /api/v1/research/projects`, `GET/POST /api/v1/research/hypotheses`, `GET /api/v1/research/experiments`, `GET /api/v1/research/datasets`, `POST /api/v1/research/datasets/import-csv`, `GET/POST /api/v1/research/analyses`, `POST /api/v1/research/power-analysis`, `GET /api/v1/research/findings`, `POST /api/v1/research/reports/{id}`, `GET /api/v1/research/reports/{id}/download`, `POST /api/v1/research/assistant` | Separates descriptive metrics, associations, and causal claims |
| Goals | `/athlete/goals` | `GET/POST /api/v1/evolution/goals`, `PATCH /api/v1/evolution/goals/{id}` | Real progress updates |
| Reports | `/athlete/reports` | `GET /api/v1/evolution/reports`, `POST /api/v1/evolution/reports/generate`, `GET /api/v1/evolution/reports/{id}`, `GET /api/v1/evolution/reports/{id}/download?format=pdf\|json` | Preview + blob downloads |
| Settings / Profile | `/profile`, `/settings` | `GET /api/v1/athletes/me/profile`, `PUT /api/v1/athletes/me`, `GET /api/v1/athletes/me/completion`, `GET/POST /api/v1/athletes/me/measurements`, `GET /api/v1/athletes/me/coaches`, `POST /api/v1/relationships/{id}/{accept\|reject}`, `GET /api/v1/auth/sessions`, `DELETE /api/v1/auth/sessions/{id}`, `POST /api/v1/auth/logout-all`, `POST /api/v1/auth/change-password`, `GET /api/v1/account/export`, `GET/POST /api/v1/account/exports`, `GET .../download`, `DELETE /api/v1/account` | Route alias `/settings` added |
| Coach Dashboard | `/coach-dashboard` | `GET /api/v1/coaches/me/athletes`, `GET/POST /api/v1/coaches/me/invitations` | Role-gated (`coach`, `admin`) |
| Admin | `/admin` | `GET /api/v1/admin/users`, `PATCH .../status`, `GET /api/v1/admin/audit-events` | Role-gated (`admin`) |
| Performance Lab | `/lab`, `/lab/new`, `/lab/history`, `/lab/compare` | `POST /api/v1/analysis/squat`, `GET /api/v1/analysis/history`, `GET /api/v1/analysis/{id}`, `DELETE /api/v1/analysis/{id}`, `GET /api/v1/analysis/compare` | Preserved intact |
| Usage Analytics | `/usage` | `GET /api/v1/usage`, `GET /api/v1/usage/summary`, `GET /api/v1/usage/assessments`, `GET /api/v1/coach/providers` | Preserved intact |
| Knowledge Base | `/knowledge` | `/api/v1/knowledge/**` | Preserved intact |

---

## 3. Notes & Backend Observations

- All frontend API paths match the exact FastAPI prefixes and methods inspected in `backend/app/api/*.py`.
- Zero mock backends or hardcoded chart series exist in `frontend/src/`.
- Notice `backend/app/api/biomechanics.py` returns frame timeline payloads via `/api/v1/biomechanics/{assessment_id}/timeline`; when frame-level landmarks are absent (e.g., degraded/no-detector runs), the frontend `PoseVisualizer` honestly displays `"No pose frames loaded"` instead of inventing skeleton coordinates.
- No backend files were modified during this frontend transformation.
