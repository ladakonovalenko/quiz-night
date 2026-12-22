"""Application settings loaded from environment variables and .env files."""

from functools import lru_cache
from typing import Literal, Self
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_JWT_SECRET = "change-me-in-production"
MIN_PROD_SECRET_LENGTH = 32


class Settings(BaseSettings):
    # Later files win: backend/.env overrides the repo-root .env.
    model_config = SettingsConfigDict(
        env_file=("../.env", ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "Quiz Night API"
    app_env: Literal["dev", "test", "prod"] = "dev"

    database_url: str = "postgresql+asyncpg://quiz:quiz@localhost:5432/quiz"
    # True = open a fresh connection per session instead of pooling.
    # Tests need it: the WebSocket TestClient runs the app in another event loop.
    database_null_pool: bool = False
    redis_url: str = "redis://localhost:6379/0"
    # All Redis keys start with this, so several apps (or tests) can share one Redis.
    redis_prefix: str = "quiz"
    # "memory" for a single instance, "redis" for several instances (stage 6).
    state_store: Literal["memory", "redis"] = "memory"

    jwt_secret: str = DEFAULT_JWT_SECRET
    jwt_algorithm: str = "HS256"
    jwt_expires_minutes: int = 720
    # Cost factor: 12 is a sane production default; tests lower it for speed.
    bcrypt_rounds: int = Field(default=12, ge=4, le=16)

    # Origins allowed by CORS. One address, or several separated by commas, e.g.
    # "https://quiz.vercel.app,http://192.168.1.20:5173" (a second one for phones in the LAN).
    frontend_origin: str = "http://localhost:5173"

    # Abuse limits (stage 4).
    ws_messages_per_second: int = Field(default=5, ge=1)
    ws_max_message_bytes: int = Field(default=8192, ge=256)
    # Open WebSocket connections per actor in one game (counted per server instance).
    # A team plays from one phone; the second slot covers a reconnect before the server
    # has noticed the old connection died.
    ws_max_connections_per_team: int = Field(default=2, ge=1)
    ws_max_connections_per_screen: int = Field(default=3, ge=1)  # projector + a backup laptop
    ws_max_connections_per_host: int = Field(default=2, ge=1)
    # New WebSocket connections per IP per minute, checked before the token (before any DB
    # query). The whole venue usually shares one IP: 50 teams + host + screen reconnecting
    # after a Wi-Fi blip is ~52, so 120 leaves room for two such waves a minute.
    ws_handshakes_per_minute: int = Field(default=120, ge=1)
    # POST /join/{code}, per IP. In a bar all phones may share the router's IP, so not too low.
    rest_join_per_minute: int = Field(default=60, ge=1)
    rest_auth_per_minute: int = Field(default=10, ge=1)  # /auth/login and /auth/register, per IP
    # GET /join/{code} ("does this game exist?"), per IP. Every player opens it once before
    # joining, so higher than the join limit; it only slows down guessing codes (audit A-09).
    rest_lookup_per_minute: int = Field(default=120, ge=1)
    # How many proxies in front of the app append to X-Forwarded-For. The client IP is taken
    # that many entries from the RIGHT: everything to the left can be forged by the client.
    # 0 = no proxy (local run): use the socket address. Render: 1.
    trusted_proxy_hops: int = Field(default=0, ge=0, le=5)

    @property
    def frontend_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origin.split(",") if o.strip()]

    @field_validator("database_url")
    @classmethod
    def use_asyncpg_driver(cls, url: str) -> str:
        """Hosting platforms give "postgres://..." or "postgresql://..."; asyncpg needs
        "postgresql+asyncpg://..." and spells the TLS option "ssl", not "sslmode"."""
        for prefix in ("postgres://", "postgresql://"):
            if url.startswith(prefix):
                url = "postgresql+asyncpg://" + url[len(prefix) :]
        parts = urlsplit(url)
        query = [("ssl" if k == "sslmode" else k, v) for k, v in parse_qsl(parts.query)]
        return urlunsplit(parts._replace(query=urlencode(query)))

    @model_validator(mode="after")
    def check_production_secrets(self) -> Self:
        # Fail fast instead of running prod with a guessable secret.
        if self.app_env == "prod":
            if self.jwt_secret == DEFAULT_JWT_SECRET:
                raise ValueError("JWT_SECRET must be set in production")
            if len(self.jwt_secret) < MIN_PROD_SECRET_LENGTH:
                raise ValueError(f"JWT_SECRET must be at least {MIN_PROD_SECRET_LENGTH} characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
