"""Stage 6: Redis makes games survive restarts and work across several server instances.

"Two instances" = two apps built by the same test: same database, same Redis prefix,
each with its own sockets, timers and Redis subscription - like two containers on Render.
"""

import pytest
from redis import Redis as SyncRedis
from starlette.testclient import TestClient

from games.engine.clock import FakeClock
from tests.conftest import TEST_REDIS_URL
from tests.ws.conftest import ManualSleeper
from tests.ws.helpers import (
    host_url,
    receive_until,
    screen_url,
    send,
    setup_game,
    snapshot,
    team_url,
)


@pytest.fixture
def redis_only(backend) -> None:
    if backend["state_store"] != "redis":
        pytest.skip("Redis-only scenario")


def drain(ws) -> list[dict]:
    """Everything received so far (sends a ping and reads until its pong)."""
    send(ws, "ping")
    messages = []
    while (msg := ws.receive_json())["type"] != "pong":
        messages.append(msg)
    return messages


def test_game_survives_a_server_restart(
    make_ws_app, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    # --- before the restart: a question is running, one team answered ---
    with TestClient(make_ws_app()) as old_server:
        s = setup_game(old_server)
        with (
            old_server.websocket_connect(host_url(s, old_server)) as host,
            old_server.websocket_connect(team_url(s, "Котики")) as team,
        ):
            snapshot(host)
            snapshot(team)
            send(host, "host:start_game")
            receive_until(team, "question_started")
            send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
            receive_until(team, "answer_accepted")
    # The old process is gone (timers cancelled, memory freed). Postgres remains (and Redis,
    # for that backend); with the memory store the game is rebuilt from the Postgres cursor.

    clock.advance(seconds=10)
    with (
        TestClient(make_ws_app()) as new_server,
        new_server.websocket_connect(host_url(s, new_server)) as host,
        new_server.websocket_connect(team_url(s, "Сови")) as owls,
    ):
        snap = snapshot(host)
        assert snap["game"]["phase"] == "question_active"  # no 4410, on either backend
        assert [a["text"] for a in snap["host"]["answers"]] == ["Франко"]
        assert snap["timer"]["remaining_ms"] == 20_000

        snapshot(owls)  # the second team answers on the new server
        send(owls, "submit_answer", {"question_id": s.question_ids[0], "text": "Шевченко"})
        receive_until(owls, "answer_accepted")
        assert receive_until(host, "answers_count") == {"submitted": 2, "total": 2}

        # The timer was resumed by the new server when the game was loaded.
        clock.advance(seconds=20)
        sleeper.release()
        assert receive_until(host, "question_closed")["reason"] == "timer"


@pytest.mark.usefixtures("redis_only")
def test_two_instances_share_one_game(make_ws_app) -> None:
    with TestClient(make_ws_app()) as server_a, TestClient(make_ws_app()) as server_b:
        s = setup_game(server_a)
        with (
            server_a.websocket_connect(
                host_url(s, server_a)
            ) as host,  # host's laptop -> instance A
            server_b.websocket_connect(screen_url(s)) as screen,  # projector -> instance B
            server_b.websocket_connect(team_url(s, "Котики")) as team,  # phone -> instance B
        ):
            snapshot(host)
            snapshot(screen)
            snapshot(team)

            send(host, "host:start_game")  # handled by A ...
            assert receive_until(team, "question_started")  # ... delivered by B (via Redis)

            send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
            receive_until(team, "answer_accepted")  # handled by B
            assert receive_until(host, "answers_count")["submitted"] == 0  # initial counter
            assert receive_until(host, "answers_count") == {"submitted": 1, "total": 2}  # on A

            send(host, "host:close_question")
            assert receive_until(screen, "question_closed")["reason"] == "host"


@pytest.mark.usefixtures("redis_only")
def test_question_closes_exactly_once_with_timers_on_two_instances(
    make_ws_app, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    with TestClient(make_ws_app()) as server_a, TestClient(make_ws_app()) as server_b:
        s = setup_game(server_a)
        with (
            server_a.websocket_connect(host_url(s, server_a)) as host,
            server_b.websocket_connect(team_url(s, "Котики")) as team,
        ):
            snapshot(host)
            snapshot(team)
            send(host, "host:start_game")  # A starts a timer
            receive_until(team, "question_started")
            send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
            receive_until(team, "answer_accepted")  # B loaded the game and started its own timer

            clock.advance(seconds=30)
            sleeper.release()  # both timers wake up at the same moment
            assert receive_until(team, "question_closed")["reason"] == "timer"

            # Exactly one question_closed. The engine guarantees it (a second Timeout is a
            # no-op); the Redis claim only saves the second instance a useless round trip.
            later = drain(team)
            assert [m for m in later if m["type"] == "question_closed"] == []


@pytest.mark.usefixtures("redis_only")
def test_snapshot_and_broadcast_do_not_duplicate_events(make_ws_app) -> None:
    """End-to-end check that a late joiner sees each team exactly once.

    The race itself (pub/sub delivering an event after the snapshot that already
    contains it) is too narrow to reproduce reliably here; the version filter that
    prevents it is tested deterministically in test_realtime_units.py."""
    with TestClient(make_ws_app()) as server:
        s = setup_game(server, teams=())
        with server.websocket_connect(host_url(s, server)) as host:
            snapshot(host)
            from tests.ws.helpers import join

            join(server, s, "Перші")
            with server.websocket_connect(screen_url(s)) as screen:
                snap = snapshot(screen)
                assert [t["name"] for t in snap["teams"]] == ["Перші"]
                assert [m for m in drain(screen) if m["type"] == "team_joined"] == []
            assert receive_until(host, "team_joined")["team"]["name"] == "Перші"


@pytest.mark.usefixtures("redis_only")
def test_game_survives_redis_losing_its_data_mid_question(
    tc: TestClient, backend, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    """Redis restarts without persistence (e.g. Render's free Key Value) while everyone
    stays connected. The game is rebuilt from Postgres on the next command."""
    s = setup_game(tc)
    q1 = s.question_ids[0]
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as cats,
        tc.websocket_connect(team_url(s, "Сови")) as owls,
    ):
        for ws in (host, cats, owls):
            snapshot(ws)
        send(host, "host:start_game")
        receive_until(host, "question_started")
        send(cats, "submit_answer", {"question_id": q1, "text": "Франко"})
        receive_until(cats, "answer_accepted")

        # The projector (re)connects in the middle of the game: its snapshot has a high
        # version. If the rebuilt game started counting versions from 0 again, every new
        # event would look older than its snapshot and the screen would freeze.
        with tc.websocket_connect(screen_url(s)) as screen:
            assert snapshot(screen)["screen"]["answers_count"] == {"submitted": 1, "total": 2}

            # ---- Redis loses everything ----
            redis = SyncRedis.from_url(TEST_REDIS_URL)
            lost = list(redis.scan_iter(f"{backend['redis_prefix']}:*"))
            assert lost  # the game really was in Redis
            redis.delete(*lost)
            redis.close()

            # The next command rebuilds the game from Postgres, with the same version, so the
            # screen (whose snapshot is older) still accepts the new events.
            send(owls, "submit_answer", {"question_id": q1, "text": "І. Франко"})
            receive_until(owls, "answer_accepted")
            assert receive_until(screen, "answers_count") == {"submitted": 2, "total": 2}

            # The timer of this process is still running and closes the question.
            clock.advance(seconds=30)
            sleeper.release()
            assert receive_until(screen, "question_closed")["reason"] == "timer"

            send(host, "host:open_review")
            review = receive_until(host, "review_ready")
            assert [len(g["team_ids"]) for g in review["groups"]] == [2]  # both answers survived
            send(host, "host:judge", {"group_id": review["groups"][0]["id"], "is_correct": True})
            receive_until(host, "review_groups_updated")
            send(host, "host:reveal_answer")
            assert receive_until(cats, "answer_revealed")["your_score"] == 1
            assert receive_until(screen, "answer_revealed")["correct_count"] == 2
