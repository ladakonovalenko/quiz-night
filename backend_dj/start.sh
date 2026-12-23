#!/bin/sh
# Production entrypoint.
#
# RUN_MIGRATIONS=1  apply Django migrations before starting (hosts without a
#                   pre-deploy step). With several instances, migrate once instead.
# PORT              set by the hosting platform; 8000 locally.
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Applying database migrations..."
  python manage.py migrate --noinput
fi

# No --proxy-headers: the app reads X-Forwarded-For itself (TRUSTED_PROXY_HOPS).
exec uvicorn config.asgi:application --host 0.0.0.0 --port "${PORT:-8000}"
