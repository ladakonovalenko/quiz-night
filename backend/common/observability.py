"""Logs with context, optional Sentry.

Every log line knows which request (request_id) and which game (game_code) it belongs
to, so one user's problem can be found among thousands of lines:

    {"time": "...", "level": "WARNING", "logger": "realtime.hub", "message": "...",
     "request_id": "3f2a...", "game_code": "K7MP4Q", "instance": "web1"}

The ids live in context variables: set once at the start of an HTTP request or a
WebSocket connection, they reach every log call made while handling it.
"""

import json
import logging
import re
import time
import uuid
from collections.abc import Callable
from contextvars import ContextVar
from datetime import UTC, datetime
from typing import Any

from django.http import HttpRequest, HttpResponse

from common.app_settings import AppSettings
from realtime.logging_setup import redact

request_id_var: ContextVar[str] = ContextVar("request_id", default="-")
game_code_var: ContextVar[str] = ContextVar("game_code", default="-")

REQUEST_ID_HEADER = "X-Request-ID"
# A request id from outside (a proxy, the frontend) is kept only if it looks harmless:
# it ends up in log lines, so no spaces, quotes or newlines.
_SAFE_ID = re.compile(r"^[A-Za-z0-9._-]{8,64}$")


def new_request_id(incoming: str | None) -> str:
    if incoming and _SAFE_ID.fullmatch(incoming):
        return incoming
    return uuid.uuid4().hex


class ContextFilter(logging.Filter):
    """Adds request_id, game_code and instance to every record."""

    def __init__(self, instance: str = "") -> None:
        super().__init__()
        self.instance = instance or "-"

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id_var.get()
        record.game_code = game_code_var.get()
        record.instance = self.instance
        return True


class JsonFormatter(logging.Formatter):
    """One JSON object per line. Tokens in messages are masked (realtime.logging_setup)."""

    def format(self, record: logging.LogRecord) -> str:
        data: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
            "request_id": getattr(record, "request_id", "-"),
            "game_code": getattr(record, "game_code", "-"),
            "instance": getattr(record, "instance", "-"),
        }
        if record.exc_info:
            data["exception"] = redact(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=False)


TEXT_FORMAT = "%(asctime)s %(levelname)s %(name)s [%(request_id)s %(game_code)s] %(message)s"


def logging_config(app: AppSettings) -> dict[str, Any]:
    """Django LOGGING: our handler for the root logger and for uvicorn's own loggers."""
    formatter: dict[str, Any] = (
        {"()": JsonFormatter} if app.log_format == "json" else {"format": TEXT_FORMAT}
    )
    handler = {
        "class": "logging.StreamHandler",
        "formatter": "main",
        "filters": ["context"],
    }
    # uvicorn configures these before Django loads: replace their handlers with ours.
    uvicorn = {"handlers": ["console"], "level": app.log_level, "propagate": False}
    # uvicorn's access line is written outside the request (no request_id): the
    # middleware below writes a better one ("quiz.access"), so silence uvicorn's.
    uvicorn_access = {**uvicorn, "level": "WARNING"}
    return {
        "version": 1,
        "disable_existing_loggers": False,
        "filters": {"context": {"()": ContextFilter, "instance": app.instance_name}},
        "formatters": {"main": formatter},
        "handlers": {"console": handler},
        "root": {"handlers": ["console"], "level": app.log_level},
        "loggers": {
            "uvicorn": uvicorn,
            "uvicorn.error": uvicorn,
            "uvicorn.access": uvicorn_access,
        },
    }


access_logger = logging.getLogger("quiz.access")


class RequestIdMiddleware:
    """Gives every HTTP request an id (X-Request-ID in and out), notes the game code and
    writes one access line per request: method, path (tokens masked), status, time."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        request_id = new_request_id(request.headers.get(REQUEST_ID_HEADER))
        id_token = request_id_var.set(request_id)
        code_token = game_code_var.set("-")
        started = time.perf_counter()
        try:
            response = self.get_response(request)
            access_logger.info(
                "%s %s %s %.1fms",
                request.method,
                redact(request.get_full_path()),
                response.status_code,
                (time.perf_counter() - started) * 1000,
            )
        finally:
            request_id_var.reset(id_token)
            game_code_var.reset(code_token)
        response[REQUEST_ID_HEADER] = request_id
        return response

    def process_view(
        self, request: HttpRequest, view: object, args: object, kwargs: dict[str, Any]
    ) -> None:
        code = kwargs.get("code")
        if isinstance(code, str):
            game_code_var.set(code.upper()[:12])


# Request parts never sent: the body (passwords at sign-in), cookies (sessions) and every
# header but a few harmless ones (Authorization, Cookie and X-CSRF-Token carry secrets).
_SAFE_HEADERS = {"user-agent", "accept", "accept-language", "content-type", "referer", "host"}


def release() -> str:
    """quiz-night@<commit>: Render sets RENDER_GIT_COMMIT; APP_RELEASE overrides it."""
    import os

    from common import __version__

    explicit = os.environ.get("APP_RELEASE", "").strip()
    if explicit:
        return explicit
    commit = os.environ.get("RENDER_GIT_COMMIT", "").strip()
    return f"quiz-night@{commit[:12]}" if commit else f"quiz-night@{__version__}"


def scrub_event(event: Any, _hint: Any = None) -> Any:
    """before_send: nothing secret or personal leaves the server."""
    request = event.get("request")
    if isinstance(request, dict):
        request.pop("data", None)
        request.pop("cookies", None)
        request.pop("env", None)
        headers = request.get("headers")
        if isinstance(headers, dict):
            request["headers"] = {k: v for k, v in headers.items() if k.lower() in _SAFE_HEADERS}
        for key in ("url", "query_string"):
            if isinstance(request.get(key), str):
                request[key] = redact(request[key])
    event.pop("user", None)
    for exception in (event.get("exception") or {}).get("values") or []:
        if isinstance(exception.get("value"), str):
            exception["value"] = redact(exception["value"])
    for key in ("message", "logentry"):
        entry = event.get(key)
        if isinstance(entry, str):
            event[key] = redact(entry)
        elif isinstance(entry, dict):
            for part in ("message", "formatted"):
                if isinstance(entry.get(part), str):
                    entry[part] = redact(entry[part])
    breadcrumbs = event.get("breadcrumbs")
    values = breadcrumbs.get("values") if isinstance(breadcrumbs, dict) else breadcrumbs
    for crumb in values or []:
        scrub_breadcrumb(crumb)
    return event


def scrub_breadcrumb(crumb: Any, _hint: Any = None) -> Any:
    if isinstance(crumb, dict):
        if isinstance(crumb.get("message"), str):
            crumb["message"] = redact(crumb["message"])
        data = crumb.get("data")
        if isinstance(data, dict):
            for key, value in list(data.items()):
                if isinstance(value, str):
                    data[key] = redact(value)
    return crumb


def init_sentry(app: AppSettings, release: str) -> bool:
    """Starts Sentry only when SENTRY_DSN is set. Returns whether it did.

    Django (HTTP), Celery (tasks in the worker) and logging: an ERROR log becomes an
    event, which is how a failing WebSocket command in a Channels consumer is reported
    (realtime/consumers.py logs it with logger.exception).
    """
    if not app.sentry_dsn:
        return False
    import sentry_sdk
    from sentry_sdk.integrations.celery import CeleryIntegration
    from sentry_sdk.integrations.django import DjangoIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration

    sentry_sdk.init(
        dsn=app.sentry_dsn,
        environment=app.app_env,
        release=release,
        # send_default_pii / data_collection left unset: the SDK's conservative defaults
        # (no IPs or user data); scrub_event below removes the rest. send_default_pii is
        # deprecated in sentry-sdk 2.x and removed in 3.0.
        max_request_body_size="never",
        # Frame variables are scrubbed by Sentry only by NAME (token, password…); a
        # variable like `query` holding "ticket=…" would be sent as is. Off entirely.
        include_local_variables=False,
        traces_sample_rate=app.sentry_traces_sample_rate,
        integrations=[
            DjangoIntegration(),
            CeleryIntegration(monitor_beat_tasks=True),  # alerts if the clean-up stops
            LoggingIntegration(level=logging.INFO, event_level=logging.ERROR),
        ],
        before_send=scrub_event,
        before_breadcrumb=scrub_breadcrumb,
    )
    return True
