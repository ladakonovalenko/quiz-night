"""Shared Django settings. Values come from common.app_settings.AppSettings (env + .env)."""

from datetime import timedelta
from pathlib import Path

from common import __version__
from common.app_settings import database_config, get_app_settings
from common.observability import init_sentry, logging_config

APP = get_app_settings()
BASE_DIR = Path(__file__).resolve().parents[2]

SECRET_KEY = APP.django_secret_key
DEBUG = False
ALLOWED_HOSTS = APP.allowed_host_list

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.postgres",
    "corsheaders",
    "rest_framework",
    "drf_spectacular",
    "channels",
    "common",
    "accounts",
    "quizzes",
    "games",
    "realtime",
]

MIDDLEWARE = [
    "common.observability.RequestIdMiddleware",  # first: every later log line has the id
    "common.metrics.HttpMetricsMiddleware",
    "common.language.ApiInEnglishMiddleware",  # the admin stays Ukrainian
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"
ASGI_APPLICATION = "config.asgi.application"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]

DATABASES = {"default": database_config(APP.database_url, APP.db_pool_size, APP.db_timeout_seconds)}
# 32-bit ids, like the FastAPI schema (and plenty for a quiz app).
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"
AUTH_USER_MODEL = "accounts.Host"

LANGUAGE_CODE = "uk"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"

# The frontend calls the API from another origin (Vercel / Vite dev server).
CORS_ALLOWED_ORIGINS = APP.frontend_origins
# Old URLs had no trailing slash; keep them exactly (no redirects).
APPEND_SLASH = False

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [],
    "DEFAULT_PERMISSION_CLASSES": [],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "UNAUTHENTICATED_USER": None,
    "EXCEPTION_HANDLER": "common.errors.exception_handler",
}

SPECTACULAR_SETTINGS = {
    "TITLE": "Quiz Night API",
    "DESCRIPTION": "REST API of Quiz Night. The live game runs over WebSocket "
    "(/ws/games/{code}), see docs/FEATURE_INVENTORY.md.",
    "VERSION": "0.2.0",
    "SERVE_INCLUDE_SCHEMA": False,
    # Separate request and response components: the frontend types come from this schema
    # (docs/openapi.yaml -> frontend/src/api/generated.ts).
    "COMPONENT_SPLIT_REQUEST": True,
}

# Host JWTs: the same claims as the FastAPI version ({"sub", "type": "host", "iat", "exp"}).
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=APP.jwt_expires_minutes),
    "SIGNING_KEY": APP.jwt_secret,
    "ALGORITHM": APP.jwt_algorithm,
    "USER_ID_FIELD": "id",
    "USER_ID_CLAIM": "sub",
    "TOKEN_TYPE_CLAIM": "type",
    "AUTH_HEADER_TYPES": ("Bearer",),
    "UPDATE_LAST_LOGIN": False,
    "CHECK_REVOKE_TOKEN": False,
    # No "jti": tokens stay exactly as the FastAPI version issued them, so a host logged
    # in on the old server stays logged in (we use no token blacklist).
    "JTI_CLAIM": None,
}

CHANNEL_LAYERS = {"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}

# ---------- Celery ----------
CELERY_BROKER_URL = APP.celery_broker_url or APP.redis_url
CELERY_RESULT_BACKEND = None  # tasks store their result in Postgres themselves
CELERY_TASK_ACKS_LATE = True  # a task survives a worker crash (tasks are idempotent)
CELERY_WORKER_PREFETCH_MULTIPLIER = 1
CELERY_TASK_TIME_LIMIT = 120  # hard kill
CELERY_TASK_SOFT_TIME_LIMIT = 90  # SoftTimeLimitExceeded inside the task
CELERY_TASK_DEFAULT_QUEUE = "quiz"
CELERY_BEAT_SCHEDULE = {
    "finish-stale-games": {
        "task": "games.tasks.finish_stale_games",
        "schedule": 3600.0,  # every hour
    },
}

LOGGING = logging_config(APP)  # text or JSON lines with request_id and game_code

# Sentry only with SENTRY_DSN (otherwise not even imported).
SENTRY_ENABLED = init_sentry(APP, release=__version__)
