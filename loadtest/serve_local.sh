#!/bin/sh
# Two production-settings instances (127.0.0.1:8011, :8012) behind nginx (:8080 both,
# :8081 one), on a fresh database, for loadtest/run_matrix.py. Linux or macOS, no Docker.
#
#   createdb quiz_load   (owned by the user in LOAD_DATABASE_URL)
#   . backend/.venv/bin/activate    # the backend's dependencies
#   sh loadtest/serve_local.sh
#   python loadtest/run_matrix.py --out results/$(date +%F) --runs 3
#
# Secrets are random per run and never written to disk. Every "phone" comes from one IP,
# so the per-IP limits are raised; SSL_REDIRECT is off because nginx here is plain HTTP.
set -eu
cd "$(dirname "$0")/.."
ROOT=$PWD
pkill -f "uvicorn config.asgi:application --port 801" 2>/dev/null || true
nginx -s stop -c "$ROOT/loadtest/nginx-local.conf" 2>/dev/null || true
sleep 1

random() { python3 -c "import secrets; print(secrets.token_urlsafe(48))"; }
export APP_ENV=prod DJANGO_SETTINGS_MODULE=config.settings.prod STATE_STORE=redis
export DATABASE_URL="${LOAD_DATABASE_URL:-postgresql://quiz:quiz@localhost:5432/quiz_load}"
export REDIS_URL="${LOAD_REDIS_URL:-redis://localhost:6379/0}" REDIS_PREFIX=load
export JWT_SECRET="$(random)" DJANGO_SECRET_KEY="$(random)"
export ALLOWED_HOSTS=localhost,127.0.0.1 FRONTEND_ORIGIN=http://localhost:5173
export TRUSTED_PROXY_HOPS=1 SSL_REDIRECT=false DB_POOL_SIZE=10
export REST_JOIN_PER_MINUTE=100000 REST_AUTH_PER_MINUTE=1000 WS_HANDSHAKES_PER_MINUTE=100000

cd backend
python manage.py migrate --noinput -v0
for port in 8011 8012; do
  INSTANCE_NAME="web$port" nohup uvicorn config.asgi:application --port "$port" \
    --log-level warning > "/tmp/quiz-load-$port.log" 2>&1 &
done
sleep 5
nginx -c "$ROOT/loadtest/nginx-local.conf"
sleep 1
curl -fsS http://localhost:8080/health && echo
echo "Ready: :8080 (two instances), :8081 (one). Logs: /tmp/quiz-load-801[12].log"
