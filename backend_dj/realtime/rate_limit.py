"""Two small rate limiters, both with an injectable clock for tests.

TokenBucket       - per WebSocket connection: N messages per second, short bursts allowed.
SlidingWindow     - per key (IP) for REST: N requests per rolling minute.
"""

import time
from collections import deque
from collections.abc import Callable

Monotonic = Callable[[], float]


class TokenBucket:
    """A bucket holds up to `rate` tokens and refills `rate` tokens per second.

    Each message takes one token; an empty bucket means "too fast".
    """

    def __init__(self, rate: int, monotonic: Monotonic = time.monotonic) -> None:
        self.rate = rate
        self.tokens = float(rate)
        self._monotonic = monotonic
        self._last = monotonic()

    def allow(self) -> bool:
        now = self._monotonic()
        elapsed = now - self._last
        self._last = now
        self.tokens = min(self.rate, self.tokens + elapsed * self.rate)
        if self.tokens >= 1:
            self.tokens -= 1
            return True
        return False


class SlidingWindow:
    """At most `limit` hits per `window` seconds for every key."""

    def __init__(self, limit: int, window: float = 60.0, monotonic: Monotonic = time.monotonic):
        self.limit = limit
        self.window = window
        self._monotonic = monotonic
        self._hits: dict[str, deque[float]] = {}

    def allow(self, key: str) -> bool:
        now = self._monotonic()
        hits = self._hits.setdefault(key, deque())
        while hits and hits[0] <= now - self.window:
            hits.popleft()
        if len(hits) >= self.limit:
            return False
        hits.append(now)
        return True

    def retry_after(self, key: str) -> int:
        hits = self._hits.get(key)
        if not hits:
            return 0
        return max(1, int(hits[0] + self.window - self._monotonic()) + 1)


# ---------- shared between instances (Redis) ----------

# One sorted set per key: members are hits, scores their time (ms, Redis server clock,
# so instances with drifting clocks still agree). Atomic: no two instances can both take
# the last slot. Returns {1, 0} if allowed, else {0, <time of the oldest hit>}.
_WINDOW_SCRIPT = """
local t = redis.call('TIME')
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local window = tonumber(ARGV[1])
redis.call('ZREMRANGEBYSCORE', KEYS[1], 0, now - window)
if redis.call('ZCARD', KEYS[1]) >= tonumber(ARGV[2]) then
  local oldest = redis.call('ZRANGE', KEYS[1], 0, 0, 'WITHSCORES')
  return {0, tonumber(oldest[2]) + window - now}
end
redis.call('ZADD', KEYS[1], now, ARGV[3])
redis.call('PEXPIRE', KEYS[1], window)
return {1, 0}
"""


class RedisSlidingWindow:
    """SlidingWindow with its counters in Redis: the limit holds for ALL instances together
    (audit A-11). Behind a load balancer with two instances, a per-instance window would
    let every IP make twice as many attempts.

    If Redis is unreachable the request is allowed (fail open, logged): a Redis blip must
    not lock a whole bar out of joining a game.
    """

    def __init__(self, redis_url: str, prefix: str, name: str, limit: int, window: float = 60.0):
        import redis

        self.limit = limit
        self.window_ms = int(window * 1000)
        self._key_prefix = f"{prefix}:limit:{name}:"
        self._client = redis.Redis.from_url(redis_url, socket_timeout=2)
        self._script = self._client.register_script(_WINDOW_SCRIPT)
        self._retry_ms: dict[str, int] = {}

    def allow(self, key: str) -> bool:
        import logging
        import uuid

        try:
            allowed, retry_ms = self._script(
                keys=[self._key_prefix + key], args=[self.window_ms, self.limit, uuid.uuid4().hex]
            )
        except Exception:
            logging.getLogger(__name__).warning("Rate limit check failed (Redis), allowing")
            return True
        self._retry_ms[key] = int(retry_ms)
        return bool(allowed)

    def retry_after(self, key: str) -> int:
        return max(1, -(-self._retry_ms.get(key, 0) // 1000))

    def close(self) -> None:
        self._client.close()
