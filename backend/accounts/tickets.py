"""One-time WebSocket tickets for the host (S-08).

A browser cannot put cookies of another path or a header on a WebSocket handshake in a
way we control, and a JWT in the URL ends up in logs. So the page asks
POST /auth/ws-ticket {game_code} (cookie + CSRF) and gets a random ticket that
    - opens a socket of THIS game only,
    - works ONCE (redeemed atomically: GETDEL in Redis),
    - expires after 30 s.
Only a hash of the ticket is stored. Redis is shared by all instances; the memory
store is for a single process (development, tests).
"""

import hashlib
import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol

TICKET_SECONDS = 30


@dataclass(frozen=True)
class TicketClaim:
    host_id: int
    game_id: int


class TicketStore(Protocol):
    def issue(self, host_id: int, game_id: int) -> str: ...
    def redeem(self, ticket: str) -> TicketClaim | None: ...


def _key(ticket: str) -> str:
    return hashlib.sha256(ticket.encode("utf-8")).hexdigest()


class MemoryTickets:
    def __init__(self, monotonic: Callable[[], float] = time.monotonic) -> None:
        self._monotonic = monotonic
        self._items: dict[str, tuple[TicketClaim, float]] = {}
        self._lock = threading.Lock()

    def issue(self, host_id: int, game_id: int) -> str:
        ticket = secrets.token_urlsafe(32)
        expires = self._monotonic() + TICKET_SECONDS
        with self._lock:
            now = self._monotonic()
            self._items = {k: v for k, v in self._items.items() if v[1] > now}
            self._items[_key(ticket)] = (TicketClaim(host_id, game_id), expires)
        return ticket

    def redeem(self, ticket: str) -> TicketClaim | None:
        with self._lock:
            item = self._items.pop(_key(ticket), None)
        if item is None or item[1] <= self._monotonic():
            return None
        return item[0]


class RedisTickets:
    def __init__(self, client: Any, prefix: str) -> None:
        self._client = client
        self._prefix = f"{prefix}:wsticket:"

    @classmethod
    def from_url(cls, url: str, prefix: str, timeout: float) -> "RedisTickets":
        import redis

        client = redis.Redis.from_url(url, socket_timeout=timeout, socket_connect_timeout=timeout)
        return cls(client, prefix)

    def issue(self, host_id: int, game_id: int) -> str:
        ticket = secrets.token_urlsafe(32)
        self._client.set(self._prefix + _key(ticket), f"{host_id}:{game_id}", ex=TICKET_SECONDS)
        return ticket

    def redeem(self, ticket: str) -> TicketClaim | None:
        raw = self._client.getdel(self._prefix + _key(ticket))  # one use, atomically
        if raw is None:
            return None
        host_id, game_id = (int(part) for part in raw.decode().split(":"))
        return TicketClaim(host_id, game_id)
