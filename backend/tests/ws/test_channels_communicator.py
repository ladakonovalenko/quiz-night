"""The game consumer driven by Channels' own test client (WebsocketCommunicator).

The other WebSocket tests use Starlette's TestClient (the same tests as the FastAPI
version, for parity). These show the Channels way: async, several clients at once.
"""

from typing import Any

import pytest
from channels.testing import WebsocketCommunicator
from httpx import ASGITransport, AsyncClient

from common.app_settings import AppSettings
from realtime.app import QuizApp, create_app
from tests.factories import create_game, join, register_host

pytestmark = pytest.mark.django_db(transaction=True)


@pytest.fixture
def app(settings_obj: AppSettings) -> QuizApp:
    return create_app(settings_obj)


async def make_game(app: QuizApp) -> tuple[dict[str, Any], str, dict[str, str]]:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://t") as client:
        headers = await register_host(client, "channels@example.com")
        game = await create_game(client, headers)
        teams = {name: (await join(client, game["code"], name)).json() for name in ("A", "B")}
        # A one-time ticket for the host's socket (S-08).
        ticket = await client.post(
            "/auth/ws-ticket", json={"game_code": game["code"]}, headers=headers
        )
    return game, ticket.json()["ticket"], {name: team["team_token"] for name, team in teams.items()}


async def open_socket(app: QuizApp, code: str, query: str) -> WebsocketCommunicator:
    communicator = WebsocketCommunicator(app, f"/ws/games/{code}?{query}")
    connected, _ = await communicator.connect()
    assert connected
    return communicator


async def next_of(ws: WebsocketCommunicator, type_: str, limit: int = 10) -> dict[str, Any]:
    for _ in range(limit):
        msg = await ws.receive_json_from(timeout=3)
        if msg["type"] == type_:
            return msg["payload"]  # type: ignore[no-any-return]
    raise AssertionError(f"no {type_}")


async def test_roles_get_their_own_snapshot_and_events(app: QuizApp) -> None:
    game, host_token, teams = await make_game(app)
    host = await open_socket(app, game["code"], f"ticket={host_token}")
    team_a = await open_socket(app, game["code"], f"team_token={teams['A']}")
    team_b = await open_socket(app, game["code"], f"team_token={teams['B']}")

    host_snap = await next_of(host, "snapshot")
    a_snap = await next_of(team_a, "snapshot")
    assert host_snap["role"] == "host" and "host" in host_snap
    assert a_snap["role"] == "team" and a_snap["me"]["name"] == "A" and "host" not in a_snap
    await next_of(team_b, "snapshot")

    await host.send_json_to({"type": "host:start_game", "payload": {}})
    question = (await next_of(team_a, "question_started"))["question"]
    assert "correct_answer" not in question
    await next_of(team_b, "question_started")

    await team_a.send_json_to(
        {"type": "submit_answer", "payload": {"question_id": question["id"], "text": "Франко"}}
    )
    assert (await next_of(team_a, "answer_accepted"))["text"] == "Франко"
    assert await next_of(host, "answers_count") == {"submitted": 0, "total": 2}  # at start
    assert await next_of(host, "answers_count") == {"submitted": 1, "total": 2}
    # Team B is told nothing about team A's answer.
    assert await team_b.receive_nothing(timeout=0.3)

    for ws in (host, team_a, team_b):
        await ws.disconnect()


async def test_reconnect_with_the_same_token_restores_the_answer(app: QuizApp) -> None:
    game, host_token, teams = await make_game(app)
    host = await open_socket(app, game["code"], f"ticket={host_token}")
    await next_of(host, "snapshot")
    await host.send_json_to({"type": "host:start_game", "payload": {}})
    question_id = (await next_of(host, "question_started"))["question"]["id"]

    phone = await open_socket(app, game["code"], f"team_token={teams['A']}")
    await next_of(phone, "snapshot")
    await phone.send_json_to(
        {"type": "submit_answer", "payload": {"question_id": question_id, "text": "Київ"}}
    )
    await next_of(phone, "answer_accepted")
    await phone.disconnect()  # lost Wi-Fi

    again = await open_socket(app, game["code"], f"team_token={teams['A']}")
    snap = await next_of(again, "snapshot")
    assert snap["me"]["answer"]["text"] == "Київ"
    assert snap["timer"]["ends_at"] > snap["server_now"]
    await again.disconnect()
    await host.disconnect()


async def test_bad_token_is_closed_with_4401(app: QuizApp) -> None:
    game, _, _ = await make_game(app)
    communicator = WebsocketCommunicator(app, f"/ws/games/{game['code']}?team_token=nope")
    connected, _ = await communicator.connect()
    assert connected  # accepted first, then closed with our own code
    assert await communicator.receive_output(timeout=3) == {
        "type": "websocket.close",
        "code": 4401,
        "reason": "Invalid team token for this game",
    }
