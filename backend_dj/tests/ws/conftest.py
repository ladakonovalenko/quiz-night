"""Fixtures for WebSocket integration tests.

These tests are synchronous: Starlette's TestClient runs the app (Django + Channels) in a background
thread with its own event loop, and the test talks to it like a browser would.
Time is fully controlled: FakeClock for "now", ManualSleeper for the question timer.
"""

import asyncio
import time
from collections import Counter
from collections.abc import Iterator

import pytest
from starlette.testclient import TestClient

from common.app_settings import AppSettings
from games.engine.clock import FakeClock
from realtime.app import QuizApp, create_app
from tests.conftest import TEST_REDIS_URL


class ManualSleeper:
    """Replaces asyncio.sleep for the question timer.

    A sleeping timer wakes up only when the test calls release().
    Works across threads: the app's loop polls a counter the test thread bumps.
    """

    def __init__(self) -> None:
        self._generation = 0
        self._sleeping: Counter[int] = Counter()  # generation -> timers asleep in it

    async def sleep(self, _seconds: float) -> None:
        started_at = self._generation
        self._sleeping[started_at] += 1
        try:
            # Polling (not asyncio.Event): release() is called from the test thread,
            # and asyncio.Event is not safe to set from another thread.
            while self._generation == started_at:  # noqa: ASYNC110
                await asyncio.sleep(0.005)
        finally:
            self._sleeping[started_at] -= 1

    def release(self) -> None:
        self._generation += 1

    def wait_for_sleepers(self, count: int = 1, timeout: float = 5.0) -> None:
        """Blocks the test until `count` timers fell asleep AFTER the last release().

        Two release() calls in a row are a race: the second may come before the timer
        is asleep again, and then it sleeps forever. Call this in between.
        """
        deadline = time.monotonic() + timeout
        while self._sleeping[self._generation] < count:
            if time.monotonic() > deadline:
                raise AssertionError(f"no timer went to sleep within {timeout} s")
            time.sleep(0.005)  # the test thread waits for the app's thread


@pytest.fixture
def settings(settings_obj: AppSettings) -> AppSettings:
    """In WebSocket tests `settings` is the app settings object (as in the FastAPI tests);
    it shadows pytest-django's `settings` fixture, which these tests do not use."""
    return settings_obj


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def sleeper() -> ManualSleeper:
    return ManualSleeper()


@pytest.fixture(params=["memory", "redis"])
def backend(request: pytest.FixtureRequest) -> dict[str, str]:
    """Every WebSocket test runs twice: single-process memory store and Redis store."""
    if request.param == "memory":
        return {"state_store": "memory"}
    prefix = request.getfixturevalue("redis_prefix")
    return {"state_store": "redis", "redis_url": TEST_REDIS_URL, "redis_prefix": prefix}


@pytest.fixture
def make_ws_app(
    settings: AppSettings, clock: FakeClock, sleeper: ManualSleeper, backend, transactional_db
):
    """Builds an app; tests may override settings (e.g. lower rate limits).

    Apps built by one test share the database, the clock and (for Redis) the key prefix:
    two apps = two server instances of the same deployment.
    """
    # transactional_db: the apps run their database code in other threads, so test data
    # is committed for real, and pytest-django empties the tables after the test.

    def factory(**overrides) -> QuizApp:
        merged = settings.model_copy(update={**backend, **overrides})
        return create_app(merged, clock=clock, sleeper=sleeper.sleep)

    return factory


@pytest.fixture
def tc(make_ws_app) -> Iterator[TestClient]:
    with TestClient(make_ws_app()) as client:
        yield client
