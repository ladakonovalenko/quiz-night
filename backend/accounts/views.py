"""POST /auth/register, POST /auth/login, GET /auth/me."""

from typing import Any, cast

from django.db import IntegrityError, transaction
from drf_spectacular.utils import extend_schema
from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.authentication import HostJWTAuthentication
from accounts.models import Host
from accounts.serializers import (
    HostSerializer,
    LoginSerializer,
    RegisterSerializer,
    TokenResponseSerializer,
)
from accounts.tokens import access_token_for
from common.errors import conflict, unauthorized
from common.runtime import runtime_of
from common.security import hash_password, verify_password
from common.throttling import AuthThrottle

_dummy_hash_cache: dict[int, str] = {}


def _dummy_hash(rounds: int) -> str:
    # Checked when the email is unknown, so "no such email" takes as long as "wrong password".
    if rounds not in _dummy_hash_cache:
        _dummy_hash_cache[rounds] = hash_password("timing-equalizer", rounds)
    return _dummy_hash_cache[rounds]


def _token_response(host: Host, status_code: int) -> Response:
    body = {"access_token": access_token_for(host), "token_type": "bearer", "host": host}
    return Response(TokenResponseSerializer(body).data, status=status_code)


class RegisterView(APIView):
    throttle_classes = [AuthThrottle]

    @extend_schema(request=RegisterSerializer, responses={201: TokenResponseSerializer})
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
        return _token_response(host, status.HTTP_201_CREATED)


class LoginView(APIView):
    throttle_classes = [AuthThrottle]

    @extend_schema(request=LoginSerializer, responses={200: TokenResponseSerializer})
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
        return _token_response(host, status.HTTP_200_OK)


class MeView(APIView):
    authentication_classes = [HostJWTAuthentication]
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: HostSerializer})
    def get(self, request: Request) -> Response:
        return Response(HostSerializer(cast(Host, request.user)).data)


def host_of(request: Request) -> Any:
    return request.user
