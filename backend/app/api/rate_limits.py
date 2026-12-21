"""Per-IP request limits for sensitive REST endpoints (login, register, join)."""

from collections.abc import Callable

from fastapi import Request, status
from starlette.requests import HTTPConnection

from app.errors import AppError
from app.realtime.rate_limit import SlidingWindow


def ip_from_forwarded(header: str | None, hops: int, peer: str) -> str:
    """The client IP as seen by the outermost trusted proxy.

    Each proxy APPENDS the address it received the request from, so with `hops` trusted
    proxies the client is `hops` entries from the right. Entries further left come from the
    client itself and can be anything (a forged "X-Forwarded-For: 1.2.3.4" would otherwise
    give every request a fresh rate-limit bucket).
    """
    if hops <= 0 or not header:
        return peer
    entries = [part.strip() for part in header.split(",") if part.strip()]
    if len(entries) < hops:
        return peer  # fewer entries than proxies: the header did not come through them
    return entries[-hops]


def client_ip(connection: HTTPConnection) -> str:
    """Client IP of a request or a WebSocket, safe against forged X-Forwarded-For."""
    peer = connection.client.host if connection.client else "unknown"
    hops: int = connection.app.state.settings.trusted_proxy_hops
    return ip_from_forwarded(connection.headers.get("x-forwarded-for"), hops, peer)


def limit_by_ip(bucket_name: str) -> Callable[[Request], None]:
    """FastAPI dependency: raises 429 when the IP exceeds the bucket's limit."""

    def dependency(request: Request) -> None:
        limiter: SlidingWindow = request.app.state.rest_limiters[bucket_name]
        ip = client_ip(request)
        if not limiter.allow(ip):
            raise AppError(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "rate_limited",
                f"Too many requests, try again in {limiter.retry_after(ip)} s",
            )

    return dependency
