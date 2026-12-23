#!/usr/bin/env bash
# Deploys the current main branch (or a given ref) on the server. Run as "quiz":
#
#   cd /opt/quiz-night && bash deploy/deploy.sh            # latest origin/main
#   bash deploy/deploy.sh v1.2.0                            # a tag or commit
#
# Steps: fetch the code → build images tagged with the commit → back up the database →
# migrations (once, before the new version) → collect static files → start the new
# version → wait for /ready through nginx. If it does not become ready, the previous
# images are started again and the script fails (the database is NOT rolled back:
# migrations should be backwards compatible, and the backup is in backups/).

set -euo pipefail
cd "$(dirname "$0")/.."

REF="${1:-origin/main}"
COMPOSE=(docker compose -f docker-compose.prod.yml)
READY_TIMEOUT="${READY_TIMEOUT:-90}"

log() { printf '\n==> %s\n' "$*"; }
env_value() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- | sed 's/[[:space:]]*#.*$//'; }

[[ -f .env ]] || { echo "No .env: cp .env.example .env and fill it in." >&2; exit 1; }
API_DOMAIN="$(env_value API_DOMAIN)"

# The commit of the last successful deploy (written at the end of this script).
previous="$(cat .deployed 2>/dev/null || true)"

log "1/7 Code: ${REF}"
git fetch --quiet --tags origin
git checkout --quiet --detach "${REF}"
commit="$(git rev-parse --short HEAD)"
export IMAGE_TAG="${commit}"
echo "commit ${commit} (running now: ${previous:-nothing})"

log "2/7 Build images quiz-night-*:${IMAGE_TAG}"
"${COMPOSE[@]}" build --pull

log "3/7 Database backup"
"${COMPOSE[@]}" up -d postgres redis
mkdir -p backups
backup="backups/quiz-$(date +%Y%m%d-%H%M%S)-${commit}.sql.gz"
# shellcheck disable=SC2016  # $POSTGRES_* expand inside the container, on purpose
"${COMPOSE[@]}" exec -T postgres sh -c 'pg_dump -U "$POSTGRES_USER" "$POSTGRES_DB"' | gzip >"${backup}"
echo "saved ${backup}"
# shellcheck disable=SC2012  # our own file names, no spaces
ls -1t backups/*.sql.gz | tail -n +15 | xargs -r rm --   # keep the last 14

log "4/7 Migrations (once, before the new version starts)"
"${COMPOSE[@]}" run --rm --no-deps web python manage.py migrate --noinput

log "5/7 Static files of the admin"
"${COMPOSE[@]}" run --rm --no-deps web python manage.py collectstatic --noinput -v0

log "6/7 Start the new version"
"${COMPOSE[@]}" up -d --remove-orphans
# nginx resolves the web replicas at start-up: reload it to see the new containers.
"${COMPOSE[@]}" exec -T nginx nginx -s reload

log "7/7 Health check: https://${API_DOMAIN}/ready (through nginx)"
deadline=$((SECONDS + READY_TIMEOUT))
until curl -fsS --max-time 5 --resolve "${API_DOMAIN}:443:127.0.0.1" "https://${API_DOMAIN}/ready" >/dev/null; do
  if ((SECONDS >= deadline)); then
    echo "Not ready after ${READY_TIMEOUT} s. Last logs:" >&2
    "${COMPOSE[@]}" logs --tail=50 web worker nginx >&2 || true
    if [[ -n "${previous}" ]]; then
      echo "Rolling back to ${previous}" >&2
      git checkout --quiet --detach "${previous}"
      IMAGE_TAG="${previous}" "${COMPOSE[@]}" up -d --remove-orphans
      "${COMPOSE[@]}" exec -T nginx nginx -s reload || true
    fi
    exit 1
  fi
  sleep 3
done

echo "${commit}" >.deployed
docker image prune -f --filter "until=168h" >/dev/null   # untagged layers older than a week
log "Deployed ${commit}. Ready at https://${API_DOMAIN}/ready"
