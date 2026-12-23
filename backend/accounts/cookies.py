"""The host's tokens as cookies (S-08): the page's JavaScript never holds them.

    qn_access   httpOnly  Path=/                 the access JWT, sent with every API call
    qn_refresh  httpOnly  Path=<prefix>/auth/    the refresh JWT, only for refresh/logout
    qn_csrf     readable  Path=/                 double-submit CSRF value (see authentication)

SameSite=Lax: the browser leaves the cookies out of requests that another site's page
starts (except plain navigations), and the CSRF header covers the rest. Secure in
production. The app and the API share one site, so these are first-party cookies.
"""

import secrets
from datetime import timedelta

from django.conf import settings
from django.http import HttpResponse

from accounts.tokens import HostRefreshToken
from games.engine.errors import expect_type

ACCESS_COOKIE = "qn_access"
REFRESH_COOKIE = "qn_refresh"
CSRF_COOKIE = "qn_csrf"
CSRF_HEADER = "HTTP_X_CSRF_TOKEN"  # X-CSRF-Token as Django's META key


def _refresh_path() -> str:
    return f"{settings.APP.api_path_prefix}/auth/"


def _seconds(lifetime: object) -> int:
    return int(expect_type(lifetime, timedelta).total_seconds())


def set_auth_cookies(response: HttpResponse, refresh: HostRefreshToken) -> None:
    jwt = settings.SIMPLE_JWT
    secure = settings.APP.secure_cookies
    common = {"secure": secure, "samesite": "Lax"}
    response.set_cookie(
        ACCESS_COOKIE,
        str(refresh.access_token),
        max_age=_seconds(jwt["ACCESS_TOKEN_LIFETIME"]),
        path="/",
        httponly=True,
        **common,  # type: ignore[arg-type]
    )
    refresh_age = _seconds(jwt["REFRESH_TOKEN_LIFETIME"])
    response.set_cookie(
        REFRESH_COOKIE,
        str(refresh),
        max_age=refresh_age,
        path=_refresh_path(),
        httponly=True,
        **common,  # type: ignore[arg-type]
    )
    # A new random value on every sign-in and refresh; the page echoes it in a header.
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        max_age=refresh_age,
        path="/",
        httponly=False,
        **common,  # type: ignore[arg-type]
    )


def clear_auth_cookies(response: HttpResponse) -> None:
    secure = settings.APP.secure_cookies
    for name, path in (
        (ACCESS_COOKIE, "/"),
        (REFRESH_COOKIE, _refresh_path()),
        (CSRF_COOKIE, "/"),
    ):
        response.set_cookie(
            name,
            "",
            max_age=0,
            path=path,
            secure=secure,
            samesite="Lax",
            httponly=name != CSRF_COOKIE,
        )
