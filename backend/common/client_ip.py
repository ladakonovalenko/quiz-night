"""Client IP, safe against a forged X-Forwarded-For (audit A-01, D-15)."""

from collections.abc import Iterable, Mapping
from typing import Any


def ip_from_forwarded(header: str | None, hops: int, peer: str) -> str:
    """The client IP as seen by the outermost trusted proxy.

    Each proxy APPENDS the address it received the request from, so with `hops` trusted
    proxies the client is `hops` entries from the right. Entries further left come from
    the client itself and can be anything.
    """
    if hops <= 0 or not header:
        return peer
    entries = [part.strip() for part in header.split(",") if part.strip()]
    if len(entries) < hops:
        return peer  # fewer entries than proxies: the header did not come through them
    return entries[-hops]


def client_ip_from_scope(scope: Mapping[str, Any], hops: int) -> str:
    """For an ASGI scope (HTTP request or WebSocket)."""
    client = scope.get("client")
    peer = client[0] if client else "unknown"
    headers: Iterable[tuple[bytes, bytes]] = scope.get("headers") or []
    forwarded = None
    for name, value in headers:
        if name == b"x-forwarded-for":
            forwarded = value.decode("latin-1")
    return ip_from_forwarded(forwarded, hops, peer)
