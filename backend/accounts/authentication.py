"""Who is the host? `Authorization: Bearer <JWT>` first, else the qn_access cookie.

The cookie is sent by the browser on its own, so a write made with it must prove it
came from our page (double-submit CSRF, S-08): the X-CSRF-Token header must equal the
qn_csrf cookie, which only pages of our own site can read. A Bearer header is never
added by the browser on its own, so it needs no such proof.
"""

import hmac
from typing import Any, cast

from rest_framework.request import Request
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from accounts.cookies import ACCESS_COOKIE, CSRF_COOKIE, CSRF_HEADER
from accounts.models import Host
from accounts.tokens import HostAccessToken
from common.errors import AppError, unauthorized

SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


def csrf_failed() -> AppError:
    return AppError(403, "csrf_failed", "Missing or wrong X-CSRF-Token header")


def check_csrf(request: Any) -> None:
    """Raises 403 csrf_failed unless X-CSRF-Token equals the qn_csrf cookie."""
    expected = request.COOKIES.get(CSRF_COOKIE, "")
    sent = request.META.get(CSRF_HEADER, "")
    if not expected or not sent or not hmac.compare_digest(expected, sent):
        raise csrf_failed()


class HostJWTAuthentication(JWTAuthentication):
    def authenticate_header(self, request: Request) -> str:
        return "Bearer"  # makes DRF answer 401 (not 403) when no credentials are sent

    def get_validated_token(self, raw_token: bytes | str) -> Any:
        try:
            return HostAccessToken(raw_token)  # type: ignore[arg-type]
        except TokenError as error:
            raise unauthorized("invalid_token", "Token is invalid or expired") from error

    def get_user(self, validated_token: Any) -> Host:  # type: ignore[override]
        try:
            return cast(Host, super().get_user(validated_token))
        except InvalidToken as error:
            raise unauthorized("invalid_token", "Token is invalid or expired") from error

    def authenticate(self, request: Request) -> tuple[Host, Any] | None:  # type: ignore[override]
        header = self.get_header(request)
        if header is not None:
            parts = header.split()
            if len(parts) == 2 and parts[0].lower() == b"bearer":
                token = self.get_validated_token(parts[1])
                return self.get_user(token), token
            # "Bearer" without a token, or another scheme: as if the header were missing,
            # like the FastAPI version (audit P-04); the cookie may still sign in.
        raw = request.COOKIES.get(ACCESS_COOKIE)
        if not raw:
            return None
        token = self.get_validated_token(raw)
        user = self.get_user(token)
        if request.method not in SAFE_METHODS:
            check_csrf(request)
        return user, token
