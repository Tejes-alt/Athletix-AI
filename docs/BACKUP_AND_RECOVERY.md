# ATHLETIX AI — Encrypted Backup & Recovery Guide

Automated scripts live at `scripts/backup.sh` and `scripts/restore.sh`. Both safely load `.env`, use `set -euo pipefail`, and never print secret values.

## 1. Create an Encrypted Backup
Covers **MongoDB** (`MONGO_DB`), **ChromaDB** (`chroma_data`), **video storage** (`videos_data`), and **export storage** (`exports_data`):
```bash
./scripts/backup.sh --dry-run   # Preview without touching volumes
./scripts/backup.sh             # Execute backup, encrypt, checksum, upload, retain
```
What it does:
1. Discovers actual Docker Compose volume names via `docker compose config --format json`.
2. Streams `mongodump` (using separate `MONGO_ROOT_USER`/`MONGO_ROOT_PASSWORD`) and volume tar archives through `openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BACKUP_ENCRYPTION_KEY`.
3. Writes and immediately verifies `checksums_<TS>.sha256` and `manifest_<TS>.json`.
4. Uploads recursively to `BACKUP_OFFSITE_TARGET` using `aws s3 cp --sse AES256` or `rclone copy` (skipped only when `BACKUP_SKIP_OFFSITE=1` is explicitly set).
5. Applies retention policies (`BACKUP_RETENTION_DAYS=30` daily, `BACKUP_MONTHLY_RETENTION_DAYS=365` monthly snapshots created on day `01`).

## 2. Restore Into an Isolated Environment (Safe Default)
```bash
./scripts/restore.sh --backup-dir ./backups/20261225T000000Z --dry-run
./scripts/restore.sh --backup-dir ./backups/20261225T000000Z \
  --target-db athletix_restore_verify \
  --volume-prefix athletix_restore_verify
```
Verifies SHA-256 checksums **before** decrypting, restores into isolated database/volumes, then prints MongoDB collection counts, index counts, and restored file counts across ChromaDB, videos, and exports.

## 3. Destructive Restore Safeguard
`scripts/restore.sh` refuses to drop/overwrite the live production database unless `--confirm-destructive-restore` is explicitly provided:
```bash
./scripts/restore.sh --backup-dir ./backups/20261225T000000Z --confirm-destructive-restore
```
After a live restore, it checks `http://localhost:8000/health/ready` inside the `backend` container.
