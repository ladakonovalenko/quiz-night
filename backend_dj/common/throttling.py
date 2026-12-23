"""Per-IP limits for login, registration and joining, as DRF throttles.

The counters live in the app Runtime (one SlidingWindow per bucket), so a test can
start an app with its own limits. Like the FastAPI version, counts are per instance
(audit A-11: move them to Redis when there is more than one instance).
"""

from typing import Any, ClassVar

from rest_framework.request import Request
from rest_framework.throttling import BaseThrottle

from common.client_ip import client_ip_from_scope
from common.runtime import runtime_of
from realtime.rate_limit import SlidingWindow


def rest_limiters(settings: Any) -> dict[str, SlidingWindow]:
    return {
        "auth": SlidingWindow(settings.rest_auth_per_minute),
        "join": SlidingWindow(settings.rest_join_per_minute),
        "lookup": SlidingWindow(settings.rest_lookup_per_minute),
    }


class IpThrottle(BaseThrottle):
    bucket: ClassVar[str]

    def allow_request(self, request: Request, view: Any) -> bool:
        runtime = runtime_of(request)
        limiter: SlidingWindow = runtime.services["rest_limiters"][self.bucket]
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
