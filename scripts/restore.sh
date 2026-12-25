#!/usr/bin/env bash
# Encrypted restore script for ATHLETIX AI production backups.
# Defaults to isolated restoration; destructive restoration against the active
# production database requires --confirm-destructive-restore.
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env}"
BACKUP_PATH=""
TARGET_DB=""
VOLUME_PREFIX=""
ISOLATED=1
CONFIRM_DESTRUCTIVE=0
DRY_RUN=0

while [ "$#" -gt 0 ]; do
  case "$1" in
    --backup-dir) BACKUP_PATH="$2"; shift 2 ;;
    --target-db) TARGET_DB="$2"; shift 2 ;;
    --volume-prefix) VOLUME_PREFIX="$2"; shift 2 ;;
    --confirm-destructive-restore) CONFIRM_DESTRUCTIVE=1; ISOLATED=0; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    *) echo "Unknown argument: $1" >&2; exit 2 ;;
  esac
done

if [ -f "${ENV_FILE}" ]; then
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
fi

: "${BACKUP_PATH:?--backup-dir is required}"
: "${BACKUP_ENCRYPTION_KEY:?BACKUP_ENCRYPTION_KEY is required}"
: "${MONGO_ROOT_USER:?MONGO_ROOT_USER is required}"
: "${MONGO_ROOT_PASSWORD:?MONGO_ROOT_PASSWORD is required}"

MONGO_DB="${MONGO_DB:-athletix}"

if [ "${ISOLATED}" -eq 1 ]; then
  TS_SUFFIX="$(date -u +%Y%m%d%H%M%S)"
  TARGET_DB="${TARGET_DB:-${MONGO_DB}_restore_${TS_SUFFIX}}"
  VOLUME_PREFIX="${VOLUME_PREFIX:-athletix_restore_${TS_SUFFIX}}"
else
  if [ "${CONFIRM_DESTRUCTIVE}" -ne 1 ]; then
    echo "ERROR: Refusing destructive restore without --confirm-destructive-restore." >&2
    exit 1
  fi
  TARGET_DB="${TARGET_DB:-${MONGO_DB}}"
fi

if [ ! -d "${BACKUP_PATH}" ]; then
  echo "ERROR: Backup directory not found: ${BACKUP_PATH}" >&2
  exit 1
fi

CHECKSUM_FILE="$(ls "${BACKUP_PATH}"/checksums_*.sha256 | head -n 1)"
MONGO_ENC="$(ls "${BACKUP_PATH}"/mongo_*.archive.gz.enc | head -n 1)"
CHROMA_ENC="$(ls "${BACKUP_PATH}"/chroma_*.tar.gz.enc | head -n 1)"
VIDEOS_ENC="$(ls "${BACKUP_PATH}"/videos_*.tar.gz.enc | head -n 1)"
EXPORTS_ENC="$(ls "${BACKUP_PATH}"/exports_*.tar.gz.enc | head -n 1)"

echo "Verifying SHA-256 checksums before decryption..."
(cd "${BACKUP_PATH}" && sha256sum -c "$(basename "${CHECKSUM_FILE}")")

if [ "${DRY_RUN}" -eq 1 ]; then
  echo "[DRY-RUN] Checksums valid for ${BACKUP_PATH}"
  echo "[DRY-RUN] Would restore MongoDB to '${TARGET_DB}' (isolated=${ISOLATED})"
  echo "[DRY-RUN] Would restore ChromaDB, videos, and exports to prefix '${VOLUME_PREFIX:-compose-default}'"
  exit 0
fi

decrypt_stream() {
  local in_file="$1"
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 200000 -pass env:BACKUP_ENCRYPTION_KEY -in "${in_file}"
}

echo "Restoring MongoDB archive into database '${TARGET_DB}'..."
DROP_FLAG=""
if [ "${CONFIRM_DESTRUCTIVE}" -eq 1 ]; then
  DROP_FLAG="--drop"
fi
decrypt_stream "${MONGO_ENC}" | docker compose -f "${COMPOSE_FILE}" exec -T mongo \
  mongorestore -u "${MONGO_ROOT_USER}" -p "${MONGO_ROOT_PASSWORD}" \
  --authenticationDatabase admin \
  --nsFrom="${MONGO_DB}.*" --nsTo="${TARGET_DB}.*" \
  --archive --gzip ${DROP_FLAG}

restore_volume() {
  local enc_file="$1"
  local vol_name="$2"
  echo "Restoring encrypted volume archive to '${vol_name}'..."
  docker volume create "${vol_name}" >/dev/null
  decrypt_stream "${enc_file}" | docker run --rm -i -v "${vol_name}:/data" alpine:3.20 tar xzf - -C /data
}

if [ -n "${VOLUME_PREFIX}" ]; then
  restore_volume "${CHROMA_ENC}" "${VOLUME_PREFIX}_chroma_data"
  restore_volume "${VIDEOS_ENC}" "${VOLUME_PREFIX}_videos_data"
  restore_volume "${EXPORTS_ENC}" "${VOLUME_PREFIX}_exports_data"
  VIDEOS_CHECK_VOL="${VOLUME_PREFIX}_videos_data"
  EXPORTS_CHECK_VOL="${VOLUME_PREFIX}_exports_data"
  CHROMA_CHECK_VOL="${VOLUME_PREFIX}_chroma_data"
else
  discover_volume() {
    python3 - "$COMPOSE_FILE" "$1" <<'PYEOF'
import json, subprocess, sys
cfg = json.loads(subprocess.check_output(["docker", "compose", "-f", sys.argv[1], "config", "--format", "json"], text=True))
print(cfg.get("volumes", {}).get(sys.argv[2], {}).get("name") or f"{cfg.get('name', 'athletix')}_{sys.argv[2]}")
PYEOF
  }
  CHROMA_CHECK_VOL="$(discover_volume chroma_data)"
  VIDEOS_CHECK_VOL="$(discover_volume videos_data)"
  EXPORTS_CHECK_VOL="$(discover_volume exports_data)"
  restore_volume "${CHROMA_ENC}" "${CHROMA_CHECK_VOL}"
  restore_volume "${VIDEOS_ENC}" "${VIDEOS_CHECK_VOL}"
  restore_volume "${EXPORTS_ENC}" "${EXPORTS_CHECK_VOL}"
fi

echo "Verifying restored MongoDB indexes and representative counts in '${TARGET_DB}'..."
docker compose -f "${COMPOSE_FILE}" exec -T mongo mongosh \
  -u "${MONGO_ROOT_USER}" -p "${MONGO_ROOT_PASSWORD}" --authenticationDatabase admin --quiet \
  --eval "const d = db.getSiblingDB('${TARGET_DB}'); const cols = d.getCollectionNames(); print('collections:', cols.length); cols.forEach(c => print(' ', c, 'docs=', d[c].countDocuments(), 'indexes=', d[c].getIndexes().length));"

for pair in "chroma:${CHROMA_CHECK_VOL}" "videos:${VIDEOS_CHECK_VOL}" "exports:${EXPORTS_CHECK_VOL}"; do
  label="${pair%%:*}"
  vol="${pair#*:}"
  cnt="$(docker run --rm -v "${vol}:/data:ro" alpine:3.20 sh -c 'find /data -type f | wc -l')"
  echo "Restored ${label} volume '${vol}' file count: ${cnt}"
done

if [ "${ISOLATED}" -eq 0 ]; then
  echo "Verifying application readiness after live restore..."
  docker compose -f "${COMPOSE_FILE}" exec -T backend \
    python -c "import urllib.request as u; print(u.urlopen('http://localhost:8000/health/ready').read().decode())"
fi

echo "Restore verification complete (target_db=${TARGET_DB}, isolated=${ISOLATED})."
