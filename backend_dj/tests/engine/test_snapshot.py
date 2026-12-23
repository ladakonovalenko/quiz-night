"""Role filtering: who may see what, in every phase.

The strongest check is textual: we serialize the snapshot to JSON and search
for secret strings. If a field leaks under any name, the test catches it.
"""

import json

import pytest

from games.engine import commands as c
from games.engine.commands import Actor
from games.engine.messages import Outgoing
from games.engine.snapshot import build_snapshot
from games.engine.state import REVEALED_PHASES, Phase, Role
from tests.engine.helpers import (
    HOST,
    SECRET_ANSWER,
    SECRET_VARIANT,
    TEAM_A,
    TEAM_B,
    Game,
)

TEAM_A_TEXT = "Відповідь-Альфа-Унікальна"
TEAM_B_TEXT = "Відповідь-Бета-Унікальна"

PHASES_BEFORE_REVEAL = [p for p in Phase if p not in REVEALED_PHASES and p != Phase.LOBBY]


def game_in(phase: Phase) -> Game:
    """Question 11 (secret answer); both teams answered with unique texts.
    Team A is judged correct, team B incorrect."""
    game = Game()
    if phase == Phase.LOBBY:
        return game

    steps = [
        (Phase.QUESTION_ACTIVE, lambda: None),
        (Phase.QUESTION_CLOSED, lambda: game.send(c.CloseQuestion())),
        (Phase.REVIEW, lambda: game.send(c.OpenReview())),
        (Phase.ANSWER_REVEALED, lambda: _judge_and_reveal(game)),
        (Phase.LEADERBOARD, lambda: game.send(c.ShowLeaderboard())),
        (Phase.FINISHED, lambda: game.send(c.Finish())),
    ]
    game.send(c.StartGame())
    game.answer(TEAM_A, TEAM_A_TEXT)
    game.answer(TEAM_B, TEAM_B_TEXT)
    for step_phase, action in steps:
        action()
        if step_phase == phase:
            break
    assert game.state.phase == phase
    return game


def _judge_and_reveal(game: Game) -> None:
    game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,)))
    game.send(c.Judge(is_correct=False, team_ids=(TEAM_B,)))
    game.send(c.RevealAnswer())


def as_json(snapshot: dict) -> str:
    return json.dumps(snapshot, ensure_ascii=False)


def snapshot_for(game: Game, actor: Actor) -> str:
    return as_json(build_snapshot(game.state, actor, game.clock.now()))


# ---------- correct answer ----------


@pytest.mark.parametrize("phase", PHASES_BEFORE_REVEAL)
@pytest.mark.parametrize("actor", [Actor.team(TEAM_A), Actor.screen()], ids=["team", "screen"])
def test_correct_answer_is_hidden_before_reveal(phase: Phase, actor: Actor) -> None:
    text = snapshot_for(game_in(phase), actor)

    assert SECRET_ANSWER not in text
    assert SECRET_VARIANT not in text
    assert "Пояснення 11" not in text  # the explanation is a spoiler too


@pytest.mark.parametrize("phase", sorted(REVEALED_PHASES))
@pytest.mark.parametrize("actor", [Actor.team(TEAM_A), Actor.screen()], ids=["team", "screen"])
def test_correct_answer_is_visible_after_reveal(phase: Phase, actor: Actor) -> None:
    snapshot = build_snapshot(game_in(phase).state, actor, game_in(phase).clock.now())

    assert snapshot["reveal"]["correct_answer"] == SECRET_ANSWER
    # Accepted variants are the host's working notes and are never shown.
    assert SECRET_VARIANT not in as_json(snapshot)


@pytest.mark.parametrize("phase", list(Phase))
def test_host_always_sees_the_correct_answer(phase: Phase) -> None:
    snapshot = build_snapshot(game_in(phase).state, HOST, game_in(phase).clock.now())

    if phase == Phase.LOBBY:
        assert snapshot["host"]["correct_answer"] is None  # no question yet
    else:
        assert snapshot["host"]["correct_answer"] == SECRET_ANSWER
        assert snapshot["host"]["accepted_variants"] == [SECRET_VARIANT]


# ---------- answer texts ----------


@pytest.mark.parametrize("phase", list(Phase))
def test_screen_never_sees_any_answer_text(phase: Phase) -> None:
    text = snapshot_for(game_in(phase), Actor.screen())

    assert TEAM_A_TEXT not in text
    assert TEAM_B_TEXT not in text


@pytest.mark.parametrize("phase", [p for p in Phase if p != Phase.LOBBY])
def test_team_sees_only_its_own_answer(phase: Phase) -> None:
    text = snapshot_for(game_in(phase), Actor.team(TEAM_A))

    assert TEAM_A_TEXT in text
    assert TEAM_B_TEXT not in text


@pytest.mark.parametrize("phase", [p for p in Phase if p != Phase.LOBBY])
def test_host_sees_every_answer(phase: Phase) -> None:
    text = snapshot_for(game_in(phase), HOST)

    assert TEAM_A_TEXT in text
    assert TEAM_B_TEXT in text


# ---------- verdicts and scores ----------


def test_team_does_not_learn_its_verdict_or_score_during_review() -> None:
    game = game_in(Phase.REVIEW)
    before = build_snapshot(game.state, Actor.team(TEAM_A), game.clock.now())

    game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,)))
    after = build_snapshot(game.state, Actor.team(TEAM_A), game.clock.now())

    # The host already marked it correct, but nothing changes for the team yet.
    assert after["me"] == before["me"]
    assert after["me"]["score"] == 0
    assert after["me"]["answer"]["is_correct"] is None


def test_team_sees_verdict_and_score_after_reveal() -> None:
    game = game_in(Phase.ANSWER_REVEALED)

    me_a = build_snapshot(game.state, Actor.team(TEAM_A), game.clock.now())["me"]
    me_b = build_snapshot(game.state, Actor.team(TEAM_B), game.clock.now())["me"]

    assert me_a["answer"]["is_correct"] is True
    assert me_a["score"] == 1
    assert me_b["answer"]["is_correct"] is False
    assert me_b["score"] == 0


def test_groups_are_only_in_the_host_snapshot() -> None:
    game = game_in(Phase.REVIEW)

    host = build_snapshot(game.state, HOST, game.clock.now())
    team = build_snapshot(game.state, Actor.team(TEAM_A), game.clock.now())
    screen = build_snapshot(game.state, Actor.screen(), game.clock.now())

    # Both texts share the words "Відповідь" and "Унікальна", so they may form one group:
    # what matters here is that every team is covered and only the host sees it.
    grouped_teams = sorted(t for g in host["host"]["groups"] for t in g["team_ids"])
    assert grouped_teams == [TEAM_A, TEAM_B]
    assert "groups" not in as_json(team)
    assert "groups" not in as_json(screen)


# ---------- timer and structure ----------


def test_timer_in_snapshot_counts_down() -> None:
    game = game_in(Phase.QUESTION_ACTIVE)
    game.clock.advance(seconds=12, milliseconds=500)

    timer = build_snapshot(game.state, Actor.screen(), game.clock.now())["timer"]

    assert timer["remaining_ms"] == 17_500
    assert timer["ends_at"] - timer["server_now"] == 17_500


def test_remaining_time_never_goes_negative() -> None:
    game = game_in(Phase.QUESTION_ACTIVE)
    game.clock.advance(seconds=45)

    timer = build_snapshot(game.state, Actor.screen(), game.clock.now())["timer"]

    assert timer["remaining_ms"] == 0


@pytest.mark.parametrize("phase", [p for p in Phase if p != Phase.QUESTION_ACTIVE])
def test_no_timer_outside_active_question(phase: Phase) -> None:
    game = game_in(phase)

    assert build_snapshot(game.state, Actor.screen(), game.clock.now())["timer"] is None


@pytest.mark.parametrize("phase", list(Phase))
@pytest.mark.parametrize("role", [Role.HOST, Role.TEAM, Role.SCREEN])
def test_snapshot_is_json_and_has_the_common_shape(phase: Phase, role: Role) -> None:
    game = game_in(phase)
    actor = {Role.HOST: HOST, Role.TEAM: Actor.team(TEAM_A), Role.SCREEN: Actor.screen()}[role]

    snapshot = json.loads(snapshot_for(game, actor))  # must survive a JSON round trip

    assert snapshot["role"] == role.value
    assert snapshot["game"]["phase"] == phase.value
    assert snapshot["game"]["version"] == game.state.version
    assert [t["name"] for t in snapshot["teams"]] == ["Команда 101", "Команда 102"]


def test_leaderboard_is_public_in_leaderboard_phase() -> None:
    game = game_in(Phase.LEADERBOARD)

    for actor in [HOST, Actor.team(TEAM_B), Actor.screen()]:
        board = build_snapshot(game.state, actor, game.clock.now())["leaderboard"]
        assert [(t["name"], t["score"], t["place"]) for t in board] == [
            ("Команда 101", 1, 1),
            ("Команда 102", 0, 2),
        ]


# ---------- messages follow the same rules as snapshots ----------


def messages_seen_by(messages: tuple[Outgoing, ...], role: Role, team_id=None) -> str:
    visible = [m for m in messages if m.audience.includes(role, team_id)]
    return json.dumps([m.payload for m in visible], ensure_ascii=False)


def test_no_message_leaks_answers_to_screen_or_other_teams() -> None:
    game = Game()
    collected: list[Outgoing] = []
    for step in [
        lambda: game.send(c.StartGame()),
        lambda: game.answer(TEAM_A, TEAM_A_TEXT),
        lambda: game.answer(TEAM_B, TEAM_B_TEXT),
        lambda: game.send(c.CloseQuestion()),
        lambda: game.send(c.OpenReview()),
        lambda: game.send(c.Judge(is_correct=True, team_ids=(TEAM_A,))),
        lambda: game.send(c.Judge(is_correct=False, team_ids=(TEAM_B,))),
    ]:
        collected.extend(step().messages)

    # Before the reveal: the secret answer reaches nobody but the host.
    for role, team_id in [(Role.SCREEN, None), (Role.TEAM, TEAM_A), (Role.TEAM, TEAM_B)]:
        seen = messages_seen_by(tuple(collected), role, team_id)
        assert SECRET_ANSWER not in seen
    assert TEAM_B_TEXT not in messages_seen_by(tuple(collected), Role.TEAM, TEAM_A)
    assert TEAM_A_TEXT not in messages_seen_by(tuple(collected), Role.SCREEN)
    assert TEAM_A_TEXT in messages_seen_by(tuple(collected), Role.HOST)

    reveal = game.send(c.RevealAnswer()).messages
    assert TEAM_B_TEXT not in messages_seen_by(reveal, Role.TEAM, TEAM_A)
    assert TEAM_A_TEXT not in messages_seen_by(reveal, Role.SCREEN)
    assert SECRET_ANSWER in messages_seen_by(reveal, Role.SCREEN)
