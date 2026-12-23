"""Connection limits over a real WebSocket: per actor (C1) and per IP (C2).

Both close codes are temporary: the client retries with backoff (see frontend reconnect.ts).
"""

import logging
from collections.abc import Callable

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from realtime.app import QuizApp as FastAPI
from realtime.ws_auth import CloseCode
from tests.ws.helpers import host_url, screen_url, setup_game, snapshot, team_url


def close_code_of(tc: TestClient, url: str) -> int:
    """Connects and returns the close code the server sent before any message."""
    with pytest.raises(WebSocketDisconnect) as error, tc.websocket_connect(url) as ws:
        ws.receive_json()
    return error.value.code


def test_third_phone_of_a_team_is_turned_away(
    tc: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(team_url(s, "Котики")) as first,
        tc.websocket_connect(team_url(s, "Котики")) as second,
    ):
        snapshot(first)
        snapshot(second)
        with caplog.at_level(logging.INFO, logger="realtime.consumers"):
            assert close_code_of(tc, team_url(s, "Котики")) == CloseCode.TOO_MANY_CONNECTIONS
        # The host can see why a phone keeps reconnecting (docs/deploy.md); no token in it.
        refused = [r.getMessage() for r in caplog.records if "refused with 4409" in r.getMessage()]
        assert len(refused) == 1 and "token" not in refused[0]

        # Other teams are not affected by Котики's limit.
        with tc.websocket_connect(team_url(s, "Сови")) as owls:
            assert snapshot(owls)["role"] == "team"


def test_a_reconnecting_phone_gets_in_once_a_slot_is_free(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(team_url(s, "Котики")) as stays:
        snapshot(stays)
        with tc.websocket_connect(team_url(s, "Котики")) as leaves:
            snapshot(leaves)
            assert close_code_of(tc, team_url(s, "Котики")) == CloseCode.TOO_MANY_CONNECTIONS
        # `leaves` is closed now: the next attempt succeeds.
        with tc.websocket_connect(team_url(s, "Котики")) as again:
            assert snapshot(again)["me"]["name"] == "Котики"


def test_screen_and_host_limits(tc: TestClient) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(screen_url(s)) as s1,
        tc.websocket_connect(screen_url(s)) as s2,
        tc.websocket_connect(screen_url(s)) as s3,
        tc.websocket_connect(host_url(s, tc)) as h1,
        tc.websocket_connect(host_url(s, tc)) as h2,
    ):
        for ws in (s1, s2, s3, h1, h2):
            snapshot(ws)
        assert close_code_of(tc, screen_url(s)) == CloseCode.TOO_MANY_CONNECTIONS
        assert close_code_of(tc, host_url(s)) == CloseCode.TOO_MANY_CONNECTIONS


def test_handshakes_per_ip_are_limited_before_the_token_is_checked(
    make_ws_app: Callable[..., FastAPI],
) -> None:
    with TestClient(make_ws_app(ws_handshakes_per_minute=3)) as tc:
        s = setup_game(tc)
        for _ in range(3):
            with tc.websocket_connect(screen_url(s)) as ws:
                snapshot(ws)

        # The 4th attempt in the same minute is refused, valid token or not:
        # a forged token gets 4429, not 4401, so guessing tokens costs no DB query.
        assert close_code_of(tc, screen_url(s)) == CloseCode.TOO_MANY_HANDSHAKES
        forged = f"/ws/games/{s.code}?team_token=forged"
        assert close_code_of(tc, forged) == CloseCode.TOO_MANY_HANDSHAKES

        # REST is not affected: the limit is for WebSocket handshakes only.
        assert tc.get(f"/join/{s.code}").status_code == 200


# ---------- Origin (audit A-08) and game lookups (audit A-09) ----------


def test_websocket_from_a_foreign_origin_is_refused(tc: TestClient) -> None:
    s = setup_game(tc)
    url = screen_url(s)
    with (
        pytest.raises(WebSocketDisconnect) as error,
        tc.websocket_connect(url, headers={"Origin": "https://evil.example"}) as ws,
    ):
        ws.receive_json()
    assert error.value.code == CloseCode.FORBIDDEN


def test_websocket_from_the_frontend_origin_works(tc: TestClient) -> None:
    s = setup_game(tc)
    # A trailing slash is the same origin.
    for origin in ("http://localhost:5173", "http://localhost:5173/"):
        with tc.websocket_connect(screen_url(s), headers={"Origin": origin}) as ws:
            assert snapshot(ws)["role"] == "screen"


def test_websocket_without_origin_is_allowed_for_scripts(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(screen_url(s)) as ws:  # no Origin header, like seed.py
        assert snapshot(ws)["role"] == "screen"


def test_game_lookup_is_limited_per_ip(make_ws_app: Callable[..., FastAPI]) -> None:
    with TestClient(make_ws_app(rest_lookup_per_minute=2)) as tc:
        statuses = [tc.get("/join/ZZZZZZ").status_code for _ in range(3)]
    assert statuses == [404, 404, 429]
