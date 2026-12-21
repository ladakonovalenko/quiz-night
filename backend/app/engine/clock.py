"""Time as a dependency.

The engine never asks the system for the time: whoever calls it passes `now`.
Production code passes SystemClock().now(); tests use FakeClock and move time by hand.
"""

from datetime import UTC, datetime, timedelta
from typing import Protocol


class Clock(Protocol):
    def now(self) -> datetime: ...


class SystemClock:
    def now(self) -> datetime:
        return datetime.now(UTC)


class FakeClock:
    """A clock that only moves when the test says so."""

    def __init__(self, start: datetime | None = None) -> None:
        self._now = start or datetime(2026, 1, 1, 19, 0, tzinfo=UTC)

    def now(self) -> datetime:
        return self._now

    def advance(self, seconds: float = 0, milliseconds: float = 0) -> datetime:
        self._now += timedelta(seconds=seconds, milliseconds=milliseconds)
        return self._now

    def set(self, moment: datetime) -> None:
        self._now = moment


def to_ms(moment: datetime) -> int:
    """Unix time in milliseconds: the format browsers use (Date.now())."""
    return int(moment.timestamp() * 1000)


def ms_between(start: datetime, end: datetime) -> int:
    return int((end - start) / timedelta(milliseconds=1))
