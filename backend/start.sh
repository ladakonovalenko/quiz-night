#!/bin/sh
# Production entrypoint of the web container.
#
# RUN_MIGRATIONS=1  apply Django migrations before starting (hosts without a pre-deploy
#                   step, e.g. Render). With several instances (docker-compose.prod.yml)
#                   deploy/deploy.sh migrates once instead, before the new version starts.
# PORT              set by the hosting platform; 8000 by default.
set -e

# Production variables, checked by name before anything touches the database: on a
# problem the start fails, the logs list what to fix, the running version stays.
python -m common.env_check

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Applying database migrations..."
  python manage.py migrate --noinput
fi

# No --proxy-headers: the app reads X-Forwarded-For itself (TRUSTED_PROXY_HOPS).
# Logging comes from Django's LOGGING (LOG_FORMAT=json in production).
exec uvicorn config.asgi:application --host 0.0.0.0 --port "${PORT:-8000}" --no-server-header
