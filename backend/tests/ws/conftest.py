"""Fixtures for WebSocket integration tests.

These tests are synchronous: Starlette's TestClient runs the app in a background
thread with its own event loop, and the test talks to it like a browser would.
Time is fully controlled: FakeClock for "now", ManualSleeper for the question timer.
"""

import asyncio
import time
from collections import Counter
from collections.abc import Iterator

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import Settings
from app.db import create_engine
from app.engine.clock import FakeClock
from app.main import create_app
from tests.conftest import ALL_TABLES, TEST_REDIS_URL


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


async def _truncate(database_url: str) -> None:
    engine = create_engine(database_url, null_pool=True)
    async with engine.begin() as connection:
        await connection.execute(text(f"TRUNCATE {', '.join(ALL_TABLES)} RESTART IDENTITY CASCADE"))
    await engine.dispose()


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
def make_ws_app(settings: Settings, clock: FakeClock, sleeper: ManualSleeper, backend):
    """Builds an app; tests may override settings (e.g. lower rate limits).

    Apps built by one test share the database, the clock and (for Redis) the key prefix:
    two apps = two server instances of the same deployment.
    """
    asyncio.run(_truncate(settings.database_url))

    def factory(**overrides) -> FastAPI:
        merged = settings.model_copy(update={**backend, **overrides})
        return create_app(merged, clock=clock, sleeper=sleeper.sleep)

    return factory


@pytest.fixture
def tc(make_ws_app) -> Iterator[TestClient]:
    with TestClient(make_ws_app()) as client:
        yield client
