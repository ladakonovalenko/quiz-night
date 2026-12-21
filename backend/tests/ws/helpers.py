"""Setting up a game through REST and talking to it over WebSocket."""

import asyncio
from dataclasses import dataclass, field
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text as sql_text
from starlette.testclient import WebSocketTestSession

from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.engine.errors import require
from app.engine.state import GameState
from app.models import Game
from app.realtime.state_loader import build_state

PASSWORD = "correct-horse-battery"


@dataclass
class Setup:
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
    body = {"email": email, "password": PASSWORD, "display_name": "Ведучий"}
    return ok(tc.post("/auth/register", json=body), 201)["access_token"]


def setup_game(tc: TestClient, teams: tuple[str, ...] = ("Котики", "Сови")) -> Setup:
    """A quiz with two 30-second questions, a game, and the given teams joined."""
    token = register(tc, "host@example.com")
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


def host_url(setup: Setup) -> str:
    return f"/ws/games/{setup.code}?token={setup.host_token}"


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


# ---------- direct database access (the app runs in TestClient's own event loop) ----------


def run_sql(settings: Settings, sql: str) -> None:
    async def run() -> None:
        engine = create_engine(settings.database_url, null_pool=True)
        async with engine.begin() as conn:
            await conn.execute(sql_text(sql))
        await engine.dispose()

    asyncio.run(run())


def load_state_from_db(settings: Settings, game_id: int) -> GameState:
    """The game exactly as the loader would rebuild it if the state store were empty."""

    async def run() -> GameState:
        engine = create_engine(settings.database_url, null_pool=True)
        async with create_sessionmaker(engine)() as session:
            game = await session.get(Game, game_id)
            state = await build_state(session, require(game, "game"))
        await engine.dispose()
        return state

    return asyncio.run(run())
