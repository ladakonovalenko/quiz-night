"""Readiness checks shared by GET /ready and the quiz_ready metric."""

import logging

import redis
from django.db import connection

from common.app_settings import AppSettings

logger = logging.getLogger(__name__)


def readiness_checks(settings: AppSettings) -> dict[str, str]:
    """{"database": "ok"|"error", ["redis": ...]}: used by /ready and by quiz_ready."""
    checks = {"database": _check_database()}
    if settings.state_store == "redis":  # games live in Redis: no Redis, no games
        checks["redis"] = _check_redis(settings.redis_url)
    return checks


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
