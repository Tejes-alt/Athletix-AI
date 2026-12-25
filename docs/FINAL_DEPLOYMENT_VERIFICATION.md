# ATHLETIX AI — Final Deployment Verification

## Chosen TLS Architecture
**Nginx TLS termination inside the `frontend` container** (`frontend/nginx.prod.conf` mounted read-only in `docker-compose.prod.yml`). Port `443` is actively configured with `listen 443 ssl http2;`, certificates mounted at `/etc/nginx/certs/{fullchain.pem,privkey.pem}`, ACME webroot mounted at `/var/www/certbot`, and HTTP `80` redirecting all non-ACME traffic to HTTPS (`301`). No unused port is published.

## Health-Check Routing
- Public liveness: `https://<domain>/health/live` → proxies to `http://backend:8000/health/live` (HTTP 200).
- Public readiness: `https://<domain>/health/ready` → proxies to `http://backend:8000/health/ready` (HTTP 200 only when MongoDB, ChromaDB, Ollama embedding model, and ingestion worker are healthy; HTTP 503 otherwise).
- Public API: `https://<domain>/api/...` → proxies to `http://backend:8000/api/...`.
- Previously incorrect `/api/v1/health/live` reference in `docs/DEPLOYMENT.md` has been removed and corrected.

## MongoDB Least-Privilege Provisioning
- **New volumes**: `infra/mongo/init-app-user.js` mounted at `/docker-entrypoint-initdb.d/01-init-app-user.js:ro` creates `MONGO_APP_USER` with `readWrite` on `MONGO_DB` only.
- **Existing persistent volumes**: `./infra/mongo/ensure-app-user.sh` idempotently creates or updates `MONGO_APP_USER` using `MONGO_ROOT_USER`/`MONGO_ROOT_PASSWORD` without dropping data.
- **App connectivity**: `backend` and `video-worker` authenticate with `authSource=${MONGO_DB}`. `app/database/connections.py::mongo_ok()` pings `client[s.mongo_db]` rather than `admin`.

## Deployment Verification Status in Sandbox
| Check | Status | Notes |
| :--- | :--- | :--- |
| `docker-compose.prod.yml` YAML parse | **PASS** | Validated with PyYAML. |
| `frontend/nginx.prod.conf` assertions | **PASS** | Verified via `test_production_signoff.py`. |
| `docker compose -f docker-compose.prod.yml config` | **BLOCKED** | Docker CLI not installed in sandbox. Run in CI `compose-validate` job. |
| Production image builds (`backend`, `frontend`) | **BLOCKED** | Docker daemon unavailable. Run in CI `docker-build` job. |
| Full stack startup, HTTPS access & refresh cookie test | **BLOCKED** | Docker daemon unavailable. Run in CI `prod-smoke` job. |
| Live Ollama embedding model check | **BLOCKED** | Ollama unavailable in sandbox. |
| Live video-worker startup & job processing | **BLOCKED** | Requires live MongoDB + Docker stack. |
