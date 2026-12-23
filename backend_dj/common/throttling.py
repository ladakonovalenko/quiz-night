"""Per-IP limits for login, registration and joining, as DRF throttles.

The counters live in the app Runtime: in memory for a single instance, in Redis when
STATE_STORE=redis, so the limit holds for all instances together (audit A-11).
"""

from typing import Any, ClassVar

from rest_framework.request import Request
from rest_framework.throttling import BaseThrottle

from common.client_ip import client_ip_from_scope
from common.runtime import runtime_of
from realtime.rate_limit import RedisSlidingWindow, SlidingWindow

Window = SlidingWindow | RedisSlidingWindow


def window(settings: Any, name: str, limit: int) -> Window:
    if settings.state_store == "redis":
        return RedisSlidingWindow(settings.redis_url, settings.redis_prefix, name, limit)
    return SlidingWindow(limit)


def rest_limiters(settings: Any) -> dict[str, Window]:
    return {
        "auth": window(settings, "auth", settings.rest_auth_per_minute),
        "join": window(settings, "join", settings.rest_join_per_minute),
        "lookup": window(settings, "lookup", settings.rest_lookup_per_minute),
    }


class IpThrottle(BaseThrottle):
    bucket: ClassVar[str]

    def allow_request(self, request: Request, view: Any) -> bool:
        runtime = runtime_of(request)
        limiter: Window = runtime.services["rest_limiters"][self.bucket]
        scope = request._request.scope  # type: ignore[attr-defined]  # ASGIRequest
        self._ip = client_ip_from_scope(scope, runtime.settings.trusted_proxy_hops)
        self._limiter = limiter
        return limiter.allow(self._ip)

    def wait(self) -> float:
        return float(self._limiter.retry_after(self._ip))


class AuthThrottle(IpThrottle):
    bucket = "auth"


class JoinThrottle(IpThrottle):
    bucket = "join"


class LookupThrottle(IpThrottle):
    bucket = "lookup"
