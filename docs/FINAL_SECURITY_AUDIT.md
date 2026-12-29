# ATHLETIX AI — Final Security Audit

Date: 2026-12-25

- **Authentication & Sessions**: Argon2id hashing, JWT access/refresh rotation with reuse detection, CSRF cookie validation, `COOKIE_SECURE=true` enforced in production (`docker-compose.prod.yml`).
- **Authorization & Privacy**: RBAC enforced server-side; coach endpoints enforce `access_control.require_coach_athlete_access()`; Research Lab enforces project-level roles and participant consent revocation exclusion; account export & deletion cover Stages 1–6 collections and disk media files.
- **API & Container Security**: `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, production HSTS; non-root `athletix` container user (`UID 10001`); MongoDB authenticated; ChromaDB isolated on internal Docker network.
- **Input, Upload & AI Safety**: OpenCV video validation & SHA-256 checks; path-traversal guards on disk deletion & streaming; CSV formula-injection neutralization; strict Pydantic validation and prompt-injection filtering across AI Coach, Plan Generator, Biomechanics Coach, and Research Assistant.
- **Remaining External Verification**: Automated dependency CVE scanning (e.g., `pip-audit`, `trivy`) and live TLS certificate deployment should be run in the target production host/CI.

## Open Upstream Advisories (`pip-audit`, 2026-12-29)

`npm audit --audit-level=high` reports **0 vulnerabilities**.

`pip-audit -r backend/requirements.txt` (kept active and unsuppressed in `.github/workflows/ci.yml`) reports 14 advisory rows across 3 packages. As of 2026-12-29, each installed version is the **latest release on PyPI** with **no patched upstream release published**:

| Package | Version (PyPI Latest) | Direct / Transitive | Advisories | Reachability & Current Mitigations |
|---|---|---|---|---|
| `pillow` | `13.0.0` | Direct (`backend/requirements.txt`) | `CVE-2026-137940` | Used only in `backend/app/vision/image_quality.py` for JPEG/PNG/WebP uploads with 8 MB limit, declared MIME/format match, `DecompressionBombWarning` raised as error, 256 px–40 MP bounds, RGB conversion, and 1280×1280 thumbnail. |
| `chromadb` | `1.5.9` | Direct (`backend/requirements.txt`) | `PYSEC-2026-311` (×2), `PYSEC-2026-3813`, `PYSEC-2026-3814`, `PYSEC-2026-3815` | Pre-auth code injection & RBAC/tenant scoping issues. Mitigated operationally in `docker-compose.prod.yml` by binding ChromaDB solely to the internal Docker network (`internal: true`) with no public port exposure. |
| `orjson` | `3.13.0` | Transitive (not imported in `backend/app`) | `PYSEC-2026-4403` (×2), `PYSEC-2026-4404` (×2), `PYSEC-2026-4405` (×2), `PYSEC-2026-4406` (×2) | Hash-collision, buffer-overflow, and memoryview UAF advisories affecting up to `3.13.0`; no direct application calls to `orjson.loads()`/`orjson.dumps()`. |

**Policy**: Do not suppress `pip-audit`, add allowlists, or use `|| true`. Re-run `pip-audit` and upgrade once upstream patched releases are published on PyPI.
