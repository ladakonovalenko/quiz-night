"""Quiz Night settings from environment variables and .env files.

One typed object (pydantic) is the single source of truth. Django's settings module
(config/settings/base.py) is built from it, and the realtime layer receives it directly,
so tests can start an app with other limits without touching Django's global settings.
"""

import math
from functools import lru_cache
from typing import Literal, Self
from urllib.parse import parse_qsl, unquote, urlsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-in-production"
DEFAULT_DJANGO_SECRET = "dev-only-django-secret-key-change-me"
MIN_PROD_SECRET_LENGTH = 32


class AppSettings(BaseSettings):
    # Later files win: backend/.env overrides the repo-root .env.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
        # A startup error goes to the hosting logs: without this pydantic appends the input
        # (the settings with their secrets) to the message.
        hide_input_in_errors=True,
    )

    app_name: str = "Quiz Night API"
    app_env: Literal["dev", "test", "prod"] = "dev"

    # Any of postgres:// postgresql:// postgresql+asyncpg:// (the old FastAPI form).
    database_url: str = "postgresql://quiz:quiz@localhost:5432/quiz"
    redis_url: str = "redis://localhost:6379/0"
    # All Redis keys start with this, so several apps (or tests) can share one Redis.
    redis_prefix: str = "quiz"
    # "memory" for a single instance, "redis" for several instances.
    state_store: Literal["memory", "redis"] = "memory"

    django_secret_key: str = DEFAULT_DJANGO_SECRET
    # Host names Django answers to, comma separated. "*" is fine behind a proxy that
    # checks the host itself (Render, nginx with server_name).
    allowed_hosts: str = "*"

    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    # S-07: a short access token (the cookie the API reads on every call) and a long
    # refresh token that is rotated on use and revoked on logout.
    jwt_access_minutes: int = Field(default=15, ge=1, le=24 * 60)
    jwt_refresh_days: int = Field(default=14, ge=1, le=90)
    # S-08: host tokens live in httpOnly cookies. Secure (HTTPS only) is on in production;
    # empty = decided by APP_ENV. The browser reaches the API under this path prefix on
    # the app's own site (Render serves both, nginx and Vite proxy /api); the prefix is
    # stripped before routing, so /auth/login and /api/auth/login are the same view.
    cookie_secure: bool | None = None
    api_path_prefix: str = Field(default="/api", pattern=r"^(/[A-Za-z0-9_-]+)?$")
    # Where the built frontend (npm run build -> dist) is; empty or missing = the API
    # does not serve the app (development: Vite serves it).
    frontend_dist: str = ""
    # Cost factor: 12 is a sane production default; tests lower it for speed.
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)

    # Origins allowed by CORS and WebSocket Origin checks, comma separated.
    frontend_origin: str = "http://localhost:5173"

    # Abuse limits (unchanged from the FastAPI version, see docs/FEATURE_INVENTORY.md).
    ws_messages_per_second: int = Field(default=5, ge=1)
    ws_max_message_bytes: int = Field(default=8192, ge=256)
    ws_max_connections_per_team: int = Field(default=2, ge=1)
    ws_max_connections_per_screen: int = Field(default=3, ge=1)
    ws_max_connections_per_host: int = Field(default=2, ge=1)
    ws_handshakes_per_minute: int = Field(default=120, ge=1)
    rest_join_per_minute: int = Field(default=60, ge=1)
    rest_auth_per_minute: int = Field(default=10, ge=1)
    rest_lookup_per_minute: int = Field(default=120, ge=1)
    # Postgres connections per server process (psycopg pool); 0 = no pool. Keep
    # (instances x this) + workers below the server's max_connections (often 100, or
    # much less on small hosted plans).
    db_pool_size: int = Field(default=10, ge=0, le=100)
    # Redis connections per server process. When all are busy, a command WAITS for one
    # (up to the Redis timeout) instead of failing: a burst of answers just queues.
    redis_max_connections: int = Field(default=100, ge=2, le=10_000)
    # R-02: how long a request or a game command may wait for Postgres (a free pooled
    # connection, or connecting at all) and for one Redis call, before it fails with a
    # clear error. Short, so a phone hears "try again" in ~3 s instead of hanging for 10.
    # Only outages hit these: queueing behind the game lock under load is not limited here.
    db_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    redis_timeout_seconds: float = Field(default=3.0, gt=0, le=30)
    # Production HTTPS (config/settings/prod.py). HSTS tells browsers to use HTTPS only,
    # for this many seconds (0 = off); SSL_REDIRECT sends plain HTTP to HTTPS.
    hsts_seconds: int = Field(default=31_536_000, ge=0)
    ssl_redirect: bool = True
    hsts_preload: bool = False
    # Path of the Django admin (the quiz editor). Changing it hides the sign-in form from
    # bots that try /admin/ on every site; its sign-in is limited like /auth/login anyway.
    admin_url: str = Field(default="admin/", pattern=r"^[A-Za-z0-9_-]+(/[A-Za-z0-9_-]+)*/$")
    # ---------- observability ----------
    # text = readable lines (dev); json = one JSON object per line (prod, log collectors).
    log_format: Literal["text", "json"] = "text"
    log_level: str = "INFO"
    # Errors go to Sentry only when this is set; empty = Sentry is not even imported.
    sentry_dsn: str = ""
    # Sentry for the browser (a separate project's DSN; public by design). The server
    # writes it into index.html at serve time, so it is a runtime variable, not a build one.
    sentry_frontend_dsn: str = ""
    sentry_traces_sample_rate: float = Field(default=0.0, ge=0.0, le=1.0)
    # GET /metrics: empty = open (keep it off the internet: nginx blocks it in prod);
    # set = the scraper must send "Authorization: Bearer <token>".
    metrics_token: str = ""
    # Celery broker; empty = the same Redis as REDIS_URL.
    celery_broker_url: str = ""
    # celery: a worker and beat do the report and the clean-up. inline: no worker (Render
    # free); the web process builds the report and runs the clean-up itself (games/background).
    background_tasks: Literal["celery", "inline"] = "celery"
    cleanup_interval_seconds: int = Field(default=3600, ge=60)
    # Background cleanup: a lobby nobody started, or a game with no new question, for this
    # many hours is finished automatically (its live state in Redis is dropped too).
    stale_lobby_hours: int = Field(default=12, ge=1)
    stale_game_hours: int = Field(default=6, ge=1)
    # Name of this server instance, sent as the X-Quiz-Instance response header
    # (scaling demo: which instance served a request or a WebSocket). Empty = no header.
    instance_name: str = ""
    # How many proxies in front of the app append to X-Forwarded-For (Render: 1, nginx: 1).
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)
    # Set by Render on every web service (myapp.onrender.com). With the app and the API on
    # one site (D-68) it is the default ALLOWED_HOSTS and FRONTEND_ORIGIN there.
    render_external_hostname: str = ""

    @property
    def secure_cookies(self) -> bool:
        return self.app_env == "prod" if self.cookie_secure is None else self.cookie_secure

    @property
    def frontend_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origin.split(",") if o.strip()]

    @property
    def allowed_host_list(self) -> list[str]:
        return [h.strip() for h in self.allowed_hosts.split(",") if h.strip()]

    @field_validator("cookie_secure", mode="before")
    @classmethod
    def empty_means_automatic(cls, value: object) -> object:
        # COOKIE_SECURE= (empty, as in .env.example) = decide by APP_ENV.
        return None if isinstance(value, str) and not value.strip() else value

    @model_validator(mode="after")
    def check_production_secrets(self) -> Self:
        # Fail fast instead of running prod with a guessable secret.
        if self.app_env == "prod":
            # Every problem in one message: a deploy shows all of them, not one at a time.
            problems = []
            for name, value, default in (
                ("JWT_SECRET", self.jwt_secret, DEFAULT_JWT_SECRET),
                ("DJANGO_SECRET_KEY", self.django_secret_key, DEFAULT_DJANGO_SECRET),
            ):
                if value == default:
                    problems.append(f"{name} must be set in production")
                elif len(value) < MIN_PROD_SECRET_LENGTH:
                    problems.append(f"{name} must be at least {MIN_PROD_SECRET_LENGTH} characters")
            host = self.render_external_hostname.strip()
            if host:
                for name, value in (
                    ("allowed_hosts", host),
                    ("frontend_origin", f"https://{host}"),
                ):
                    if name not in self.model_fields_set:
                        setattr(self, name, value)
                        self.model_fields_set.add(name)
            # Development defaults (any host, a local database and Redis, a localhost
            # frontend) must not slip into production unnoticed (audit S-06).
            required = ["allowed_hosts", "database_url", "frontend_origin"]
            if self.state_store == "redis":
                required.append("redis_url")
            missing = [name.upper() for name in required if name not in self.model_fields_set]
            if missing:
                problems.append(
                    f"set {', '.join(missing)} in production (the defaults are for development)"
                )
            if problems:
                raise ValueError("; ".join(problems))
        return self


def database_config(url: str, pool_size: int = 0, timeout: float = 3.0) -> dict[str, object]:
    """DATABASE_URL -> Django DATABASES["default"] (psycopg 3).

    "sslmode" and the asyncpg spelling "ssl" both end up as libpq's sslmode.

    Under ASGI every request runs in its own thread, so Django's persistent connections
    (CONN_MAX_AGE) pile up one per thread until Postgres refuses new clients. Instead:
    pool_size > 0 = psycopg's pool, at most that many connections per process, and a
    request waits up to `timeout` seconds for a free one; 0 = a new connection per request.
    Connecting gives up after `timeout` too (libpq connect_timeout, whole seconds).
    """
    parts = urlsplit(url)
    if parts.scheme.split("+")[0] not in {"postgres", "postgresql"}:
        raise ValueError("DATABASE_URL must be a PostgreSQL URL")
    query = dict(parse_qsl(parts.query))
    options: dict[str, object] = {}
    sslmode = query.get("sslmode") or query.get("ssl")
    if sslmode:
        options["sslmode"] = sslmode
    options["connect_timeout"] = math.ceil(timeout)
    if pool_size > 0:
        options["pool"] = {"min_size": 1, "max_size": pool_size, "timeout": timeout}
    return {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(parts.path.lstrip("/")),
        "USER": unquote(parts.username or ""),
        "PASSWORD": unquote(parts.password or ""),
        # ?host=/cloudsql/<instance>: a Unix socket directory (Cloud SQL on Cloud Run).
        "HOST": parts.hostname or query.get("host", ""),
        "PORT": str(parts.port or 5432),
        "OPTIONS": options,
        "CONN_MAX_AGE": 0,  # required with the pool; see the docstring without it
        "CONN_HEALTH_CHECKS": pool_size == 0,
    }


@lru_cache
def get_app_settings() -> AppSettings:
    return AppSettings()
