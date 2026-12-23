"""Setting up a game through REST and talking to it over WebSocket."""

from dataclasses import dataclass, field
from typing import Any

from django.db import connection
from starlette.testclient import TestClient, WebSocketTestSession

from common.app_settings import AppSettings
from games.engine.state import GameState
from games.models import Game
from realtime.state_loader import build_state

PASSWORD = "correct-horse-battery"


@dataclass
class Setup:
    tc: TestClient  # the app that mints host tickets (any instance: Redis shares them)
    host_token: str
    game_id: int
    code: str
    screen_token: str
    question_ids: list[int]
    team_tokens: dict[str, str] = field(default_factory=dict)
    team_ids: dict[str, int] = field(default_factory=dict)


def ok(response, status: int = 200) -> Any:
    assert response.status_code == status, response.text
    return response.json()


def register(tc: TestClient, email: str) -> str:
    """A host's access token. The browser gets it as a cookie (S-08); tests act like a
    program: they take it and send it as a Bearer header, and drop the cookies."""
    body = {"email": email, "password": PASSWORD, "display_name": "Ведучий"}
    ok(tc.post("/auth/register", json=body), 201)
    token = tc.cookies["qn_access"]
    tc.cookies.clear()
    return token


def ws_ticket(tc: TestClient, host_token: str, code: str) -> str:
    """A one-time ticket for the host's socket of this game."""
    response = tc.post(
        "/auth/ws-ticket",
        json={"game_code": code},
        headers={"Authorization": f"Bearer {host_token}"},
    )
    return ok(response, 201)["ticket"]


def setup_game(
    tc: TestClient,
    teams: tuple[str, ...] = ("Котики", "Сови"),
    host_email: str = "host@example.com",
) -> Setup:
    """A quiz with two 30-second questions, a game, and the given teams joined."""
    token = register(tc, host_email)
    headers = {"Authorization": f"Bearer {token}"}
    quiz = ok(
        tc.post(
            "/quizzes",
            json={"title": "Вечір", "default_answer_time_sec": 30},
            headers=headers,
        ),
        201,
    )
    round_ = ok(
        tc.post(f"/quizzes/{quiz['id']}/rounds", json={"title": "Р1"}, headers=headers), 201
    )
    question_ids = []
    for text, answer, points in [
        ("Хто автор «Каменярів»?", "Іван Франко", 1),
        ("Столиця?", "Київ", 2),
    ]:
        q = ok(
            tc.post(
                f"/rounds/{round_['id']}/questions",
                json={"text": text, "correct_answer": answer, "points": points},
                headers=headers,
            ),
            201,
        )
        question_ids.append(q["id"])
    game = ok(tc.post("/games", json={"quiz_id": quiz["id"]}, headers=headers), 201)

    setup = Setup(
        tc=tc,
        host_token=token,
        game_id=game["id"],
        code=game["code"],
        screen_token=game["screen_token"],
        question_ids=question_ids,
    )
    for name in teams:
        join(tc, setup, name)
    return setup


def join(tc: TestClient, setup: Setup, name: str) -> None:
    team = ok(tc.post(f"/join/{setup.code}", json={"name": name}), 201)
    setup.team_tokens[name] = team["team_token"]
    setup.team_ids[name] = team["team_id"]


def host_url(setup: Setup, tc: TestClient | None = None) -> str:
    """A fresh one-time ticket per call (a ticket opens one socket only)."""
    ticket = ws_ticket(tc or setup.tc, setup.host_token, setup.code)
    return f"/ws/games/{setup.code}?ticket={ticket}"


def team_url(setup: Setup, name: str) -> str:
    return f"/ws/games/{setup.code}?team_token={setup.team_tokens[name]}"


def screen_url(setup: Setup) -> str:
    return f"/ws/games/{setup.code}?screen_token={setup.screen_token}"


def send(ws: WebSocketTestSession, type_: str, payload: dict | None = None) -> None:
    ws.send_json({"type": type_, "payload": payload or {}})


def receive_until(ws: WebSocketTestSession, type_: str, limit: int = 20) -> dict:
    """Reads messages until one of the given type arrives; returns its payload."""
    seen = []
    for _ in range(limit):
        msg = ws.receive_json()
        if msg["type"] == type_:
            return msg["payload"]
        seen.append(msg["type"])
    raise AssertionError(f"No '{type_}' message; got {seen}")


def snapshot(ws: WebSocketTestSession) -> dict:
    msg = ws.receive_json()
    assert msg["type"] == "snapshot", msg
    return msg["payload"]


# ---------- direct database access (the test thread has its own Django connection) ----------


def run_sql(settings: AppSettings, sql: str) -> None:
    with connection.cursor() as cursor:
        cursor.execute(sql)


def load_state_from_db(settings: AppSettings, game_id: int) -> GameState:
    """The game exactly as the loader would rebuild it if the state store were empty."""
    return build_state(Game.objects.get(id=game_id))
