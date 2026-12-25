# ATHLETIX AI — Final Security Sign-Off

| Control | Status | Evidence |
| :--- | :--- | :--- |
| Non-root backend container | **PASS** | `backend/Dockerfile` creates and runs as `athletix` (UID/GID `10001`). |
| TLS termination & transport security | **PASS (config) / BLOCKED (live)** | `frontend/nginx.prod.conf` enforces TLS 1.2/1.3, modern ECDHE ciphers, `ssl_session_tickets off`, HSTS `max-age=31536000; includeSubDomains`, and HTTP→HTTPS `301` redirect (except ACME challenge). |
| Secure cookie flags | **PASS (config) / BLOCKED (live)** | `docker-compose.prod.yml` sets `COOKIE_SECURE=true`, `COOKIE_SAMESITE=lax`, `APP_ENV=production`. |
| Forwarded header handling | **PASS** | Nginx sets `Host`, `X-Real-IP`, `X-Forwarded-For`, `X-Forwarded-Proto`, `X-Forwarded-Host`; backend runs Uvicorn with `--proxy-headers` behind isolated `internal` network. |
| Least-privilege MongoDB credentials | **PASS (config) / BLOCKED (live)** | `MONGO_ROOT_USER`/`MONGO_ROOT_PASSWORD` separated from `MONGO_APP_USER`/`MONGO_APP_PASSWORD` (`readWrite` on `MONGO_DB` only, `authSource=${MONGO_DB}`). `infra/mongo/ensure-app-user.sh` enforces distinct usernames. |
| Network isolation | **PASS** | Only `frontend` (`80:80`, `443:443`) joins `public`. `backend`, `video-worker`, `mongo`, and `chroma` stay on `internal: true`. |
| Security response headers | **PASS** | `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, and production-only HSTS in `app/main.py` and `nginx.prod.conf`. |
| Backup encryption & integrity | **PASS (OpenSSL) / BLOCKED (off-site)** | AES-256-CBC PBKDF2 (`-iter 200000`, salted) + SHA-256 verification before decryption; tamper test fails checksum cleanly. |
| Restore destructive safeguard | **PASS** | `scripts/restore.sh` defaults to isolated DB/volumes and refuses live overwrite without `--confirm-destructive-restore`. |
| MediaPipe model provenance & checksum | **PASS** | `4eaa5eb7a98365221087693fcc286334cf0858e2eb6e15b506aa4a7ecdcec4ad` confirmed against Google `mediapipe-samples` `download_models.sh` and `litert-community/MediaPipe-PoseLandmarker-Full`. |
| Dependency vulnerability scanning | **PASS (CI wired) / BLOCKED (local)** | `pip-audit` and `npm audit --audit-level=high` configured in `.github/workflows/ci.yml` `security-scan` job. |
| No committed secrets | **PASS** | `.env` excluded from release archive; `.env.prod.example` uses placeholders only. |
