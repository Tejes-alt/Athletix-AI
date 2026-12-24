# API

Implemented. Interactive schema at `/docs` when the backend runs.

- `GET /health`
- `GET /api/v1/sports`, `GET /api/v1/athletes/me`
- `POST /api/v1/analysis/upload`, `POST /api/v1/analysis/squat`
- `GET /api/v1/analysis/history`, `GET|DELETE /api/v1/analysis/{id}`
- `POST /api/v1/coach/chat`, `POST /api/v1/coach/explain/{assessment_id}`
- `GET /api/v1/coach/conversations?limit&skip`, `GET|DELETE /api/v1/coach/conversations/{id}` (`skip` counts back from newest)
- `GET /api/v1/coach/providers`
- `GET /api/v1/usage?provider&model&status&start&end&limit&skip`, `GET /api/v1/usage/summary` (same filters; `start` inclusive, `end` exclusive, naive times are UTC)

Planned: auth, comparisons, training, progress, knowledge.
