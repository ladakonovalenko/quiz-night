"""The game cursor in Postgres (stage D).

Main property: after EVERY command, the state rebuilt from Postgres alone equals the
live state in the store. So if the store (Redis) loses a game at any moment, nothing
is lost: not the phase, not the deadline, not the groups or the leaderboard deltas,
and not the version (connected clients filter messages by version).
"""

import dataclasses

import pytest
from fastapi.testclient import TestClient

from app.config import Settings
from app.engine.clock import FakeClock
from app.engine.state import GameState
from tests.ws.conftest import ManualSleeper
from tests.ws.helpers import (
    Setup,
    host_url,
    join,
    load_state_from_db,
    ok,
    receive_until,
    screen_url,
    send,
    setup_game,
    snapshot,
    team_url,
)


def normalized(state: GameState) -> GameState:
    # The engine may create an empty answer bucket for a question nobody answered;
    # Postgres has no row for "nothing". That is the only allowed difference.
    answers = {qid: by_team for qid, by_team in state.answers.items() if by_team}
    return dataclasses.replace(state, answers=answers)


def live_state(tc: TestClient, game_id: int) -> GameState:
    store = tc.app.state.hub.store  # type: ignore[attr-defined]
    state = tc.portal.call(store.get, game_id)  # type: ignore[union-attr]
    assert state is not None
    return state


def assert_db_matches_live(tc: TestClient, settings: Settings, s: Setup, step: str) -> None:
    live = normalized(live_state(tc, s.game_id))
    rebuilt = normalized(load_state_from_db(settings, s.game_id))
    differing = [
        f.name
        for f in dataclasses.fields(GameState)
        if getattr(live, f.name) != getattr(rebuilt, f.name)
    ]
    assert differing == [], f"after {step}: Postgres differs from the live state in {differing}"


def test_postgres_can_rebuild_the_game_after_every_command(
    tc: TestClient, settings: Settings, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    s = setup_game(tc)
    q1, q2 = s.question_ids
    cats, owls = s.team_ids["Котики"], s.team_ids["Сови"]

    def check(step: str) -> None:
        assert_db_matches_live(tc, settings, s, step)

    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as a,
        tc.websocket_connect(team_url(s, "Сови")) as b,
    ):
        for ws in (host, a, b):
            snapshot(ws)
        check("lobby with two teams")

        send(host, "host:start_game")
        receive_until(host, "question_started")
        check("start_game")

        clock.advance(seconds=5)
        send(a, "submit_answer", {"question_id": q1, "text": "Франко"})
        receive_until(a, "answer_accepted")
        check("first answer")
        send(b, "submit_answer", {"question_id": q1, "text": "Шевченко"})
        receive_until(b, "answer_accepted")
        send(b, "submit_answer", {"question_id": q1, "text": "І. Франко"})  # changed its mind
        receive_until(b, "answer_accepted")
        check("changed answer")

        join(tc, s, "Їжаки")  # a late team, in the middle of a question
        receive_until(host, "team_joined")
        check("late team joined")

        send(host, "host:close_question")
        receive_until(host, "question_closed")
        check("close_question")

        send(host, "host:open_review")
        group_id = receive_until(host, "review_ready")["groups"][0]["id"]
        check("open_review (groups)")

        send(host, "host:judge", {"group_id": group_id, "is_correct": True})
        receive_until(host, "review_ready")
        send(host, "host:judge", {"team_ids": [owls], "is_correct": False})  # overrule one
        receive_until(host, "review_ready")
        check("judge")

        send(host, "host:reveal_answer")
        receive_until(host, "answer_revealed")
        check("reveal_answer")

        send(host, "host:show_leaderboard")
        board = receive_until(host, "leaderboard")["teams"]
        assert {t["name"]: t["delta"] for t in board}["Котики"] == 1
        check("show_leaderboard (deltas)")

        # ---- question 2 closes by the timer, nobody answers ----
        send(host, "host:next")
        receive_until(host, "question_started")
        check("next question")
        clock.advance(seconds=30)
        sleeper.release()
        assert receive_until(host, "question_closed")["reason"] == "timer"
        check("closed by the timer")

        send(host, "host:open_review")
        receive_until(host, "review_ready")
        send(host, "host:reveal_answer")
        receive_until(host, "answer_revealed")
        check("empty review revealed")

        send(host, "host:next")  # the last question: game over
        final = receive_until(host, "game_finished")["leaderboard"]
        check("finished")

    assert [(t["name"], t["score"]) for t in final][0] == ("Котики", 1)
    assert {cats, owls} <= {t["team_id"] for t in final}


def test_quiz_edited_during_the_game_does_not_change_a_rebuilt_game(
    tc: TestClient, settings: Settings
) -> None:
    """The quiz may be edited while a game runs (questions nobody answered yet).
    A game rebuilt from Postgres must keep what it started with."""
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")

    headers = {"Authorization": f"Bearer {s.host_token}"}
    game = ok(tc.get(f"/games/{s.game_id}", headers=headers))
    ok(tc.patch(f"/questions/{s.question_ids[1]}", json={"text": "Змінено"}, headers=headers))
    ok(tc.patch(f"/quizzes/{game['quiz_id']}", json={"similarity_threshold": 50}, headers=headers))

    rebuilt = load_state_from_db(settings, s.game_id)
    assert rebuilt.questions[1].text == "Столиця?"  # as at game start
    assert rebuilt.similarity_threshold == 85


def test_a_stale_writer_is_rejected_and_its_answers_rolled_back(
    tc: TestClient, settings: Settings
) -> None:
    """Fencing: if two instances ever ran the same command at once (a lock lost during
    a long pause), the second one to commit must change nothing."""
    import asyncio

    from app.db import create_engine, create_sessionmaker
    from app.engine import commands as c
    from app.engine.commands import Actor
    from app.engine.engine import apply
    from app.realtime.persistence import StaleGameState, persist_changes

    s = setup_game(tc)
    with tc.websocket_connect(host_url(s)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")
    base = load_state_from_db(settings, s.game_id)
    q1 = s.question_ids[0]
    now = base.question_started_at

    def answer(team: str, text: str):
        cmd = c.SubmitAnswer(question_id=q1, text=text)
        return apply(base, cmd, Actor.team(s.team_ids[team]), now).state  # type: ignore[arg-type]

    first, second = answer("Котики", "Франко"), answer("Сови", "Шевченко")
    assert first.version == second.version == base.version + 1  # both from the same base

    async def write(new: GameState) -> None:
        engine = create_engine(settings.database_url, null_pool=True)
        try:
            async with create_sessionmaker(engine)() as session:
                await persist_changes(session, base, new, now)
                await session.commit()
        finally:
            await engine.dispose()

    asyncio.run(write(first))
    with pytest.raises(StaleGameState):
        asyncio.run(write(second))

    stored = load_state_from_db(settings, s.game_id)
    assert stored.version == first.version
    texts = {a.raw_text for a in stored.answers.get(q1, {}).values()}
    assert texts == {"Франко"}  # the stale writer's answer was rolled back with it


def test_phase_check_constraint_lists_every_engine_phase() -> None:
    """A new Phase in the engine without updating the constraint would make every
    cursor write of that phase fail in Postgres."""
    import re

    from sqlalchemy import CheckConstraint

    from app.engine.state import Phase
    from app.models import Game

    sql = next(
        str(c.sqltext)
        for c in Game.__table__.constraints
        if isinstance(c, CheckConstraint) and "phase IN" in str(c.sqltext)
    )
    assert set(re.findall(r"'([a-z_]+)'", sql)) == {p.value for p in Phase}


@pytest.mark.parametrize("backend", ["memory"], indirect=True)
def test_screen_link_still_works_after_rebuild(tc: TestClient, make_ws_app) -> None:
    s = setup_game(tc)
    with tc.websocket_connect(host_url(s)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")
    with TestClient(make_ws_app()) as fresh, fresh.websocket_connect(screen_url(s)) as screen:
        snap = snapshot(screen)
    assert snap["game"]["phase"] == "question_active"
    assert "correct_answer" not in snap["question"]  # role filtering still applies
