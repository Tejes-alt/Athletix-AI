#!/usr/bin/env bash
# Idempotently create or reconcile the least-privilege MongoDB application user
# on an EXISTING persistent MongoDB volume without dropping data.
set -euo pipefail

COMPOSE_FILE="${COMPOSE_FILE:-docker-compose.prod.yml}"
MONGO_DB="${MONGO_DB:-athletix}"

: "${MONGO_ROOT_USER:?MONGO_ROOT_USER is required}"
: "${MONGO_ROOT_PASSWORD:?MONGO_ROOT_PASSWORD is required}"
: "${MONGO_APP_USER:?MONGO_APP_USER is required}"
: "${MONGO_APP_PASSWORD:?MONGO_APP_PASSWORD is required}"

if [ "${MONGO_APP_USER}" = "${MONGO_ROOT_USER}" ]; then
  echo "ERROR: MONGO_APP_USER must be distinct from MONGO_ROOT_USER." >&2
  exit 1
fi

docker compose -f "${COMPOSE_FILE}" exec -T \
  -e MONGO_DB="${MONGO_DB}" \
  -e MONGO_APP_USER="${MONGO_APP_USER}" \
  -e MONGO_APP_PASSWORD="${MONGO_APP_PASSWORD}" \
  mongo mongosh \
    -u "${MONGO_ROOT_USER}" \
    -p "${MONGO_ROOT_PASSWORD}" \
    --authenticationDatabase admin \
    --quiet <<'EOF'
const appDbName = process.env.MONGO_DB || "athletix";
const appUser = process.env.MONGO_APP_USER;
const appPassword = process.env.MONGO_APP_PASSWORD;
const appDb = db.getSiblingDB(appDbName);

if (appDb.getUser(appUser)) {
  appDb.updateUser(appUser, {
    pwd: appPassword,
    roles: [{ role: "readWrite", db: appDbName }],
  });
  print(`Updated least-privilege user '${appUser}' on '${appDbName}'.`);
} else {
  appDb.createUser({
    user: appUser,
    pwd: appPassword,
    roles: [{ role: "readWrite", db: appDbName }],
  });
  print(`Created least-privilege user '${appUser}' on '${appDbName}'.`);
}
EOF
