"""Shared fixtures.

pytest-django creates a separate test database (test_<name>) and runs the Django
migrations once per session; the real database is never touched. Tests that talk to
the app over HTTP or WebSocket use `transactional_db`: the app runs its database code
in other threads, so the test data must be committed, and tables are emptied afterwards.
"""

from collections.abc import AsyncIterator, Callable
from typing import Any

import pytest
from asgiref.sync import sync_to_async
from django.db import connection
from httpx import ASGITransport, AsyncClient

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


@pytest.fixture
async def client(app: QuizApp) -> AsyncIterator[AsyncClient]:
    # ASGITransport calls the app in-process: no real server or port needed.
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as ac:
        yield ac


async def orm[T](fn: Callable[[], T]) -> T:
    """Runs a piece of Django ORM code from an async test (the ORM is synchronous)."""

    def run() -> T:
        try:
            return fn()
        finally:
            connection.close()  # the worker thread's own connection

    return await sync_to_async(run, thread_sensitive=False)()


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
