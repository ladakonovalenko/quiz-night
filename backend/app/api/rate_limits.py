"""Per-IP request limits for sensitive REST endpoints (login, register, join)."""

from collections.abc import Callable

from fastapi import Request, status
from starlette.requests import HTTPConnection

from app.errors import AppError
from app.realtime.rate_limit import SlidingWindow


def client_ip(connection: HTTPConnection) -> str:
    """Client IP of a request or a WebSocket."""
    # Behind a proxy uvicorn's --proxy-headers puts the real client IP here.
    return connection.client.host if connection.client else "unknown"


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
