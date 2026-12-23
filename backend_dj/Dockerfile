# Production image of the Django backend (API + WebSockets; the same image runs Celery).
#
#   docker build -t quiz-night-backend backend_dj
#
# Two stages: "builder" installs the dependencies into a virtualenv, "runtime" copies
# only that virtualenv and the code. No compilers or pip caches end up in the image.

# ---------- builder ----------
FROM python:3.12-slim AS builder

ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN python -m venv /venv
COPY requirements.txt /tmp/requirements.txt
RUN /venv/bin/pip install -r /tmp/requirements.txt

# ---------- runtime ----------
FROM python:3.12-slim AS runtime

ENV PATH=/venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod

# A user with no login shell and no sudo: a bug in the app cannot touch the system.
RUN useradd --system --uid 10001 --create-home --shell /usr/sbin/nologin app

COPY --from=builder /venv /venv
WORKDIR /app
COPY --chown=app:app . .

# Static files of the Django admin, collected at build time (dev settings: no secrets
# are needed for this and none end up in the image). nginx serves them in production.
RUN DJANGO_SETTINGS_MODULE=config.settings.dev python manage.py collectstatic --noinput -v0 \
    && chown -R app:app /app/staticfiles

USER app
EXPOSE 8000

# Liveness: is the process answering? (/ready also checks Postgres and Redis.)
HEALTHCHECK --interval=30s --timeout=3s --start-period=15s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\", \"8000\")}/health', timeout=2)"

CMD ["sh", "start.sh"]
