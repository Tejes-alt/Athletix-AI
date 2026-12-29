# ATHLETIX AI — Final Security Audit

Date: 2026-12-25

- **Authentication & Sessions**: Argon2id hashing, JWT access/refresh rotation with reuse detection, CSRF cookie validation, `COOKIE_SECURE=true` enforced in production (`docker-compose.prod.yml`).
- **Authorization & Privacy**: RBAC enforced server-side; coach endpoints enforce `access_control.require_coach_athlete_access()`; Research Lab enforces project-level roles and participant consent revocation exclusion; account export & deletion cover Stages 1–6 collections and disk media files.
- **API & Container Security**: `X-Request-ID`, `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Permissions-Policy`, production HSTS; non-root `athletix` container user (`UID 10001`); MongoDB authenticated; ChromaDB isolated on internal Docker network.
- **Input, Upload & AI Safety**: OpenCV video validation & SHA-256 checks; path-traversal guards on disk deletion & streaming; CSV formula-injection neutralization; strict Pydantic validation and prompt-injection filtering across AI Coach, Plan Generator, Biomechanics Coach, and Research Assistant.
- **Remaining External Verification**: Automated dependency CVE scanning (e.g., `pip-audit`, `trivy`) and live TLS certificate deployment should be run in the target production host/CI.

## Open Upstream Advisories (`pip-audit`, 2026-12-29)

`npm audit --audit-level=high` reports **0 vulnerabilities**.

`pip-audit -r backend/requirements.txt` (kept active, unsuppressed, and failing the `security-scan` job in `.github/workflows/ci.yml`) reports 14 advisory rows across 3 packages. Frontend `npm audit` and shell script syntax checks run independently via `if: ${{ !cancelled() }}` without masking a `pip-audit` failure.

As of 2026-12-29, each installed version is the **latest release on PyPI** with **no patched upstream release published**:

| Package | Version & Release Date | Dependency Chain | Advisories | Reachability, Removal Feasibility & Mitigations |
|---|---|---|---|---|
| `pillow` | `13.0.0` (2026-10-16, PyPI latest) | Direct (`pillow==13.0.0` in `backend/requirements.txt`) **and** transitive (`mediapipe==1.5.0` → `matplotlib` → `pillow>=9`) | `CVE-2026-137940` | `ImageMath` integer overflow (`DIV_I`/`MOD_I`, fixed upstream in `13.1.0`, not yet published on PyPI). Only `Image` and `ImageOps` are imported in `backend/app/vision/image_quality.py` (no `ImageMath`), with uploads restricted to JPEG/PNG/WebP (no TIFF), 8 MB limit, `DecompressionBombWarning` as error, 256 px–40 MP bounds, RGB conversion, and 1280×1280 thumbnail. Removing the direct pin alone would **not** remove `pillow` while `mediapipe==1.5.0` depends on `matplotlib`. |
| `chromadb` | `1.5.9` (2026-05-05, PyPI latest) | Direct (`chromadb>=1,<2` in `backend/requirements.txt`) | `PYSEC-2026-311`, `PYSEC-2026-3813`, `PYSEC-2026-3814`, `PYSEC-2026-3815` | Live OSV confirms all four affect `last_affected: 1.5.9` with no `fixed` PyPI release: pre-auth code injection (`PYSEC-2026-311`), cross-tenant arbitrary read/write/update/delete (`PYSEC-2026-3813`), code injection (`PYSEC-2026-3814`), and unscoped RBAC checks in `SimpleRBACAuthorizationProvider` (`PYSEC-2026-3815`). Core vector store for Knowledge Base / RAG retrieval; switching to `chromadb-client` (`1.5.9`) would still require `orjson>=3.9.12` and break CI's `chroma run` server. Mitigated operationally in `docker-compose.prod.yml` by binding ChromaDB solely to the `internal: true` Docker network with no public port exposure. |
| `orjson` | `3.13.0` (2026-10-07, PyPI latest) | Transitive (`chromadb>=1,<2` → `orjson>=3.9.12`; `chromadb-client 1.5.9` also requires `orjson>=3.9.12`) | `PYSEC-2026-4403`, `PYSEC-2026-4404`, `PYSEC-2026-4405`, `PYSEC-2026-4406` | Live OSV confirms no patched PyPI release exists: key substitution on hash collision in `orjson.loads()` (`PYSEC-2026-4403`), heap buffer overflow in `orjson.dumps()` for strings followed by numbers (`PYSEC-2026-4404`), released `memoryview` UAF in `orjson.loads()` (`PYSEC-2026-4405`), and heap buffer overflow closing nested arrays in `orjson.dumps()` (`PYSEC-2026-4406`). Not imported anywhere in `backend/app`, `backend/tests`, or `backend/scripts`; cannot be removed while `chromadb` requires `orjson>=3.9.12`. |

**Policy**: Keep `pip-audit` enabled and unsuppressed. Do not add allowlists, ignores, or `|| true`. Re-run `pip-audit` and upgrade as soon as upstream patched releases are published on PyPI.

**Note on `CVE-2026-137940`**: OSV lookup (`https://api.osv.dev/v1/vulns/CVE-2026-137940`) returned HTTP 404 on 2026-12-29; `pip-audit 2.10.1` flags `pillow 13.0.0` with no `Fix Versions`.
