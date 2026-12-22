#!/bin/sh
# Production entrypoint (used by the Dockerfile).
#
# RUN_MIGRATIONS=1  apply Alembic migrations before starting. Use it where the host has
#                   no separate pre-deploy step (e.g. Render's free instance type).
#                   With several instances, run migrations once in a pre-deploy step instead.
# PORT              set by the hosting platform; 8000 locally.
set -e

if [ "${RUN_MIGRATIONS:-0}" = "1" ]; then
  echo "Applying database migrations..."
  alembic upgrade head
fi

# exec: uvicorn replaces this shell, so it receives SIGTERM from the platform directly
# and can close WebSockets and stop question timers gracefully.
# No --proxy-headers: uvicorn would take the LEFT-most X-Forwarded-For entry, which the
# client controls. The app reads the header itself (TRUSTED_PROXY_HOPS, see app/config.py).
exec uvicorn app.main:app \
  --host 0.0.0.0 \
  --port "${PORT:-8000}"
