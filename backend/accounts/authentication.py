"""`Authorization: Bearer <JWT>` -> request.user is the Host."""

from typing import Any, cast

from rest_framework.request import Request
from rest_framework_simplejwt.authentication import JWTAuthentication
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError

from accounts.models import Host
from accounts.tokens import HostAccessToken
from common.errors import unauthorized


class HostJWTAuthentication(JWTAuthentication):
    def authenticate_header(self, request: Request) -> str:
        return "Bearer"  # makes DRF answer 401 (not 403) when the header is missing

    def get_validated_token(self, raw_token: bytes) -> Any:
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
        if header is None:
            return None
        parts = header.split()
        if len(parts) != 2 or parts[0].lower() != b"bearer":
            # "Bearer" without a token, or another scheme: as if the header were missing,
            # like the FastAPI version (DRF then answers not_authenticated, audit P-04).
            return None
        raw = parts[1]
        token = self.get_validated_token(raw)
        return self.get_user(token), token
