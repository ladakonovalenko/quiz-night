"""A complete game over WebSocket: host, screen and two teams, from lobby to podium."""

import asyncio

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.db import create_engine, create_sessionmaker
from app.engine.clock import FakeClock
from app.models import Answer, Game
from tests.ws.helpers import (
    host_url,
    receive_until,
    screen_url,
    send,
    setup_game,
    snapshot,
    team_url,
)


def fetch_db(settings: Settings, game_id: int) -> tuple[Game, list[Answer]]:
    async def run():
        engine = create_engine(settings.database_url, null_pool=True)
        async with create_sessionmaker(engine)() as session:
            game = await session.get(Game, game_id)
            answers = list(
                await session.scalars(
                    select(Answer).where(Answer.game_id == game_id).order_by(Answer.id)
                )
            )
        await engine.dispose()
        return game, answers

    return asyncio.run(run())


def test_full_game_with_two_teams(tc: TestClient, settings: Settings, clock: FakeClock) -> None:
    s = setup_game(tc)
    q1, q2 = s.question_ids
    cats, owls = s.team_ids["Котики"], s.team_ids["Сови"]

    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(screen_url(s)) as screen,
        tc.websocket_connect(team_url(s, "Котики")) as team_a,
        tc.websocket_connect(team_url(s, "Сови")) as team_b,
    ):
        # Everyone starts with a snapshot of the lobby.
        for ws, role in [(host, "host"), (screen, "screen"), (team_a, "team"), (team_b, "team")]:
            snap = snapshot(ws)
            assert snap["role"] == role
            assert snap["game"]["phase"] == "lobby"
            assert [t["name"] for t in snap["teams"]] == ["Котики", "Сови"]

        # ---- question 1 ----
        send(host, "host:start_game")
        for ws in (host, screen, team_a, team_b):
            started = receive_until(ws, "question_started")
            assert started["question"]["id"] == q1
            assert started["remaining_ms"] == 30_000
            assert "correct_answer" not in started["question"]
        for ws in (host, screen):  # the counter starts at zero
            assert receive_until(ws, "answers_count") == {"submitted": 0, "total": 2}

        clock.advance(seconds=10)
        send(team_a, "submit_answer", {"question_id": q1, "text": "Франко"})
        accepted = receive_until(team_a, "answer_accepted")
        assert accepted == {"question_id": q1, "text": "Франко", "updated": False}
        assert receive_until(screen, "answers_count") == {"submitted": 1, "total": 2}

        send(team_b, "submit_answer", {"question_id": q1, "text": "І. Франко"})
        receive_until(team_b, "answer_accepted")
        assert receive_until(screen, "answers_count") == {"submitted": 2, "total": 2}
        assert receive_until(host, "answers_count") == {"submitted": 1, "total": 2}
        assert receive_until(host, "answers_count") == {"submitted": 2, "total": 2}

        send(host, "host:close_question")
        for ws in (host, screen, team_a, team_b):
            assert receive_until(ws, "question_closed")["reason"] == "host"

        send(host, "host:open_review")
        review = receive_until(host, "review_ready")
        assert len(review["groups"]) == 1  # "Франко" and "І. Франко" grouped
        group = review["groups"][0]
        assert sorted(group["team_ids"]) == sorted([cats, owls])
        assert group["likely_correct"] is True

        send(host, "host:judge", {"group_id": group["id"], "is_correct": True})
        assert receive_until(host, "review_ready")["groups"][0]["verdict"] == "correct"

        send(host, "host:reveal_answer")
        public = receive_until(screen, "answer_revealed")
        assert public["correct_answer"] == "Іван Франко"
        assert public["correct_count"] == 2
        mine = receive_until(team_a, "answer_revealed")
        assert mine["your_answer"]["points_awarded"] == 1
        assert mine["your_score"] == 1

        send(host, "host:show_leaderboard")
        board = receive_until(screen, "leaderboard")["teams"]
        assert [(t["score"], t["place"]) for t in board] == [(1, 1), (1, 1)]

        # ---- question 2 (worth 2 points), only team A answers correctly ----
        send(host, "host:next")
        assert receive_until(team_b, "question_started")["question"]["id"] == q2
        send(team_a, "submit_answer", {"question_id": q2, "text": "Київ"})
        receive_until(team_a, "answer_accepted")
        send(team_b, "submit_answer", {"question_id": q2, "text": "Львів"})
        receive_until(team_b, "answer_accepted")
        send(host, "host:close_question")
        send(host, "host:open_review")
        groups = receive_until(host, "review_ready")["groups"]
        by_text = {g["representative"]: g["id"] for g in groups}
        send(host, "host:judge", {"group_id": by_text["Київ"], "is_correct": True})
        send(host, "host:judge", {"team_ids": [owls], "is_correct": False})
        send(host, "host:reveal_answer")
        assert receive_until(team_b, "answer_revealed")["your_answer"]["is_correct"] is False

        send(host, "host:next")  # last question -> game over
        for ws in (host, screen, team_a, team_b):
            final = receive_until(ws, "game_finished")["leaderboard"]
            assert [(t["name"], t["score"], t["place"]) for t in final] == [
                ("Котики", 3, 1),
                ("Сови", 1, 2),
            ]

    # Everything that matters is in Postgres.
    game, answers = fetch_db(settings, s.game_id)
    assert game.status == "finished"
    assert game.started_at is not None and game.finished_at is not None
    assert [(a.team_id, a.raw_text, a.is_correct, a.points_awarded) for a in answers] == [
        (cats, "Франко", True, 1),
        (owls, "І. Франко", True, 1),
        (cats, "Київ", True, 2),
        (owls, "Львів", False, 0),
    ]
    assert answers[0].normalized_text == "франко"

    # And the REST API sees the finished game too.
    headers = {"Authorization": f"Bearer {s.host_token}"}
    assert tc.get(f"/games/{s.game_id}", headers=headers).json()["status"] == "finished"
