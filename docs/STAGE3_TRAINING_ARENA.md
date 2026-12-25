# ATHLETIX AI — Stage 3: Training Arena Documentation

## Overview
Stage 3 extends ATHLETIX AI (v3.0.0) with three core capabilities while preserving all Stage 1 and Stage 2 functionality:
1. **Training Arena**: Exercise Library, Workout Builder, Templates, Session Execution, Set Tracking, Rest Timer, Analytics, and Personal Records.
2. **Intelligent Training Plans**: Profile-aware AI + deterministic fallback plan generator with configurable periodization (`linear`, `undulating`, `block`), explicit phases, weekly scheduling, and plan version history.
3. **Adaptive Training Engine**: Deterministic, explainable progression and safety rules with configurable thresholds, fatigue/recovery guards, safety pain flags (`medical_diagnosis: false`), and human-in-the-loop approval (`accept` / `reject` / `defer`).

## Database Collections & Indexes
Defined in `backend/app/database/collections.py` and `backend/app/repositories/training_repository.py`:
- `exercises`: unique `exercise_id`, unique `slug`, `(category, difficulty)`, `(is_active, visibility)` — seeded idempotently with 37 curated exercises across all 9 categories.
- `workout_templates`: unique `workout_id`, `(owner_id, updated_at)`, `(visibility, sport)`.
- `training_plans`: unique `plan_id`, `(athlete_id, status, created_at)`, `(coach_id, status)`.
- `training_plan_versions`: unique `(plan_id, version_number)`, `(plan_id, created_at)`.
- `training_sessions`: unique `session_id`, `(athlete_id, status, scheduled_at)`, `(plan_id, scheduled_at)`.
- `training_session_sets`: unique `(session_id, exercise_id, set_number)`, `(athlete_id, exercise_id, recorded_at)`.
- `training_feedback`: unique `feedback_id`, `(athlete_id, session_id)`.
- `training_recommendations`: unique `recommendation_id`, `(athlete_id, status, created_at)`.
- `personal_records`: unique `(athlete_id, exercise_id, record_type)`, `(athlete_id, achieved_at)`.
- `coach_training_notes`: unique `note_id`, `(athlete_id, coach_id, created_at)`.
- `training_analytics`: unique `(athlete_id, period_key)`.

## Adaptive Engine Thresholds (`app/training/adaptive_engine.py`)
| Threshold | Default | Purpose |
|---|---|---|
| `upper_body_max_increment_kg` | `2.5` | Cap per load-increase step (upper body) |
| `lower_body_max_increment_kg` | `5.0` | Cap per load-increase step (lower body/plyo) |
| `max_load_increase_pct` | `0.05` | Conservative 5% step cap |
| `load_reduction_pct` | `0.10` | 10% deload step when fatigued/struggling |
| `progression_max_avg_rpe` | `7.5` | Avg RPE ceiling required to recommend load increase |
| `high_rpe_threshold` | `8.5` | Triggers load reduction recommendation |
| `low_completion_threshold` | `0.75` | Triggers volume reduction recommendation |
| `high_fatigue_score` | `4` (1–5) | Blocks load increases and recommends recovery |
| `low_recovery_score` | `2` (1–5) | Blocks load increases and recommends recovery |
| `missed_sessions_schedule_trigger` | `2` | Triggers weekly schedule adjustment suggestion |

Pain or concerning symptoms trigger `stop_exercise_safety` with `medical_diagnosis: false` and block all load increases.

## AI Plan Generation Safety
- Reuses `app.genai.model_router.generate` abstraction.
- Validates strict Pydantic JSON schema (`AIGeneratedPlanPayload`), verifies every `exercise_id` exists in the active catalog, enforces athlete restrictions, and sanitizes prompt-injection patterns in free-text instructions.
- Safely falls back to the deterministic periodized builder (`generation_mode: "deterministic_fallback"`) on provider errors, timeouts, invalid JSON, or hallucinated exercise IDs.

## API Endpoints (`/api/v1`)
- **Exercises**: `GET /exercises`, `GET /exercises/{exercise_id}`, `POST /exercises`, `PATCH /exercises/{exercise_id}`, `DELETE /exercises/{exercise_id}`
- **Workouts**: `GET /workouts`, `POST /workouts`, `GET /workouts/{workout_id}`, `PATCH /workouts/{workout_id}`, `DELETE /workouts/{workout_id}`, `POST /workouts/{workout_id}/duplicate`
- **Plans**: `GET /training/plans`, `POST /training/plans`, `POST /training/plans/generate`, `GET /training/plans/{plan_id}`, `PATCH /training/plans/{plan_id}`, `POST /training/plans/{plan_id}/{activate|pause|complete}`
- **Sessions**: `GET /training/sessions`, `POST /training/sessions/start`, `GET /training/sessions/{session_id}`, `PATCH /training/sessions/{session_id}`, `POST /training/sessions/{session_id}/sets`, `POST /training/sessions/{session_id}/{pause|resume|complete}`
- **Adaptive**: `GET /training/recommendations`, `GET /training/recommendations/{id}`, `POST /training/recommendations/{id}/{accept|reject|defer}`
- **Analytics**: `GET /training/analytics/{overview|volume|progression|adherence}`, `GET /training/records`
- **Coach**: `GET /coach/training/athletes`, `POST /coach/training/athletes/{athlete_id}/notes`, `GET /training/notes`

## Frontend Routes
- `/training` — Training Arena Dashboard
- `/training/exercises` — Exercise Library
- `/training/workouts/new` — Workout Builder & Templates
- `/training/plans` — Training Plans & Version History
- `/training/plans/create` — Guided AI Plan Generator & Preview
- `/training/session/:sessionId` — Active Workout Execution & Rest Timer
- `/training/recommendations` — Adaptive Recommendations Approval
- `/training/analytics` — Training Analytics & Personal Records
- `/coach/training` — Coach Training Management (Consent-Gated)

## Privacy & Data Lifecycle
- Account export (`athletix.account.v3`) includes all Stage 3 personal training collections.
- Permanent account deletion (`USER_OWNED_COLLECTIONS` in `deletion_worker.py`) removes all user-owned Stage 3 collections while preserving the global exercise catalog.

## Running Tests
```bash
# Backend
cd backend && python3 -m pytest tests/test_stage3_training.py -v

# Frontend build & unit tests
cd frontend && npm run build && npm test && node --test tests/training.test.mjs
```

## Collection Ownership Audit
| Collection | Ownership / Actor Fields | Export Rule (`user_id`) | Account Deletion Rule (`uid`) |
|---|---|---|---|
| `exercises` | `visibility` (`global` / `coach_private`), `owner_id` | Export `owner_id == user_id` and `visibility == "coach_private"` as `custom_exercises` | Delete `owner_id == uid` and `visibility == "coach_private"`; never modify `global` |
| `workout_templates` | `owner_id`, `visibility` | Export `owner_id == user_id` | Delete `owner_id == uid` |
| `training_plans` | `athlete_id`, `coach_id`, `created_by` | Export `athlete_id`, `coach_id`, or `created_by` matches `user_id` | Delete `athlete_id == uid`; for other athletes, set `coach_id: None` / `created_by: "deleted-user"` |
| `training_plan_versions` | `plan_id`, `changed_by` | Export `changed_by == user_id` or `plan_id` in user's exported plans | Delete versions for deleted athlete's plans; anonymize surviving `changed_by` to `"deleted-user"` |
| `training_sessions` | `athlete_id` | Export `athlete_id == user_id` | Delete `athlete_id == uid` |
| `training_session_sets` | `athlete_id`, `session_id` | Export `athlete_id == user_id` | Delete `athlete_id == uid` |
| `training_feedback` | `athlete_id`, `session_id` | Export `athlete_id == user_id` | Delete `athlete_id == uid` |
| `training_recommendations` | `athlete_id`, `decided_by` | Export `athlete_id == user_id` or `decided_by == user_id` | Delete `athlete_id == uid`; anonymize surviving `decided_by` to `"deleted-user"` |
| `personal_records` | `athlete_id` | Export `athlete_id == user_id` | Delete `athlete_id == uid` |
| `coach_training_notes` | `athlete_id`, `coach_id`, `coach_name` | Export `athlete_id == user_id` or `coach_id == user_id` | Delete `athlete_id == uid`; for other athletes, preserve note text and set `coach_id: None`, `coach_name: "Deleted Coach"` |
| `training_analytics` | `athlete_id` | Export `athlete_id == user_id` | Delete `athlete_id == uid` |
| `relationships` | `athlete_id`, `coach_id` | Export `athlete_id == user_id` or `coach_id == user_id` | Revoke matching records (`status: "revoked"`) without deleting the other user's data |
