#!/usr/bin/env bash
# Encrypted backup script for ATHLETIX AI production stack.
# Backs up MongoDB, ChromaDB, video storage, and export storage, encrypts each
# archive with AES-256-CBC (PBKDF2), generates and verifies SHA-256 checksums,
# uploads to configured off-site storage, and applies retention policies.
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
ENV_FILE="${ENV_FILE:-.env}"
DRY_RUN=0

for arg in "$@"; do
  case "$arg" in
    --dry-run) DRY_RUN=1 ;;
    *) echo "Unknown option: $arg" >&2; exit 2 ;;
  esac
done

# Safely load environment file if present without printing values
if [ -f "${ENV_FILE}" ]; then
  set -a
  # shellcheck disable=SC1090
  source "${ENV_FILE}"
  set +a
fi

MONGO_DB="${MONGO_DB:-athletix}"
BACKUP_DIR="${BACKUP_DIR:-./backups}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
BACKUP_MONTHLY_RETENTION_DAYS="${BACKUP_MONTHLY_RETENTION_DAYS:-365}"
BACKUP_OFFSITE_TOOL="${BACKUP_OFFSITE_TOOL:-aws}"
BACKUP_SKIP_OFFSITE="${BACKUP_SKIP_OFFSITE:-0}"

: "${BACKUP_ENCRYPTION_KEY:?BACKUP_ENCRYPTION_KEY is required}"
: "${MONGO_ROOT_USER:?MONGO_ROOT_USER is required}"
: "${MONGO_ROOT_PASSWORD:?MONGO_ROOT_PASSWORD is required}"

if [ "${BACKUP_SKIP_OFFSITE}" != "1" ]; then
  : "${BACKUP_OFFSITE_TARGET:?BACKUP_OFFSITE_TARGET is required (or set BACKUP_SKIP_OFFSITE=1 for local tests)}"
fi

TS="$(date -u +%Y%m%dT%H%M%SZ)"
DAY_OF_MONTH="$(date -u +%d)"
OUT_DIR="${BACKUP_DIR}/${TS}"
if [ "${DAY_OF_MONTH}" = "01" ]; then
  TIER="monthly"
else
  TIER="daily"
fi

discover_volume() {
  local key="$1"
  python3 - "$COMPOSE_FILE" "$key" <<'PYEOF'
import json, subprocess, sys
compose_file, key = sys.argv[1], sys.argv[2]
raw = subprocess.check_output(["docker", "compose", "-f", compose_file, "config", "--format", "json"], text=True)
cfg = json.loads(raw)
vol = cfg.get("volumes", {}).get(key, {})
print(vol.get("name") or f"{cfg.get('name', 'athletix')}_{key}")
PYEOF
}

encrypt_stream() {
  local out_file="$1"
  openssl enc -aes-256-cbc -pbkdf2 -iter 200000 -salt -pass env:BACKUP_ENCRYPTION_KEY -out "${out_file}"
}

if [ "${DRY_RUN}" -eq 1 ]; then
  echo "[DRY-RUN] Backup timestamp=${TS} tier=${TIER} out=${OUT_DIR} db=${MONGO_DB}"
  echo "[DRY-RUN] Would back up: mongodb, chroma_data, videos_data, exports_data"
  echo "[DRY-RUN] Would encrypt with AES-256-CBC PBKDF2 (200000 iter) and verify SHA-256 checksums"
  if [ "${BACKUP_SKIP_OFFSITE}" != "1" ]; then
    echo "[DRY-RUN] Would upload via ${BACKUP_OFFSITE_TOOL} to ${BACKUP_OFFSITE_TARGET}/${TIER}/${TS}"
  else
    echo "[DRY-RUN] Off-site upload skipped (BACKUP_SKIP_OFFSITE=1)"
  fi
  exit 0
fi

CHROMA_VOL="$(discover_volume chroma_data)"
VIDEOS_VOL="$(discover_volume videos_data)"
EXPORTS_VOL="$(discover_volume exports_data)"

mkdir -p "${OUT_DIR}"
chmod 700 "${OUT_DIR}"

echo "Backing up MongoDB (${MONGO_DB})..."
docker compose -f "${COMPOSE_FILE}" exec -T mongo \
  mongodump -u "${MONGO_ROOT_USER}" -p "${MONGO_ROOT_PASSWORD}" \
  --authenticationDatabase admin --db "${MONGO_DB}" --archive --gzip \
  | encrypt_stream "${OUT_DIR}/mongo_${TS}.archive.gz.enc"

backup_volume() {
  local vol="$1"
  local label="$2"
  echo "Backing up volume ${vol} (${label})..."
  docker run --rm -v "${vol}:/data:ro" alpine:3.20 tar czf - -C /data . \
    | encrypt_stream "${OUT_DIR}/${label}_${TS}.tar.gz.enc"
}

backup_volume "${CHROMA_VOL}" "chroma"
backup_volume "${VIDEOS_VOL}" "videos"
backup_volume "${EXPORTS_VOL}" "exports"

echo "Generating and verifying SHA-256 checksums..."
(
  cd "${OUT_DIR}"
  sha256sum *.enc > "checksums_${TS}.sha256"
  sha256sum -c "checksums_${TS}.sha256"
)

cat > "${OUT_DIR}/manifest_${TS}.json" <<EOF
{
  "timestamp": "${TS}",
  "tier": "${TIER}",
  "mongo_db": "${MONGO_DB}",
  "volumes": {
    "chroma": "${CHROMA_VOL}",
    "videos": "${VIDEOS_VOL}",
    "exports": "${EXPORTS_VOL}"
  },
  "cipher": "aes-256-cbc-pbkdf2-iter200000"
}
EOF

if [ "${BACKUP_SKIP_OFFSITE}" != "1" ]; then
  DEST="${BACKUP_OFFSITE_TARGET%/}/${TIER}/${TS}"
  echo "Uploading encrypted backup to ${DEST} via ${BACKUP_OFFSITE_TOOL}..."
  case "${BACKUP_OFFSITE_TOOL}" in
    aws)
      aws s3 cp "${OUT_DIR}" "${DEST}" --recursive --sse AES256
      ;;
    rclone)
      rclone copy "${OUT_DIR}" "${DEST}"
      ;;
    *)
      echo "ERROR: Unsupported BACKUP_OFFSITE_TOOL: ${BACKUP_OFFSITE_TOOL}" >&2
      exit 1
      ;;
  esac
fi

echo "Applying local retention policies (${BACKUP_RETENTION_DAYS}d daily / ${BACKUP_MONTHLY_RETENTION_DAYS}d monthly)..."
find "${BACKUP_DIR}" -maxdepth 1 -type d -name "20*Z" -mtime +"${BACKUP_RETENTION_DAYS}" | while read -r dir; do
  if [ -f "${dir}"/manifest_*.json ] && grep -q '"tier": "monthly"' "${dir}"/manifest_*.json; then
    continue
  fi
  rm -rf "${dir}"
done
find "${BACKUP_DIR}" -maxdepth 1 -type d -name "20*Z" -mtime +"${BACKUP_MONTHLY_RETENTION_DAYS}" -exec rm -rf {} +

echo "Backup completed and verified: ${OUT_DIR}"
