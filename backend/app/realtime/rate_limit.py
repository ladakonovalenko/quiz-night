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
