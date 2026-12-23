"""Background work without a Celery worker (BACKGROUND_TASKS=inline).

On Render's free plan there is no background worker, so the web process does the two
jobs itself:

- the report after a game: built right after the commit (games.tasks.schedule_report);
- the clean-up of stale games: this loop, every CLEANUP_INTERVAL_SECONDS.

With several web instances only one of them runs a given interval: a Redis lock
(SET NX EX) that expires a little before the next interval. A failing run is logged and
the loop goes on. With BACKGROUND_TASKS=celery none of this starts: beat and the worker
do it.
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable

from asgiref.sync import sync_to_async
from redis.asyncio import Redis

from common.app_settings import AppSettings

logger = logging.getLogger(__name__)

Sleep = Callable[[float], Awaitable[None]]


class InlineCleanup:
    def __init__(self, settings: AppSettings, sleep: Sleep = asyncio.sleep) -> None:
        self.settings = settings
        self.interval = settings.cleanup_interval_seconds
        self._sleep = sleep
        self._task: asyncio.Task[None] | None = None
        self._redis: Redis | None = None
        self._lock_key = f"{settings.redis_prefix}:cleanup:lock"

    async def start(self) -> None:
        self._task = asyncio.create_task(self._loop(), name="inline-cleanup")

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        if self._redis is not None:
            await self._redis.aclose()
            self._redis = None

    async def _loop(self) -> None:
        while True:
            await self._sleep(self.interval)
            try:
                await self.run_once()
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception(
                    "Inline clean-up of stale games failed; next try in %ss", self.interval
                )

    async def run_once(self) -> int | None:
        """Finishes stale games; None if another instance has this interval."""
        if not await self._take_lock():
            return None
        from games.tasks import finish_stale_games

        finished: int = await sync_to_async(finish_stale_games, thread_sensitive=False)()
        return finished

    async def _take_lock(self) -> bool:
        if self.settings.state_store != "redis":
            return True  # memory store: a single process by definition
        if self._redis is None:
            self._redis = Redis.from_url(
                self.settings.redis_url,
                socket_timeout=self.settings.redis_timeout_seconds,
                socket_connect_timeout=self.settings.redis_timeout_seconds,
            )
        ttl = max(1, self.interval - 5)  # free again shortly before the next interval
        return bool(await self._redis.set(self._lock_key, "1", nx=True, ex=ttl))

    async def release_for_tests(self) -> None:
        if self._redis is not None:
            await self._redis.delete(self._lock_key)
