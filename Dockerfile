# One image for production on Render (render.yaml): Django serves the API, the game
# WebSockets AND the built app, so app and API share one site (S-08: first-party cookies,
# no CORS). The same image runs the Celery worker.
#
#   docker build -t quiz-night .
#
# backend/Dockerfile (API only) stays for docker compose and the VPS setup, where nginx
# serves the app.

# ---------- the app (React) ----------
FROM node:22-alpine AS frontend
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# The app calls the API on its own site under /api.
ENV VITE_API_URL=/api
RUN npm run build

# ---------- Python dependencies ----------
FROM python:3.12-slim AS builder
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
COPY backend/requirements.txt /tmp/requirements.txt
RUN /venv/bin/pip install -r /tmp/requirements.txt

# ---------- runtime ----------
FROM python:3.12-slim AS runtime
ENV PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod \
    FRONTEND_DIST=/app/frontend-dist

RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin app
COPY --from=builder /venv /venv
WORKDIR /app
COPY --chown=app:app backend/ .
COPY --from=frontend --chown=app:app /src/dist /app/frontend-dist

# Static files of the Django admin (no secrets needed: dev settings at build time).
RUN DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py collectstatic --noinput -v0 \
    && chown -R app:app /app/staticfiles

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=2)"
CMD ["sh", "start.sh"]
