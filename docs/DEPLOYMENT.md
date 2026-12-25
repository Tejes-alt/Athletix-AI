# ATHLETIX AI — Production Deployment Guide

## Architecture Summary
- **Single TLS architecture**: Nginx inside the `frontend` container terminates TLS directly on port `443` (`frontend/nginx.prod.conf`), serving TLS 1.2/1.3, HSTS, security headers, and forwarding `X-Forwarded-Proto`, `X-Forwarded-For`, `X-Real-IP`, and `X-Forwarded-Host` to `backend:8000` over the isolated `internal` Docker network.
- **HTTP port 80**: Serves only `/.well-known/acme-challenge/` for Let's Encrypt renewal and redirects all other traffic to `https://` (`301`).
- **Backend proxy trust**: `backend` runs Uvicorn with `--proxy-headers --forwarded-allow-ips="${FORWARDED_ALLOW_IPS:-*}"` (reachable only inside the isolated `internal` network from `frontend`).
- **Cookies**: `COOKIE_SECURE=true` and `COOKIE_SAMESITE=lax` are enforced in production Compose.
- **Least-privilege MongoDB**: `MONGO_ROOT_USER` / `MONGO_ROOT_PASSWORD` are strictly separated from `MONGO_APP_USER` / `MONGO_APP_PASSWORD`. `backend` and `video-worker` authenticate with `authSource=${MONGO_DB}` and hold only `readWrite` on `${MONGO_DB}`.

## 1. Environment & Certificates
```bash
cp .env.prod.example .env
cp backend/.env.example backend/.env
mkdir -p infra/certs infra/certbot-webroot
```
Populate strong distinct secrets in `.env` and `backend/.env` (including `APP_ENV=production`, `JWT_SECRET_KEY`, `MONGO_ROOT_USER`, `MONGO_ROOT_PASSWORD`, `MONGO_APP_USER`, `MONGO_APP_PASSWORD`, `OLLAMA_BASE_URL`, `EMBEDDING_MODEL=nomic-embed-text`, `CORS_ORIGINS`, `FRONTEND_BASE_URL`, and `BACKUP_ENCRYPTION_KEY`). Never commit real secrets.

Place `fullchain.pem` and `privkey.pem` inside `TLS_CERTS_DIR` (`./infra/certs` by default). For Let's Encrypt:
```bash
certbot certonly --webroot -w ./infra/certbot-webroot -d your-domain.example
cp /etc/letsencrypt/live/your-domain.example/{fullchain.pem,privkey.pem} ./infra/certs/
```

## 2. Validate, Build, and Start
```bash
docker compose -f docker-compose.prod.yml config --quiet
docker compose -f docker-compose.prod.yml up --build -d
docker compose -f docker-compose.prod.yml ps
```
On **new** MongoDB volumes, `infra/mongo/init-app-user.js` runs automatically via `/docker-entrypoint-initdb.d/`.
On **existing** persistent MongoDB volumes, run:
```bash
./infra/mongo/ensure-app-user.sh
```

## 3. Public & Internal Health Checks
Backend is NOT published on host port `8000`. Use the public HTTPS proxy routes:
```bash
# Public liveness (HTTP 200)
curl -sf https://your-domain.example/health/live

# Public readiness (HTTP 200 only when MongoDB, ChromaDB, Ollama embedding model, and ingestion worker are healthy; otherwise 503)
curl -i https://your-domain.example/health/ready

# Verify HTTP -> HTTPS redirect (expect 301)
curl -sI http://your-domain.example/health/live | head -n 5

# Internal container checks
docker compose -f docker-compose.prod.yml exec backend \
  python -c "import urllib.request as u; print(u.urlopen('http://localhost:8000/health/live').read().decode())"
docker compose -f docker-compose.prod.yml exec backend \
  python -c "import urllib.request as u; print(u.urlopen('http://localhost:8000/health/ready').read().decode())"
```

## 4. Certificate Renewal
Schedule via cron or systemd timer:
```bash
certbot renew --webroot -w /path/to/infra/certbot-webroot --deploy-hook \
  "cp /etc/letsencrypt/live/your-domain.example/{fullchain.pem,privkey.pem} /path/to/infra/certs/ && docker compose -f /path/to/docker-compose.prod.yml exec frontend nginx -s reload"
```

## 5. Rollback Procedure
1. Check out the previous verified release archive.
2. Restore the encrypted backup into an isolated DB first (`scripts/restore.sh`) and verify before any destructive swap.
3. Run `docker compose -f docker-compose.prod.yml up --build -d`.
4. Confirm `https://your-domain.example/health/ready` returns HTTP 200.
