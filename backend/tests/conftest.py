"""Shared pytest fixtures.

Tests run against a real PostgreSQL database (default: quiz_test on localhost).
The schema is created once per test session by running the Alembic migrations,
and every test starts from empty tables.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator, Iterator
from pathlib import Path
from typing import NoReturn

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from redis import Redis as SyncRedis
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import Settings
from app.main import create_app

TEST_FRONTEND_ORIGIN = "http://localhost:5173"
TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL", "postgresql+asyncpg://quiz:quiz@localhost:5432/quiz_test"
)
# Database 15: far from the default 0 that a dev server uses.
TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")
BACKEND_DIR = Path(__file__).resolve().parents[1]

# Children first is not required with CASCADE, but the list documents every table.
ALL_TABLES = ["answers", "teams", "games", "questions", "rounds", "quizzes", "hosts"]


async def _create_database_if_missing(url: str) -> None:
    parsed = make_url(url)
    # Connect to the default "postgres" database to be able to create ours.
    connection = await asyncpg.connect(
        user=parsed.username,
        password=parsed.password,
        host=parsed.host,
        port=parsed.port or 5432,
        database="postgres",
    )
    try:
        exists = await connection.fetchval(
            "SELECT 1 FROM pg_database WHERE datname = $1", parsed.database
        )
        if not exists:
            await connection.execute(f'CREATE DATABASE "{parsed.database}"')
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def migrated_database() -> Iterator[str]:
    """Creates the test database and runs all migrations down and up once per session."""
    database_name = make_url(TEST_DATABASE_URL).database or ""
    # Safety net: tests TRUNCATE tables, never let them touch a real database.
    if not database_name.endswith("_test"):
        pytest.exit(f"Refusing to run tests on '{database_name}': name must end with '_test'")

    asyncio.run(_create_database_if_missing(TEST_DATABASE_URL))

    config = Config(str(BACKEND_DIR / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    config.set_main_option("sqlalchemy.url", TEST_DATABASE_URL)
    # Downgrade first: proves downgrade() works and gives a clean schema.
    command.downgrade(config, "base")
    command.upgrade(config, "head")
    yield TEST_DATABASE_URL


@pytest.fixture
def settings(migrated_database: str) -> Settings:
    # Explicit values so tests never depend on a developer's local .env.
    return Settings(
        _env_file=None,
        app_env="test",
        database_url=migrated_database,
        frontend_origin=TEST_FRONTEND_ORIGIN,
        jwt_secret="test-secret-test-secret-test-secret",
        bcrypt_rounds=4,  # the minimum: hashing stays fast in tests
        database_null_pool=True,  # WebSocket TestClient runs the app in another event loop
        # Limits are tested in their own tests; elsewhere they must not get in the way.
        ws_messages_per_second=1000,
        rest_join_per_minute=10_000,
        rest_auth_per_minute=10_000,
        rest_lookup_per_minute=10_000,
        ws_handshakes_per_minute=10_000,
    )


@pytest.fixture
async def app(settings: Settings) -> AsyncIterator[FastAPI]:
    application = create_app(settings)
    async with application.state.engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {', '.join(ALL_TABLES)} RESTART IDENTITY CASCADE"))
    yield application
    await application.state.engine.dispose()


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[AsyncClient]:
    # ASGITransport calls the app in-process: no real server or port needed.
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def db(app: FastAPI) -> AsyncIterator[AsyncSession]:
    """Direct DB access for checks the API does not expose (e.g. stored hashes)."""
    async with app.state.sessionmaker() as session:
        yield session


@pytest.fixture
async def host_headers(client: AsyncClient) -> dict[str, str]:
    from tests.factories import register_host

    return await register_host(client, "owner@example.com")


@pytest.fixture
async def other_host_headers(client: AsyncClient) -> dict[str, str]:
    from tests.factories import register_host

    return await register_host(client, "stranger@example.com")


# ---------- Redis ----------


def redis_available() -> bool:
    # A sync client: this runs both from sync and from async fixtures (no asyncio.run here).
    client = SyncRedis.from_url(TEST_REDIS_URL, socket_connect_timeout=1)
    try:
        return bool(client.ping())
    except Exception:
        return False
    finally:
        client.close()


_REDIS_UP: bool | None = None


def redis_missing(required: bool) -> NoReturn:
    """Skips the test locally, but fails it when Redis is required (REQUIRE_REDIS=1 in CI).

    A skip in CI would turn the most important tests (two instances, restarts) into a
    silent green run if the Redis service ever broke.
    """
    message = f"Redis is not reachable at {TEST_REDIS_URL}"
    if required:
        pytest.fail(f"{message}, but REQUIRE_REDIS=1", pytrace=False)
    pytest.skip(message)


@pytest.fixture
def redis_prefix() -> Iterator[str]:
    """A unique key prefix per test; all its keys are deleted afterwards."""
    global _REDIS_UP
    if _REDIS_UP is None:
        _REDIS_UP = redis_available()
    if not _REDIS_UP:
        redis_missing(required=os.environ.get("REQUIRE_REDIS") == "1")
    prefix = f"test-{uuid.uuid4().hex[:12]}"
    yield prefix

    client = SyncRedis.from_url(TEST_REDIS_URL)
    keys = list(client.scan_iter(f"{prefix}:*"))
    if keys:
        client.delete(*keys)
    client.close()
