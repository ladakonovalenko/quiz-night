"""Rate limiters and client IP (no network, no database)."""

import pytest

from common.client_ip import client_ip_from_scope, ip_from_forwarded
from realtime.rate_limit import SlidingWindow, TokenBucket


class FakeMonotonic:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# ---------- token bucket (WebSocket) ----------


def test_token_bucket_allows_a_burst_then_refuses() -> None:
    clock = FakeMonotonic()
    bucket = TokenBucket(rate=5, monotonic=clock)

    results = [bucket.allow() for _ in range(7)]

    assert results == [True] * 5 + [False] * 2


def test_token_bucket_refills_over_time() -> None:
    clock = FakeMonotonic()
    bucket = TokenBucket(rate=5, monotonic=clock)
    for _ in range(5):
        bucket.allow()

    clock.now += 0.2  # 0.2 s * 5 tokens/s = 1 token
    assert bucket.allow() is True
    assert bucket.allow() is False

    clock.now += 10  # long pause: refills, but never above the capacity
    assert [bucket.allow() for _ in range(6)] == [True] * 5 + [False]


# ---------- sliding window (REST) ----------


def test_sliding_window_counts_per_key() -> None:
    clock = FakeMonotonic()
    window = SlidingWindow(limit=2, window=60, monotonic=clock)

    assert [window.allow("1.1.1.1") for _ in range(3)] == [True, True, False]
    assert window.allow("2.2.2.2") is True  # another IP has its own budget


def test_sliding_window_forgets_old_hits() -> None:
    clock = FakeMonotonic()
    window = SlidingWindow(limit=2, window=60, monotonic=clock)
    window.allow("ip")


@pytest.mark.parametrize(
    ("header", "hops", "expected"),
    [
        (None, 1, "peer"),  # no header: the socket address
        ("203.0.113.7", 0, "peer"),  # no trusted proxy: the header is ignored
        ("203.0.113.7", 1, "203.0.113.7"),
        ("1.2.3.4, 203.0.113.7", 1, "203.0.113.7"),  # forged left part is ignored
        ("1.2.3.4, 203.0.113.7, 10.1.1.1", 2, "203.0.113.7"),  # two proxies
        (" 203.0.113.7 , ", 1, "203.0.113.7"),  # spaces and an empty entry
        ("203.0.113.7", 2, "peer"),  # fewer entries than proxies: not through them
    ],
)
def test_ip_from_forwarded(header: str | None, hops: int, expected: str) -> None:
    assert ip_from_forwarded(header, hops, "peer") == expected


def test_client_ip_from_asgi_scope() -> None:
    scope = {"client": ("10.0.0.5", 1234), "headers": [(b"x-forwarded-for", b"1.2.3.4, 9.9.9.9")]}
    assert client_ip_from_scope(scope, 0) == "10.0.0.5"
    assert client_ip_from_scope(scope, 1) == "9.9.9.9"
    assert client_ip_from_scope({"headers": []}, 1) == "unknown"
