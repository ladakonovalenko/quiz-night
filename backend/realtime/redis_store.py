"""Redis implementations: state store, per-game lock, timer claims.

Keys (prefix "quiz" by default):
    quiz:game:{id}:state      hash {version, state}   - live game state (JSON)
    quiz:game:{id}:lock       string token, PX ttl    - one instance at a time per game
    quiz:game:{id}:timeout:{q} string, EX            - which instance closes question q
    quiz:game:{id}:events     pub/sub channel         - messages for all instances
"""

import asyncio
import contextlib
import logging
import secrets
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from redis.asyncio import Redis

from games.engine.state import GameState
from realtime.state_codec import decode_state, encode_state

logger = logging.getLogger(__name__)

STATE_TTL_SECONDS = 24 * 3600  # a finished or abandoned game disappears after a day


def game_key(prefix: str, game_id: int, suffix: str) -> str:
    return f"{prefix}:game:{game_id}:{suffix}"


class StaleStateError(Exception):
    """Someone saved a newer version first. Should never happen under the game lock."""


# Save only if the stored version is older: optimistic concurrency, done atomically in Redis.
_SAVE_IF_NEWER = """
local current = redis.call('HGET', KEYS[1], 'version')
if current and tonumber(current) >= tonumber(ARGV[1]) then
  return 0
end
redis.call('HSET', KEYS[1], 'version', ARGV[1], 'state', ARGV[2])
redis.call('EXPIRE', KEYS[1], ARGV[3])
return 1
"""


class RedisStateStore:
    def __init__(self, redis: Redis, prefix: str = "quiz") -> None:
        self._redis = redis
        self._prefix = prefix
        self._save_script = redis.register_script(_SAVE_IF_NEWER)

    async def get(self, game_id: int) -> GameState | None:
        raw = await self._redis.hget(game_key(self._prefix, game_id, "state"), "state")
        return decode_state(raw) if raw is not None else None

    async def save(self, state: GameState) -> None:
        key = game_key(self._prefix, state.game_id, "state")
        saved = await self._save_script(
            keys=[key], args=[state.version, encode_state(state), STATE_TTL_SECONDS]
        )
        if not saved:
            raise StaleStateError(f"Game {state.game_id}: version {state.version} is not newer")

    async def delete(self, game_id: int) -> None:
        await self._redis.delete(game_key(self._prefix, game_id, "state"))


# ---------- locks ----------


class LockTimeout(Exception):
    pass


class LocalGameLocks:
    """One asyncio.Lock per game: enough when there is a single server process."""

    def __init__(self) -> None:
        self._locks: dict[int, asyncio.Lock] = {}

    @asynccontextmanager
    async def acquire(self, game_id: int) -> AsyncIterator[None]:
        async with self._locks.setdefault(game_id, asyncio.Lock()):
            yield


# Delete the lock only if it is still ours (it may have expired and been taken by another).
_RELEASE_IF_OWNER = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('DEL', KEYS[1])
end
return 0
"""

_EXTEND_IF_OWNER = """
if redis.call('GET', KEYS[1]) == ARGV[1] then
  return redis.call('PEXPIRE', KEYS[1], ARGV[2])
end
return 0
"""


class RedisGameLocks:
    """A lock shared by all server instances: SET key token NX PX ttl.

    The local asyncio.Lock in front means coroutines of one process wait quietly
    instead of all polling Redis. The TTL frees the lock if a process crashes.

    While the lock is held, a watchdog extends the TTL every ttl/3, so a slow database
    call does not let another instance in. If the lock is lost anyway (the process froze
    for longer than the TTL), the version check in persistence.save_cursor still stops
    the second writer.
    """

    def __init__(
        self,
        redis: Redis,
        prefix: str = "quiz",
        ttl_ms: int = 10_000,
        acquire_timeout: float = 10.0,
    ) -> None:
        self._redis = redis
        self._prefix = prefix
        self._ttl_ms = ttl_ms
        self._acquire_timeout = acquire_timeout
        self._local = LocalGameLocks()
        self._release = redis.register_script(_RELEASE_IF_OWNER)
        self._extend = redis.register_script(_EXTEND_IF_OWNER)

    @asynccontextmanager
    async def acquire(self, game_id: int) -> AsyncIterator[None]:
        key = game_key(self._prefix, game_id, "lock")
        token = secrets.token_hex(16)
        async with self._local.acquire(game_id):
            await self._wait_for(key, token)
            watchdog = asyncio.create_task(self._keep_alive(key, token))
            try:
                yield
            finally:
                watchdog.cancel()
                with contextlib.suppress(asyncio.CancelledError):
                    await watchdog
                await self._release(keys=[key], args=[token])

    async def _keep_alive(self, key: str, token: str) -> None:
        """Extends the lock's TTL while its owner still works."""
        while True:
            await asyncio.sleep(self._ttl_ms / 3000)
            try:
                still_ours = await self._extend(keys=[key], args=[token, self._ttl_ms])
            except Exception:  # Redis hiccup: try again next round, the TTL is still running
                logger.warning("Could not extend lock %s", key, exc_info=True)
                continue
            if not still_ours:
                logger.warning("Lock %s expired while held; the version check guards writes", key)
                return

    async def _wait_for(self, key: str, token: str) -> None:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + self._acquire_timeout
        delay = 0.005
        while not await self._redis.set(key, token, nx=True, px=self._ttl_ms):
            if loop.time() > deadline:
                raise LockTimeout(f"Could not lock {key}")
            await asyncio.sleep(delay)
            delay = min(delay * 2, 0.1)


# ---------- timer claims ----------


class LocalTimerClaims:
    async def claim(self, game_id: int, question_id: int) -> bool:
        return True  # a single process: its own timer is the only one


# Long enough to close a question (milliseconds), short enough that if the claiming
# instance dies, another one takes over within seconds (see GameHub._run_timer).
TIMER_CLAIM_TTL_MS = 5_000


class RedisTimerClaims:
    """Several instances may run a timer for the same question; only the first
    to claim it closes the question (the engine would ignore the rest anyway)."""

    def __init__(
        self, redis: Redis, prefix: str = "quiz", ttl_ms: int = TIMER_CLAIM_TTL_MS
    ) -> None:
        self._redis = redis
        self._prefix = prefix
        self._ttl_ms = ttl_ms

    async def claim(self, game_id: int, question_id: int) -> bool:
        key = game_key(self._prefix, game_id, f"timeout:{question_id}")
        return bool(await self._redis.set(key, "1", nx=True, px=self._ttl_ms))


# ---------- answers in flight (read from a socket, not processed yet) ----------


class LocalInflightAnswers:
    """One process: a plain counter per game."""

    def __init__(self) -> None:
        self._counts: dict[int, int] = {}

    async def add(self, game_id: int, delta: int) -> None:
        count = self._counts.get(game_id, 0) + delta
        if count > 0:
            self._counts[game_id] = count
        else:
            self._counts.pop(game_id, None)

    async def count(self, game_id: int) -> int:
        return self._counts.get(game_id, 0)


class RedisInflightAnswers:
    """Shared by all instances. The key expires, so the count of an instance that crashed
    with answers in flight is forgotten after INFLIGHT_TTL_S (and the review never waits
    more than REVIEW_WAITS_FOR_ANSWERS_S anyway)."""

    INFLIGHT_TTL_S = 30

    def __init__(self, redis: Redis, prefix: str = "quiz") -> None:
        self._redis = redis
        self._prefix = prefix

    async def add(self, game_id: int, delta: int) -> None:
        key = game_key(self._prefix, game_id, "inflight")
        async with self._redis.pipeline(transaction=True) as pipe:
            pipe.incrby(key, delta)
            pipe.expire(key, self.INFLIGHT_TTL_S)
            await pipe.execute()

    async def count(self, game_id: int) -> int:
        raw = await self._redis.get(game_key(self._prefix, game_id, "inflight"))
        return max(0, int(raw)) if raw is not None else 0
