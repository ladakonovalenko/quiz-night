"""POST /auth/register, /auth/login, /auth/refresh, /auth/logout, /auth/ws-ticket;
GET /auth/me.

Sign-in, refresh and logout answer with cookies, never with a token in the body (S-08):
a token the page's JavaScript can read is a token an injected script can steal.
"""

import contextlib
from typing import Any, cast

from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError

from accounts.authentication import HostJWTAuthentication, check_csrf
from accounts.cookies import REFRESH_COOKIE, clear_auth_cookies, set_auth_cookies
from accounts.models import Host
from accounts.serializers import (
    HostSerializer,
    LoginSerializer,
    RegisterSerializer,
    SignedInSerializer,
    WsTicketRequestSerializer,
    WsTicketSerializer,
)
from accounts.tickets import TICKET_SECONDS
from accounts.tokens import HostRefreshToken, refresh_token_for
from common.errors import conflict, not_found, unauthorized
from common.runtime import runtime_of
from common.security import hash_password, verify_password
from common.throttling import AuthThrottle
from games.models import Game
from games.services import normalize_game_code

_dummy_hash_cache: dict[int, str] = {}


def _dummy_hash(rounds: int) -> str:
    # Checked when the email is unknown, so "no such email" takes as long as "wrong password".
    if rounds not in _dummy_hash_cache:
        _dummy_hash_cache[rounds] = hash_password("timing-equalizer", rounds)
    return _dummy_hash_cache[rounds]


def _signed_in(host: Host, status_code: int) -> Response:
    """The host in the body; the tokens in httpOnly cookies."""
    response = Response(SignedInSerializer({"host": host}).data, status=status_code)
    set_auth_cookies(response, refresh_token_for(host))
    return response


class RegisterView(APIView):
    throttle_classes = [AuthThrottle]

    @extend_schema(request=RegisterSerializer, responses={201: SignedInSerializer})
    def post(self, request: Request) -> Response:
        data = RegisterSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].strip().lower()
        if Host.objects.filter(email=email).exists():
            raise conflict("email_taken", "An account with this email already exists")
        host = Host(email=email, display_name=data.validated_data["display_name"])
        host.set_password(
            data.validated_data["password"], rounds=runtime_of(request).settings.bcrypt_rounds
        )
        try:
            with transaction.atomic():
                host.save()
        except IntegrityError as error:  # two registrations at the same moment
            raise conflict("email_taken", "An account with this email already exists") from error
        return _signed_in(host, status.HTTP_201_CREATED)


class LoginView(APIView):
    throttle_classes = [AuthThrottle]

    @extend_schema(request=LoginSerializer, responses={200: SignedInSerializer})
    def post(self, request: Request) -> Response:
        data = LoginSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].strip().lower()
        host = Host.objects.filter(email=email, is_active=True).first()
        rounds = runtime_of(request).settings.bcrypt_rounds
        password_hash = host.password if host else _dummy_hash(rounds)
        password_ok = verify_password(data.validated_data["password"], password_hash)
        if host is None or not password_ok:
            raise unauthorized("invalid_credentials", "Email or password is incorrect")
        return _signed_in(host, status.HTTP_200_OK)


class MeView(APIView):
    authentication_classes = [HostJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: HostSerializer})
    def get(self, request: Request) -> Response:
        return Response(HostSerializer(cast(Host, request.user)).data)


def host_of(request: Request) -> Any:
    return request.user


class RefreshView(APIView):
    """New cookies for a valid refresh cookie. The used refresh token is blacklisted, so
    a stolen copy works at most once and then never again (rotation, S-07)."""

    authentication_classes: list[type] = []

    @extend_schema(request=None, responses={200: SignedInSerializer})
    def post(self, request: Request) -> Response:
        raw = request.COOKIES.get(REFRESH_COOKIE)
        if not raw:
            raise unauthorized("not_authenticated", "No refresh cookie")
        check_csrf(request)
        try:
            old = HostRefreshToken(raw)  # type: ignore[arg-type]
            old.check_blacklist()
        except TokenError as error:
            raise unauthorized("invalid_token", "Refresh token is invalid or expired") from error
        host = Host.objects.filter(id=old["sub"], is_active=True).first()
        if host is None:
            raise unauthorized("invalid_token", "Refresh token is invalid or expired")
        old.blacklist()
        return _signed_in(host, status.HTTP_200_OK)


class LogoutView(APIView):
    """Revokes the refresh token and clears the cookies. Always 204."""

    authentication_classes: list[type] = []

    @extend_schema(request=None, responses={204: None})
    def post(self, request: Request) -> Response:
        raw = request.COOKIES.get(REFRESH_COOKIE)
        if raw:
            check_csrf(request)
            with contextlib.suppress(TokenError):  # already invalid: nothing to revoke
                HostRefreshToken(raw).blacklist()  # type: ignore[arg-type]
        response = Response(status=status.HTTP_204_NO_CONTENT)
        clear_auth_cookies(response)
        return response


class WsTicketView(APIView):
    """A one-time, 30-second ticket that opens the host's WebSocket of one game."""

    authentication_classes = [HostJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(request=WsTicketRequestSerializer, responses={201: WsTicketSerializer})
    def post(self, request: Request) -> Response:
        data = WsTicketRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        code = normalize_game_code(data.validated_data["game_code"])
        host = cast(Host, request.user)
        game = (
            Game.objects.filter(code=code, host_id=host.id).order_by("-created_at").first()
            if code
            else None
        )
        if game is None:
            raise not_found("game_not_found", "No game with this code")
        tickets = runtime_of(request).services["ws_tickets"]
        body = {"ticket": tickets.issue(host.id, game.id), "expires_in": TICKET_SECONDS}
        return Response(WsTicketSerializer(body).data, status=status.HTTP_201_CREATED)
