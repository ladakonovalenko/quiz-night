"""The Django admin sign-in, limited like /auth/login (audit S-01).

Every host may open the admin (it is their quiz editor) with the same password as the
API. Posts to the admin login form therefore count in the same per-IP window as
/auth/login and /auth/register ("auth", REST_AUTH_PER_MINUTE), shared by all instances
through Redis. Showing the form is not limited.
"""

from typing import Any

from django.contrib import admin
from django.http import HttpRequest, HttpResponse

from common.client_ip import client_ip_from_scope, ip_from_forwarded
from common.throttling import Window, window

_fallback: dict[str, Window] = {}


def _limiter_and_ip(request: HttpRequest) -> tuple[Window, str]:
    scope = getattr(request, "scope", None)
    runtime = scope.get("quiz_runtime") if scope else None
    if scope is not None and runtime is not None:  # our ASGI app (production, most tests)
        ip = client_ip_from_scope(scope, runtime.settings.trusted_proxy_hops)
        return runtime.services["rest_limiters"]["auth"], ip
    # Django's test client or WSGI: no runtime in the request; one window per process.
    from django.conf import settings

    app: Any = settings.APP
    if "auth" not in _fallback:
        _fallback["auth"] = window(app, "auth", app.rest_auth_per_minute)
    ip = ip_from_forwarded(
        request.headers.get("X-Forwarded-For"),
        app.trusted_proxy_hops,
        request.META.get("REMOTE_ADDR", "unknown"),
    )
    return _fallback["auth"], ip


def limited_admin_login(request: HttpRequest, **kwargs: Any) -> HttpResponse:
    if request.method == "POST":
        limiter, ip = _limiter_and_ip(request)
        if not limiter.allow(ip):
            seconds = limiter.retry_after(ip)
            return HttpResponse(
                f"Too many sign-in attempts. Try again in {seconds} s.",
                status=429,
                content_type="text/plain; charset=utf-8",
                headers={"Retry-After": str(seconds)},
            )
    return admin.site.login(request, **kwargs)
