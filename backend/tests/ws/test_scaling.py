"""State that must not live in one process: limits shared by all instances (audit A-11).

Two apps in Redis mode = two server instances behind a load balancer.
"""

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from realtime.rate_limit import RedisSlidingWindow
from realtime.ws_auth import CloseCode
from tests.conftest import TEST_REDIS_URL
from tests.ws.helpers import setup_game, team_url

pytestmark = pytest.mark.parametrize("backend", ["redis"], indirect=True)


def login(tc: TestClient) -> int:
    body = {"email": "nobody@example.com", "password": "wrong-password"}
    return tc.post("/auth/login", json=body).status_code


def test_login_limit_counts_attempts_on_every_instance(make_ws_app) -> None:
    with (
        TestClient(make_ws_app(rest_auth_per_minute=4)) as a,
        TestClient(make_ws_app(rest_auth_per_minute=4)) as b,
    ):
        codes = [login(a), login(b), login(a), login(b), login(a), login(b)]
    # A per-instance window would allow 4 + 4; the shared one stops at 4 in total.
    assert codes == [401, 401, 401, 401, 429, 429]


def test_new_websockets_per_ip_are_counted_across_instances(make_ws_app) -> None:
    with TestClient(make_ws_app(ws_handshakes_per_minute=3)) as a:
        s = setup_game(a)
        with TestClient(make_ws_app(ws_handshakes_per_minute=3)) as b:
            for tc in (a, b, a):
                with tc.websocket_connect(team_url(s, "Котики")) as ws:
                    ws.receive_json()
            with (
                pytest.raises(WebSocketDisconnect) as error,
                b.websocket_connect(team_url(s, "Котики")) as ws,
            ):
                ws.receive_json()
    assert error.value.code == CloseCode.TOO_MANY_HANDSHAKES


def test_redis_window_reports_when_to_retry(backend) -> None:
    window = RedisSlidingWindow(TEST_REDIS_URL, backend["redis_prefix"], "unit", limit=2)
    try:
        assert window.allow("ip") and window.allow("ip")
        assert not window.allow("ip")
        assert 1 <= window.retry_after("ip") <= 60
        assert window.allow("other-ip")  # per key
    finally:
        window.close()


def test_redis_window_fails_open_when_redis_is_down(backend) -> None:
    window = RedisSlidingWindow("redis://localhost:1/0", "x", "unit", limit=1)
    assert window.allow("ip") and window.allow("ip")  # never locks people out on a blip
    window.close()
