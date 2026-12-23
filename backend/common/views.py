import hmac
import ipaddress
import logging

import redis
from django.db import connection
from django.http import HttpResponse
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from common import __version__
from common.metrics import render
from common.runtime import runtime_of

logger = logging.getLogger(__name__)


class HealthView(APIView):
    """GET /health: is the process up? No database query (load balancers call it often)."""

    @extend_schema(
        responses=inline_serializer(
            "Health",
            {
                "status": serializers.CharField(),
                "version": serializers.CharField(),
                "env": serializers.CharField(),
            },
        )
    )
    def get(self, request: Request) -> Response:
        settings = runtime_of(request).settings
        return Response({"status": "ok", "version": __version__, "env": settings.app_env})


class ReadyView(APIView):
    """GET /ready: can this instance serve games right now? Checks Postgres and Redis.

    /health says "the process is up" (restart it if not); /ready says "send it traffic"
    (a load balancer or deploy script waits for 200 before switching to it).
    """

    @extend_schema(
        responses={
            (200, "application/json"): inline_serializer(
                "Ready",
                {
                    "status": serializers.CharField(),
                    "checks": serializers.DictField(child=serializers.CharField()),
                },
            ),
            (503, "application/json"): OpenApiTypes.OBJECT,
        }
    )
    def get(self, request: Request) -> Response:
        settings = runtime_of(request).settings
        checks = {"database": _check_database()}
        if settings.state_store == "redis":  # games live in Redis: no Redis, no games
            checks["redis"] = _check_redis(settings.redis_url)
        ok = all(value == "ok" for value in checks.values())
        return Response(
            {"status": "ready" if ok else "not_ready", "checks": checks},
            status=200 if ok else 503,
        )


# Loopback and the private ranges (RFC 1918, IPv6 unique local). Not ipaddress.is_private:
# it also counts documentation and other reserved ranges as private.
PRIVATE_NETWORKS = [
    ipaddress.ip_network(n)
    for n in ("127.0.0.0/8", "10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "::1/128", "fc00::/7")
]


def _direct_from_private_network(request: Request) -> bool:
    if "X-Forwarded-For" in request.headers:
        return False
    try:
        address = ipaddress.ip_address(request.META.get("REMOTE_ADDR", ""))
    except ValueError:
        return False
    return any(address in network for network in PRIVATE_NETWORKS)


def _check_database() -> str:
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
        return "ok"
    except Exception as error:
        logger.warning("Readiness: database check failed: %s", error)
        return "error"


def _check_redis(url: str) -> str:
    client = redis.Redis.from_url(url, socket_timeout=1, socket_connect_timeout=1)
    try:
        client.ping()
        return "ok"
    except Exception as error:
        logger.warning("Readiness: Redis check failed: %s", error)
        return "error"
    finally:
        client.close()


@extend_schema(exclude=True)
class MetricsView(APIView):
    """GET /metrics in the Prometheus text format (see common/metrics.py)."""

    def get(self, request: Request) -> HttpResponse:
        token = runtime_of(request).settings.metrics_token
        if token:
            sent = request.headers.get("Authorization", "").removeprefix("Bearer ")
            if not hmac.compare_digest(sent.encode(), token.encode()):
                return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
        elif not _direct_from_private_network(request):
            # No token: only a scraper inside the private network that talks to this
            # instance directly (audit S-05). Through a proxy or from outside: not found.
            return HttpResponse(status=404)
        body, content_type = render()
        return HttpResponse(body, content_type=content_type)
