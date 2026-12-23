"""Shared fixtures.

pytest-django creates a separate test database (test_<name>) and runs the Django
migrations once per session; the real database is never touched.
"""

import pytest

from common.app_settings import AppSettings

TEST_FRONTEND_ORIGIN = "http://localhost:5173"


@pytest.fixture
def settings_obj() -> AppSettings:
    # Explicit values so tests never depend on a developer's local .env.
    return AppSettings(
        _env_file=None,
        app_env="test",
        frontend_origin=TEST_FRONTEND_ORIGIN,
        jwt_secret="test-secret-test-secret-test-secret",
        bcrypt_rounds=4,
        ws_messages_per_second=1000,
        rest_join_per_minute=10_000,
        rest_auth_per_minute=10_000,
        rest_lookup_per_minute=10_000,
        ws_handshakes_per_minute=10_000,
    )
