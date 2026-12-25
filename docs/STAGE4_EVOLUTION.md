# ATHLETIX AI — Stage 4: Athlete Evolution, Performance Intelligence & Digital Twin

Version: `4.0.0`

## Core Modules Implemented
1. **Digital Twin Engine (`app/evolution/analytics_engine.py`, `app/services/evolution_service.py`)**:
   - 5 provenance-tagged dimensions: `identity_context`, `physical_performance`, `training_behavior`, `movement_quality`, `recovery`.
   - Every value explicitly tagged with provenance (`measured`, `estimated`, `self_reported`, `insufficient_data`).
   - Versioned snapshots (`digital_twin_snapshots`), snapshot comparison, idempotent event processing (`digital_twin_events`), and admin-only snapshot restore with audit trail.
2. **Performance Baselines**: Initial (preserved), rolling (30d), and current baselines for training volume, frequency, and exercise-specific max weight.
3. **Performance Intelligence**: Deterministic detection of progressions (+≥2.5%), potential plateaus (≥3 observations across ≥7 days within ±2%; never flagged from a single unchanged workout), and regressions (≤-5%), each with supporting measurements, time period, confidence, explanation, and recommended next action.
4. **Statistical Forecasting**: Linear regression, moving average, and exponential smoothing with 95% confidence intervals across 2/4/8/12-week horizons. Explicitly returns `status: "insufficient_data"` when fewer than 3 observations exist.
5. **Goal Intelligence**: Create/edit goals, auto-progress tracking (pulling verified PRs where applicable), completion detection, deduplicated milestones, and notifications.
6. **Recovery & Readiness Intelligence**: Optional self-reported check-ins with transparent readiness score detailing `contributing_inputs`, `missing_inputs`, and `data_freshness`.
7. **Biomechanics Evolution**: Integrates existing assessments pipeline, flags model version mismatches, and states `medical_diagnosis: false`.
8. **AI Athlete Insights (`app/evolution/ai_insights.py`)**: Grounded in real computed metrics using `app.genai.model_router.generate`, validated against strict `AIInsightOutput`, with deterministic grounded fallback.
9. **Reports (`app/evolution/report_builder.py`)**: Generates 7 report types downloadable as valid PDF (`%PDF-1.4`) or structured JSON.
10. **Coach Performance Intelligence**: All `/coaches/athletes/{athlete_id}/*` endpoints enforce `access_control.require_coach_athlete_access()`.
11. **Privacy Lifecycle**: All 12 Stage 4 collections participate in account export (`export_service.py`) and deletion (`deletion_worker.py`). Deleting a coach anonymizes `coach_development_notes` PII (`coach_id: None`, `coach_name: "Deleted Coach"`) while preserving athlete records.

## Database Collections
- `digital_twins` (`athlete_id` unique)
- `digital_twin_snapshots` (`snapshot_id` unique, `(athlete_id, version_number)` unique)
- `digital_twin_events` (`event_id` unique, `(athlete_id, created_at)`)
- `athlete_baselines` (`(athlete_id, category, metric_name, baseline_type)` unique)
- `performance_insights` (`insight_id` unique, `(athlete_id, created_at)`)
- `performance_forecasts` (`forecast_id` unique, `(athlete_id, metric_name, created_at)`)
- `athlete_goals` (`goal_id` unique, `(athlete_id, status, target_date)`)
- `recovery_observations` (`observation_id` unique, `(athlete_id, observed_at)`)
- `athlete_milestones` (`(athlete_id, milestone_key)` unique)
- `athlete_reports` (`report_id` unique, `(athlete_id, created_at)`)
- `athlete_notifications` (`notification_id` unique, `(athlete_id, read, created_at)`)
- `coach_development_notes` (`note_id` unique, `(athlete_id, coach_id, created_at)`)

## API Endpoints (`/api/v1`)
- Digital Twin: `GET /digital-twin`, `GET /digital-twin/history`, `GET /digital-twin/compare`, `POST /digital-twin/recalculate`, `POST /digital-twin/snapshots/{id}/restore`
- Baselines: `GET /evolution/baselines`, `POST /evolution/baselines/recalculate`
- Intelligence: `GET /evolution/overview`, `GET /evolution/trends`, `GET /evolution/insights`, `POST /evolution/insights/generate`, `GET /evolution/plateaus`, `GET /evolution/regressions`, `GET /evolution/compare`
- Forecasts: `GET /evolution/forecasts`, `POST /evolution/forecasts/generate`
- Goals: `GET /evolution/goals`, `POST /evolution/goals`, `PATCH /evolution/goals/{id}`, `GET /evolution/goals/{id}/progress`
- Recovery & Biomechanics: `POST /recovery/observations`, `GET /recovery/history`, `GET /recovery/readiness`, `GET /evolution/biomechanics`
- Reports, Milestones & Notifications: `POST /evolution/reports/generate`, `GET /evolution/reports`, `GET /evolution/reports/{id}`, `GET /evolution/reports/{id}/download?format=pdf|json`, `GET /evolution/milestones`, `GET /evolution/notifications`, `POST /evolution/notifications/{id}/read`
- Coach: `GET /coaches/athletes/{athlete_id}/evolution`, `GET /coaches/athletes/{athlete_id}/digital-twin`, `POST /coaches/athletes/{athlete_id}/development-notes`

## Frontend Routes
- `/athlete` — Athlete Evolution Dashboard
- `/athlete/twin` — Digital Twin & Snapshot History
- `/athlete/intelligence` — Performance Intelligence
- `/athlete/forecasts` — Statistical Forecasts
- `/athlete/goals` — Goals
- `/athlete/recovery` — Recovery & Readiness
- `/athlete/reports` — PDF & JSON Reports

## Verified Test Results (2026-12-25)
- `python3 -m compileall -q app tests`: **PASS**
- `CHROMA_URL=http://127.0.0.1:8001 python3 -m pytest -q`: **230 passed, 0 failed, 51 skipped** (live ChromaDB 1.5.9; 51 skipped require live MongoDB/Ollama)
- `npm test && node --test tests/training.test.mjs`: **5/5 passed**
- `npm run build` (`tsc --noEmit && vite build`): **PASS** (1,781 modules, 3.97s)
- Playwright Chromium E2E: **BLOCKED** (sandbox runs Node v18.20.4; Playwright requires Node 20+)
- Docker Compose integration: **NOT TESTED** (Docker daemon not installed in this sandbox)
