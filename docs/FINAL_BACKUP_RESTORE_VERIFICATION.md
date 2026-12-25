# ATHLETIX AI — Final Backup & Restore Verification

## Implemented Scripts
- `scripts/backup.sh` (executable, `bash -n` **PASS**, `--dry-run` **PASS**):
  - Safely loads `.env` without printing secrets.
  - Discovers actual Compose volume names via `docker compose config --format json`.
  - Backs up **MongoDB** (`MONGO_DB`), **ChromaDB** (`chroma_data`), **video storage** (`videos_data`), and **export storage** (`exports_data`).
  - Encrypts all 4 archives with `openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BACKUP_ENCRYPTION_KEY`.
  - Generates `checksums_<TS>.sha256` and `manifest_<TS>.json`, then verifies checksums immediately.
  - Uploads recursively via `aws s3 cp --sse AES256` or `rclone copy` unless `BACKUP_SKIP_OFFSITE=1` is explicitly set.
  - Applies local retention (`BACKUP_RETENTION_DAYS=30` daily, `BACKUP_MONTHLY_RETENTION_DAYS=365` monthly on day `01`).
- `scripts/restore.sh` (executable, `bash -n` **PASS**, `--dry-run` **PASS**):
  - Defaults to **isolated restoration** (`--target-db` and `--volume-prefix`).
  - Refuses destructive live overwrite unless `--confirm-destructive-restore` is passed.
  - Verifies SHA-256 checksums **before** decrypting.
  - Verifies restored MongoDB collections/document counts/indexes, volume file counts, and (for live restore) `/health/ready`.

## Executed Verification Matrix
| Check | Status | Evidence |
| :--- | :--- | :--- |
| Script syntax (`bash -n`) | **PASS** | `backup.sh`, `restore.sh`, and `infra/mongo/ensure-app-user.sh` exit 0. |
| `backup.sh --dry-run` & `restore.sh --dry-run` | **PASS** | Executed in `tests/test_production_signoff.py`. |
| OpenSSL AES-256-CBC PBKDF2 roundtrip | **PASS** | Identical plaintext bytes recovered in `tests/test_production_signoff.py`. |
| SHA-256 tamper rejection | **PASS** | Single-bit flip causes `sha256sum -c` non-zero exit. |
| Live `mongodump` / isolated `mongorestore` | **BLOCKED** | Docker and `mongod` unavailable in sandbox. Automated in CI `backup-restore-test` job. |
| Off-site S3 / rclone upload | **BLOCKED** | `aws`/`rclone` CLIs and bucket credentials unavailable in sandbox. |
