"""Joining while the live store is unreachable, and healing afterwards (audit R-01).

In the audit, `redis-cli shutdown` during a lobby made POST /join answer 500 although
the team row was already committed: the phone got no token, and joining again with the
same name said "taken". After Redis came back the team was missing from the live game,
so its answers were refused with `unknown_team`.
"""

from starlette.testclient import TestClient

from games.models import Team
from tests.ws.helpers import (
    host_url,
    ok,
    receive_until,
    send,
    setup_game,
    snapshot,
    team_url,
)


def test_join_succeeds_when_the_live_game_cannot_be_told(tc: TestClient, monkeypatch) -> None:
    s = setup_game(tc, teams=("Котики",))
    hub = tc.app.state.hub  # type: ignore[attr-defined]

    async def store_down(*_args: object) -> None:
        raise ConnectionError("Redis is unreachable")

    monkeypatch.setattr(hub, "notify_team_joined", store_down)
    body = ok(tc.post(f"/join/{s.code}", json={"name": "Сови"}), 201)

    assert body["team_token"]  # the phone can connect once the store is back
    assert Team.objects.filter(game_id=s.game_id, name="Сови").exists()


def test_a_team_missing_from_the_live_state_is_picked_up_on_connect(
    tc: TestClient, monkeypatch
) -> None:
    s = setup_game(tc, teams=("Котики",))
    hub = tc.app.state.hub  # type: ignore[attr-defined]
    with tc.websocket_connect(f"/ws/games/{s.code}?token={s.host_token}") as host:
        snapshot(host)  # the live state now exists (memory or Redis)

        async def lost(*_args: object) -> None:
            raise ConnectionError("Redis is unreachable")

        monkeypatch.setattr(hub, "notify_team_joined", lost)
        late = ok(tc.post(f"/join/{s.code}", json={"name": "Сови"}), 201)
        monkeypatch.undo()
        s.team_tokens["Сови"] = late["team_token"]

        send(host, "host:start_game")
        question = receive_until(host, "question_started")["question"]
        with tc.websocket_connect(team_url(s, "Сови")) as owls:
            snap = snapshot(owls)
            assert snap["me"]["name"] == "Сови"
            assert "Сови" in [team["name"] for team in snap["teams"]]
            send(owls, "submit_answer", {"question_id": question["id"], "text": "Франко"})
            assert receive_until(owls, "answer_accepted")["text"] == "Франко"


# ---------- R-02: a clear error, fast, when storage does not answer ----------


def _store_fails(tc: TestClient, monkeypatch, error: Exception) -> None:
    hub = tc.app.state.hub  # type: ignore[attr-defined]

    async def fail(*_args: object, **_kwargs: object) -> None:
        raise error

    monkeypatch.setattr(hub, "_apply_and_save", fail)


def _command_reply(tc: TestClient, monkeypatch, error: Exception) -> dict:
    s = setup_game(tc, teams=("Котики",))
    with tc.websocket_connect(host_url(s)) as host:
        snapshot(host)
        _store_fails(tc, monkeypatch, error)
        send(host, "host:start_game")
        return receive_until(host, "error")


def test_redis_timeout_gives_service_unavailable(tc: TestClient, monkeypatch) -> None:
    import redis.exceptions

    reply = _command_reply(tc, monkeypatch, redis.exceptions.TimeoutError("Timeout reading"))
    assert reply["code"] == "service_unavailable"


def test_postgres_pool_timeout_gives_service_unavailable(tc: TestClient, monkeypatch) -> None:
    from psycopg_pool import PoolTimeout

    reply = _command_reply(tc, monkeypatch, PoolTimeout("couldn't get a connection after 3 s"))
    assert reply["code"] == "service_unavailable"


def test_lock_timeout_gives_service_unavailable(tc: TestClient, monkeypatch) -> None:
    from realtime.redis_store import LockTimeout

    reply = _command_reply(tc, monkeypatch, LockTimeout("Could not lock"))
    assert reply["code"] == "service_unavailable"


def test_a_real_bug_is_still_an_internal_error(tc: TestClient, monkeypatch) -> None:
    reply = _command_reply(tc, monkeypatch, KeyError("bug"))
    assert reply["code"] == "internal_error"
