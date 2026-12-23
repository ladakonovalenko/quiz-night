"""WebSocket scenarios from the spec plus edge cases: auth, reconnect, permissions,
deadline and timer, late teams, protocol errors, rate limits."""

import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from common.app_settings import AppSettings as Settings
from games.engine.clock import FakeClock
from realtime.ws_auth import CloseCode
from tests.ws.conftest import ManualSleeper
from tests.ws.helpers import (
    host_url,
    join,
    receive_until,
    run_sql,
    screen_url,
    send,
    setup_game,
    snapshot,
    team_url,
    ws_ticket,
)


def close_code_of(tc: TestClient, url: str) -> int:
    with pytest.raises(WebSocketDisconnect) as error, tc.websocket_connect(url) as ws:
        ws.receive_json()
    return error.value.code


# ---------- authentication ----------


def test_connection_requires_exactly_one_valid_token(tc: TestClient) -> None:
    s = setup_game(tc)
    base = f"/ws/games/{s.code}"
    ticket = ws_ticket(tc, s.host_token, s.code)

    assert close_code_of(tc, base) == CloseCode.BAD_REQUEST
    assert close_code_of(tc, f"{base}?ticket={ticket}&screen_token=x") == CloseCode.BAD_REQUEST
    assert close_code_of(tc, f"{base}?ticket=forged") == CloseCode.UNAUTHORIZED
    assert close_code_of(tc, f"{base}?team_token=forged") == CloseCode.UNAUTHORIZED
    assert close_code_of(tc, f"{base}?screen_token=forged") == CloseCode.UNAUTHORIZED
    fresh = ws_ticket(tc, s.host_token, s.code)
    assert close_code_of(tc, f"/ws/games/ZZZZZZ?ticket={fresh}") == CloseCode.NOT_FOUND


def test_the_host_jwt_in_the_url_is_not_accepted_any_more(tc: TestClient) -> None:
    """S-08: no long-lived token in a URL (proxies and browsers keep URLs)."""
    s = setup_game(tc)
    code = close_code_of(tc, f"/ws/games/{s.code}?token={s.host_token}")
    assert code == CloseCode.BAD_REQUEST


def test_a_ticket_opens_one_socket_only(tc: TestClient) -> None:
    s = setup_game(tc)
    ticket = ws_ticket(tc, s.host_token, s.code)
    with tc.websocket_connect(f"/ws/games/{s.code}?ticket={ticket}") as host:
        assert snapshot(host)["role"] == "host"
    assert close_code_of(tc, f"/ws/games/{s.code}?ticket={ticket}") == CloseCode.UNAUTHORIZED


def test_a_ticket_of_another_game_is_refused(tc: TestClient) -> None:
    s = setup_game(tc)
    other = setup_game(tc, host_email="other@example.com")
    ticket = ws_ticket(tc, other.host_token, other.code)
    assert close_code_of(tc, f"/ws/games/{s.code}?ticket={ticket}") == CloseCode.FORBIDDEN


def test_team_token_of_another_game_is_rejected(tc: TestClient) -> None:
    s = setup_game(tc)
    headers = {"Authorization": f"Bearer {s.host_token}"}
    quiz_id = tc.get("/games", headers=headers).json()[0]["quiz_id"]
    other = tc.post("/games", json={"quiz_id": quiz_id}, headers=headers).json()

    url = f"/ws/games/{other['code']}?team_token={s.team_tokens['Котики']}"

    assert close_code_of(tc, url) == CloseCode.UNAUTHORIZED


# ---------- reconnect ----------


def test_team_reconnects_and_gets_its_answer_back(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")

        with tc.websocket_connect(team_url(s, "Котики")) as team:
            snapshot(team)
            send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
            receive_until(team, "answer_accepted")
        # The phone lost connection... and comes back with the token from localStorage.
        with tc.websocket_connect(team_url(s, "Котики")) as team:
            snap = snapshot(team)

    assert snap["game"]["phase"] == "question_active"
    assert snap["me"]["answer"]["text"] == "Франко"
    assert snap["timer"]["remaining_ms"] == 30_000  # FakeClock did not move


def test_host_page_refresh_restores_everything(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")
    with tc.websocket_connect(team_url(s, "Сови")) as team:
        snapshot(team)
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Шевченко"})
        receive_until(team, "answer_accepted")

    with tc.websocket_connect(host_url(s, tc)) as host:  # the host pressed F5
        snap = snapshot(host)

    assert snap["host"]["answers"][0]["text"] == "Шевченко"
    assert snap["host"]["answers_count"] == {"submitted": 1, "total": 2}


def test_two_host_tabs_both_receive_updates(tc: TestClient) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as tab1,
        tc.websocket_connect(host_url(s, tc)) as tab2,
    ):
        snapshot(tab1)
        snapshot(tab2)
        send(tab1, "host:start_game")
        assert receive_until(tab2, "question_started")["question"]["id"] == s.question_ids[0]


# ---------- permissions ----------


def test_team_cannot_send_host_commands(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(team_url(s, "Котики")) as team:
        snapshot(team)
        for command in ["host:start_game", "host:finish", "host:next"]:
            send(team, command)
            assert receive_until(team, "error")["code"] == "forbidden"

    with tc.websocket_connect(screen_url(s)) as screen:
        assert snapshot(screen)["game"]["phase"] == "lobby"  # nothing happened


def test_screen_is_read_only(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(screen_url(s)) as screen:
        snapshot(screen)
        send(screen, "host:start_game")
        assert receive_until(screen, "error")["code"] == "forbidden"
        send(screen, "submit_answer", {"question_id": s.question_ids[0], "text": "x"})
        assert receive_until(screen, "error")["code"] == "forbidden"


# ---------- deadline and timer ----------


def test_answer_after_deadline_is_rejected(tc: TestClient, clock: FakeClock) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")

        clock.advance(seconds=30)  # deadline reached; the timer has not fired yet
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        rejected = receive_until(team, "answer_rejected")

    assert rejected["reason"] == "time_is_up"
    with tc.websocket_connect(host_url(s, tc)) as host:
        assert snapshot(host)["host"]["answers"] == []


def test_timer_closes_the_question_for_everyone(
    tc: TestClient, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(screen_url(s)) as screen,
    ):
        snapshot(host)
        snapshot(screen)
        send(host, "host:start_game")
        receive_until(screen, "question_started")

        clock.advance(seconds=30)
        sleeper.release()  # the timer task wakes up and sees the deadline has passed

        assert receive_until(screen, "question_closed") == {
            "question_id": s.question_ids[0],
            "reason": "timer",
        }
        assert receive_until(host, "question_closed")["reason"] == "timer"


def test_early_wakeup_does_not_close_the_question(
    tc: TestClient, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")

        clock.advance(seconds=10)
        sleeper.release()  # woke up 20 s too early: must go back to sleep
        send(host, "ping")
        receive_until(host, "pong")

    with tc.websocket_connect(host_url(s, tc)) as host:
        assert snapshot(host)["game"]["phase"] == "question_active"


# ---------- teams joining ----------


def test_host_and_screen_see_teams_join_live(tc: TestClient) -> None:
    s = setup_game(tc, teams=())
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(screen_url(s)) as screen,
    ):
        snapshot(host)
        snapshot(screen)
        join(tc, s, "Нічні сови")

        for ws in (host, screen):
            assert receive_until(ws, "team_joined") == {
                "team": {"id": s.team_ids["Нічні сови"], "name": "Нічні сови"},
                "team_count": 1,
            }


def test_team_joins_in_the_middle_of_a_question(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")

        join(tc, s, "Запізнілі")
        receive_until(host, "team_joined")
        assert receive_until(host, "answers_count") == {"submitted": 0, "total": 3}

        with tc.websocket_connect(team_url(s, "Запізнілі")) as late:
            snap = snapshot(late)
            assert snap["game"]["phase"] == "question_active"
            send(late, "submit_answer", {"question_id": snap["question"]["id"], "text": "Встигли"})
            assert receive_until(late, "answer_accepted")["text"] == "Встигли"


def test_resubmitted_answer_updates_the_same_row(tc: TestClient, clock: FakeClock) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Шевченко"})
        receive_until(team, "answer_accepted")
        clock.advance(seconds=5)
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        assert receive_until(team, "answer_accepted")["updated"] is True

    with tc.websocket_connect(host_url(s, tc)) as host:
        answers = snapshot(host)["host"]["answers"]
    assert [a["text"] for a in answers] == ["Франко"]


# ---------- protocol errors ----------


@pytest.mark.parametrize(
    ("raw", "code"),
    [
        ("not json", "invalid_json"),
        ('{"payload": {}}', "invalid_message"),
        ('{"type": "teleport", "payload": {}}', "unknown_type"),
        ('{"type": "host:judge", "payload": {"is_correct": true}}', "invalid_message"),
        (
            '{"type": "submit_answer", "payload": {"question_id": "abc", "text": "x"}}',
            "invalid_message",
        ),
        ('{"type": "host:start_game", "payload": {"extra": 1}}', "invalid_message"),
        ('{"type": "ping", "payload": {}, "hack": true}', "invalid_message"),
    ],
    ids=[
        "not-json",
        "no-type",
        "unknown-type",
        "judge-without-target",
        "bad-field",
        "extra-field",
        "extra-top",
    ],
)
def test_bad_messages_get_an_error_and_the_socket_stays_open(
    tc: TestClient, raw: str, code: str
) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        host.send_text(raw)
        assert receive_until(host, "error")["code"] == code

        send(host, "ping")  # still alive
        assert "server_now" in receive_until(host, "pong")


def test_oversized_message_is_refused(tc: TestClient) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(team_url(s, "Котики")) as team:
        snapshot(team)
        send(team, "submit_answer", {"question_id": 1, "text": "я" * 5000})
        assert receive_until(team, "error")["code"] == "message_too_large"


def test_long_answer_gets_a_friendly_rejection(tc: TestClient) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "я" * 201})
        assert receive_until(team, "answer_rejected")["reason"] == "too_long"


def test_pong_carries_server_time_for_clock_sync(tc: TestClient, clock: FakeClock) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(screen_url(s)) as screen:
        snapshot(screen)
        send(screen, "ping")
        assert receive_until(screen, "pong")["server_now"] == int(clock.now().timestamp() * 1000)


# ---------- rate limits ----------


def test_more_than_5_messages_per_second_are_refused(make_ws_app) -> None:
    with TestClient(make_ws_app(ws_messages_per_second=5)) as tc:
        s = setup_game(tc)
        with tc.websocket_connect(screen_url(s)) as screen:
            snapshot(screen)
            for _ in range(10):
                send(screen, "ping")
            replies = [screen.receive_json()["type"] for _ in range(10)]

    # The bucket holds 5 tokens; it may refill a fraction during the burst.
    assert 5 <= replies.count("pong") <= 6
    assert replies.count("error") == 10 - replies.count("pong")


def test_rest_login_is_limited_per_ip(make_ws_app) -> None:
    with TestClient(make_ws_app(rest_auth_per_minute=3)) as tc:
        body = {"email": "nobody@example.com", "password": "whatever-password"}
        statuses = [tc.post("/auth/login", json=body).status_code for _ in range(4)]

        last = tc.post("/auth/login", json=body)
    assert statuses == [401, 401, 401, 429]
    assert last.json()["error"]["code"] == "rate_limited"


def test_rest_join_is_limited_per_ip(make_ws_app) -> None:
    with TestClient(make_ws_app(rest_join_per_minute=2)) as tc:
        s = setup_game(tc, teams=("Перші", "Другі"))
        response = tc.post(f"/join/{s.code}", json={"name": "Треті"})
    assert response.status_code == 429


def test_forged_x_forwarded_for_does_not_reset_the_limit(make_ws_app) -> None:
    # Behind one proxy (Render): the proxy appends the real client IP on the right.
    # A client that sends its own "X-Forwarded-For: <random>" must stay in one bucket.
    with TestClient(make_ws_app(rest_auth_per_minute=3, trusted_proxy_hops=1)) as tc:
        body = {"email": "nobody@example.com", "password": "whatever-password"}
        statuses = [
            tc.post(
                "/auth/login",
                json=body,
                headers={"X-Forwarded-For": f"10.0.0.{i}, 203.0.113.7"},
            ).status_code
            for i in range(4)
        ]
    assert statuses == [401, 401, 401, 429]


def test_different_real_clients_behind_the_proxy_have_separate_limits(make_ws_app) -> None:
    with TestClient(make_ws_app(rest_auth_per_minute=1, trusted_proxy_hops=1)) as tc:
        body = {"email": "nobody@example.com", "password": "whatever-password"}
        first = tc.post("/auth/login", json=body, headers={"X-Forwarded-For": "203.0.113.7"})
        second = tc.post("/auth/login", json=body, headers={"X-Forwarded-For": "198.51.100.9"})
    assert (first.status_code, second.status_code) == (401, 401)


def test_without_a_trusted_proxy_the_header_is_ignored(make_ws_app) -> None:
    with TestClient(make_ws_app(rest_auth_per_minute=2)) as tc:
        body = {"email": "nobody@example.com", "password": "whatever-password"}
        statuses = [
            tc.post(
                "/auth/login", json=body, headers={"X-Forwarded-For": f"10.0.0.{i}"}
            ).status_code
            for i in range(3)
        ]
    assert statuses == [401, 401, 429]


# ---------- game lifecycle edge cases ----------


def test_finished_game_can_still_show_the_podium(tc: TestClient, make_ws_app) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:finish")
        receive_until(host, "game_finished")

    # A brand-new server process (empty memory) still shows the final leaderboard.
    with TestClient(make_ws_app()) as fresh, fresh.websocket_connect(screen_url(s)) as screen:
        snap = snapshot(screen)
    assert snap["game"]["phase"] == "finished"
    assert [t["name"] for t in snap["leaderboard"]] == ["Котики", "Сови"]


def test_game_started_before_the_cursor_existed_closes_with_a_clear_code(
    tc: TestClient, make_ws_app, backend, settings: Settings
) -> None:
    """Games started before the cursor migration have no quiz_snapshot: if their live
    state is gone, they cannot be rebuilt and the client gets 4410 (not a crash)."""
    if backend["state_store"] != "memory":
        pytest.skip("A restart empties only the memory store")
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")
    run_sql(settings, f"UPDATE games SET quiz_snapshot = NULL WHERE id = {s.game_id}")

    with TestClient(make_ws_app()) as fresh:
        assert close_code_of(fresh, host_url(s, fresh)) == CloseCode.GAME_STATE_LOST


# ---------- audiences: private messages stay private ----------


def drain(ws) -> list[dict]:
    """All messages received so far: send a ping and read until its pong."""
    send(ws, "ping")
    messages = []
    while True:
        msg = ws.receive_json()
        if msg["type"] == "pong":
            return messages
        messages.append(msg)


def test_private_messages_reach_only_their_audience(tc: TestClient) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(screen_url(s)) as screen,
        tc.websocket_connect(team_url(s, "Котики")) as team_a,
        tc.websocket_connect(team_url(s, "Сови")) as team_b,
    ):
        for ws in (host, screen, team_a, team_b):
            snapshot(ws)
        send(host, "host:start_game")
        receive_until(team_a, "question_started")
        send(team_a, "submit_answer", {"question_id": s.question_ids[0], "text": "Секрет Котиків"})
        receive_until(team_a, "answer_accepted")
        send(host, "host:close_question")
        send(host, "host:open_review")
        group_id = receive_until(host, "review_ready")["groups"][0]["id"]
        send(host, "host:judge", {"group_id": group_id, "is_correct": True})
        send(host, "host:reveal_answer")
        receive_until(team_a, "answer_revealed")

        sockets = {"host": host, "screen": screen, "team_a": team_a, "team_b": team_b}
        seen = {name: drain(ws) for name, ws in sockets.items()}

    def types(name: str) -> set[str]:
        return {m["type"] for m in seen[name]}

    # Only the host gets review groups; nobody else gets answers_count except host and screen.
    assert "review_groups_updated" in types("host")
    for name in ("screen", "team_a", "team_b"):
        assert "review_ready" not in types(name)
        assert "review_groups_updated" not in types(name)
    assert "answers_count" not in types("team_b")
    # Team A's private confirmation never reaches team B or the screen.
    for name in ("screen", "team_b"):
        assert "Секрет Котиків" not in str(seen[name])
    # Team B gets exactly one answer_revealed: its own (no answer), not team A's.
    revealed_b = [m["payload"] for m in seen["team_b"] if m["type"] == "answer_revealed"]
    assert len(revealed_b) == 1
    assert revealed_b[0]["your_answer"] is None
