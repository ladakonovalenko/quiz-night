"""Sentry: off without SENTRY_DSN; with it, nothing personal or secret leaves the server.

The events go through the real sentry_sdk pipeline into a transport that keeps the
envelopes instead of sending them, so the test sees exactly what would reach Sentry.
"""

import json
import logging
from collections.abc import Iterator
from typing import Any

import pytest
import sentry_sdk
from sentry_sdk.envelope import Envelope
from sentry_sdk.transport import Transport

from common import observability
from common.app_settings import AppSettings

# Built at run time: Sentry also sends a few lines of source code around each frame, and
# these must not contain the whole secrets, or the test would find them there.
S = "SECRET"
JWT, TEAM, TICKET, PASSWORD, CSRF = (f"eyJ.{S}", f"team-{S}", f"ticket-{S}", f"pw-{S}", f"csrf-{S}")
SECRET_BITS = [JWT, TEAM, TICKET, PASSWORD, CSRF]


class Captured(Transport):
    envelopes: list[Envelope] = []

    def capture_envelope(self, envelope: Envelope) -> None:
        Captured.envelopes.append(envelope)


def sent_events() -> list[dict[str, Any]]:
    events = []
    for envelope in Captured.envelopes:
        for item in envelope.items:
            if item.type == "event":
                events.append(json.loads(item.payload.get_bytes()))
    return events


@pytest.fixture
def sentry_on(monkeypatch: pytest.MonkeyPatch) -> Iterator[None]:
    Captured.envelopes = []
    real_init = sentry_sdk.init
    monkeypatch.setattr(
        sentry_sdk, "init", lambda **options: real_init(transport=Captured, **options)
    )
    app = AppSettings(_env_file=None, sentry_dsn="https://key@sentry.example/1", app_env="prod",
                      jwt_secret="x" * 40, django_secret_key="y" * 40,
                      database_url="postgresql://u:p@db/q", allowed_hosts="x",
                      frontend_origin="https://x", redis_url="redis://r")  # type: ignore[call-arg]  # fmt: skip
    assert observability.init_sentry(app, observability.release()) is True
    yield
    sentry_sdk.flush()
    sentry_sdk.init()  # no DSN: an inactive client again


def test_without_a_dsn_nothing_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    Captured.envelopes = []
    sentry_sdk.init(transport=Captured)  # no DSN
    assert observability.init_sentry(AppSettings(_env_file=None), "1.0") is False  # type: ignore[call-arg]
    sentry_sdk.capture_message("hello")
    sentry_sdk.flush()
    assert sentry_sdk.get_client().dsn is None
    assert sentry_sdk.get_client().transport is None
    assert Captured.envelopes == []


def test_backend_integrations_and_release(sentry_on: None, monkeypatch: pytest.MonkeyPatch) -> None:
    client = sentry_sdk.get_client()
    names = {integration for integration in client.integrations}
    assert {"django", "celery", "logging"} <= names
    assert client.options["environment"] == "prod"
    assert not client.options.get("send_default_pii")
    assert client.options["include_local_variables"] is False
    monkeypatch.setenv("RENDER_GIT_COMMIT", "0aa55fc0123456789")
    assert observability.release() == "quiz-night@0aa55fc01234"


def test_an_error_log_is_sent_without_secrets(sentry_on: None) -> None:
    """What a crashing WebSocket command produces: logger.exception in the consumer."""
    with sentry_sdk.new_scope() as scope:
        scope.set_context("request", {})
        scope.add_event_processor(lambda event, _hint: {**event, "request": {
            "url": f"https://x/ws/games/K7?ticket={TICKET}",
            "query_string": f"team_token={TEAM}",
            "headers": {"Authorization": f"Bearer {JWT}", "Cookie": "qn_access=a",
                        "X-Csrf-Token": CSRF, "User-Agent": "test"},
            "cookies": {"qn_refresh": JWT},
            "data": {"email": "h@example.com", "password": PASSWORD},
        }})  # fmt: skip
        sentry_sdk.add_breadcrumb(message=f"GET /ws/games/K7?token={JWT}")
        query = f"ticket={TICKET}"  # a local variable whose NAME says nothing secret
        try:
            raise RuntimeError(f"join failed for team_token={TEAM} ({len(query)})")
        except RuntimeError:
            logging.getLogger("realtime.consumers").exception("Failed to handle a command")
    sentry_sdk.flush()
    events = sent_events()
    assert len(events) == 1
    text = json.dumps(events[0])
    _where(events[0])  # prints the path of a leak, if any
    for secret in SECRET_BITS:
        assert secret not in text, secret
    request = events[0]["request"]
    assert "cookies" not in request and "data" not in request
    assert set(request["headers"]) == {"User-Agent"}
    assert request["url"].endswith("ticket=***")
    assert "user" not in events[0] or not events[0]["user"].get("ip_address")
    frames = events[0]["exception"]["values"][0]["stacktrace"]["frames"]
    assert all("vars" not in frame for frame in frames)  # no local variables at all


def _where(obj: Any, path: str = "") -> None:
    if isinstance(obj, dict):
        for key, value in obj.items():
            _where(value, f"{path}/{key}")
    elif isinstance(obj, list):
        for index, value in enumerate(obj):
            _where(value, f"{path}[{index}]")
    elif isinstance(obj, str) and any(bit in obj for bit in SECRET_BITS):
        print("LEAK AT", path, obj[:80])
