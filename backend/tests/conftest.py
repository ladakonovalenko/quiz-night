"""Shared fixtures.

pytest-django creates a separate test database (test_<name>) and runs the Django
migrations once per session; the real database is never touched. Tests that talk to
the app over HTTP or WebSocket use `transactional_db`: the app runs its database code
in other threads, so the test data must be committed, and tables are emptied afterwards.
"""

import os
import uuid
from collections.abc import AsyncIterator, Callable, Iterator
from typing import Any, NoReturn

import allure
import pytest
from asgiref.sync import sync_to_async
from django.db import connection
from httpx import ASGITransport, AsyncClient, Response
from redis import Redis as SyncRedis

from common.app_settings import AppSettings
from realtime.app import QuizApp, create_app

TEST_FRONTEND_ORIGIN = "http://localhost:5173"
TEST_JWT_SECRET = "test-secret-test-secret-test-secret"  # also in config/settings/test.py


@pytest.fixture
def settings_obj() -> AppSettings:
    # Explicit values so tests never depend on a developer's local .env.
    return AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        frontend_origin=TEST_FRONTEND_ORIGIN,
        jwt_secret=TEST_JWT_SECRET,
        bcrypt_rounds=4,
        # Limits are tested in their own tests; elsewhere they must not get in the way.
        ws_messages_per_second=1000,
        rest_join_per_minute=10_000,
        rest_auth_per_minute=10_000,
        rest_lookup_per_minute=10_000,
        ws_handshakes_per_minute=10_000,
    )


@pytest.fixture
def app(settings_obj: AppSettings, transactional_db: None) -> QuizApp:
    return create_app(settings_obj)


def api_call_title(response: Response) -> str:
    """ "POST /games/7/start → 200": the path only (query strings can carry tokens)."""
    request = response.request
    return f"{request.method} {request.url.path} → {response.status_code}"


@pytest.fixture
async def client(app: QuizApp, request: pytest.FixtureRequest) -> AsyncIterator[AsyncClient]:
    # Every call is an Allure step (a no-op without --alluredir); the list of calls is
    # attached to the report when the test fails. Method, path and status only: no
    # headers, bodies or query strings, so no tokens reach the CI artifact.
    calls: list[str] = []
    request.node.api_calls = calls

    async def note(response: Response) -> None:
        title = api_call_title(response)
        calls.append(title)
        with allure.step(title):
            pass

    # ASGITransport calls the app in-process: no real server or port needed.
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url="http://test",
        event_hooks={"response": [note]},
    ) as ac:
        yield ac


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> Any:
    report = yield
    calls = getattr(item, "api_calls", None)
    if report.when == "call" and report.failed and calls:
        allure.attach(
            "\n".join(calls), name="API calls", attachment_type=allure.attachment_type.TEXT
        )
    return report


async def orm[T](fn: Callable[[], T]) -> T:
    """Runs a piece of Django ORM code from an async test (the ORM is synchronous)."""

    def run() -> T:
        try:
            return fn()
        finally:
            connection.close()  # the worker thread's own connection

    return await sync_to_async(run, thread_sensitive=False)()


@pytest.fixture
def no_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings tests build AppSettings(_env_file=None) and expect its defaults: without
    this, variables of the shell or CI (JWT_SECRET in backend.yml) leak into them."""
    from common.app_settings import AppSettings

    for name in AppSettings.model_fields:
        monkeypatch.delenv(name.upper(), raising=False)


@pytest.fixture
async def host_headers(client: AsyncClient) -> dict[str, str]:
    from tests.factories import register_host

    return await register_host(client, "owner@example.com")


@pytest.fixture
async def other_host_headers(client: AsyncClient) -> dict[str, str]:
    from tests.factories import register_host

    return await register_host(client, "stranger@example.com")


def make_token(host_id: int, *, lifetime_minutes: int = 60, token_type: str = "host") -> str:
    """A host JWT signed like the app signs it (for expired / foreign-host cases)."""
    from datetime import timedelta

    from accounts.tokens import HostAccessToken

    token = HostAccessToken()
    token["sub"] = str(host_id)
    token["type"] = token_type
    token.set_exp(lifetime=timedelta(minutes=lifetime_minutes))
    return str(token)


def any_value(_: Any) -> bool:
    return True


# ---------- Redis ----------

TEST_REDIS_URL = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379/15")


def redis_available() -> bool:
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
    keys = list(client.scan_iter(f"{prefix}*"))
    if keys:
        client.delete(*keys)
    client.close()
