"""Host JWTs via djangorestframework-simplejwt.

Access token: {"sub": "<host id>", "type": "host", "iat", "exp", "jti"}, 15 minutes
(JWT_ACCESS_MINUTES). Refresh token: type "refresh", 14 days (JWT_REFRESH_DAYS), rotated
on every use; the used one goes to the blacklist (S-07). HS256 with JWT_SECRET; the
algorithm list is fixed in the settings, a token never chooses its own algorithm.
"""

from typing import Any, cast

from rest_framework_simplejwt.tokens import AccessToken, RefreshToken

TOKEN_TYPE_HOST = "host"


class HostAccessToken(AccessToken):
    token_type = TOKEN_TYPE_HOST


class HostRefreshToken(RefreshToken):
    # The access token minted from a refresh token is a host token too.
    access_token_class = HostAccessToken


def access_token_for(host: Any) -> str:
    """A bare access token, for programs and tests (the browser gets cookies)."""
    return str(HostAccessToken.for_user(host))


def refresh_token_for(host: Any) -> HostRefreshToken:
    """A new refresh token (recorded as outstanding, so it can be blacklisted)."""
    return cast(HostRefreshToken, HostRefreshToken.for_user(host))
