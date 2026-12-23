"""Every command x every role x every phase: allowed exactly as the table says.

7 phases x 11 commands x 4 roles = 308 combinations, all checked.
"""

import copy
import dataclasses
from datetime import timedelta

import pytest

from games.engine import commands as c
from games.engine.commands import Actor
from games.engine.engine import apply
from games.engine.errors import EngineError, ErrorCode
from games.engine.state import Phase, Role
from games.engine.transitions import RULES, is_allowed
from tests.engine.helpers import HOST_ID, OTHER_HOST_ID, TEAM_A, TEAM_C, Game

ACTORS = {
    Role.HOST: Actor.host(HOST_ID),
    Role.TEAM: Actor.team(TEAM_A),
    Role.SCREEN: Actor.screen(),
    Role.SYSTEM: Actor.system(),
}


def sample_command(command_type: type, game: Game) -> c.Command:
    """A valid example of each command for the given game."""
    question = game.state.current_question
    question_id = question.id if question else 11
    group_id = game.state.groups[0].id if game.state.groups else "g1"
    samples = {
        c.StartGame: c.StartGame(),
        c.CloseQuestion: c.CloseQuestion(),
        c.OpenReview: c.OpenReview(),
        c.Judge: c.Judge(is_correct=True, group_id=group_id),
        c.RevealAnswer: c.RevealAnswer(),
        c.ShowLeaderboard: c.ShowLeaderboard(),
        c.Next: c.Next(),
        c.Finish: c.Finish(),
        c.SubmitAnswer: c.SubmitAnswer(question_id, "Відповідь"),
        c.Timeout: c.Timeout(question_id),
        c.TeamJoined: c.TeamJoined(TEAM_C, "Нова команда"),
    }
    return samples[command_type]


# The expected table, written out by hand (independently of RULES) as a specification.
EXPECTED_ALLOWED: set[tuple[type, Role, Phase]] = {
    (c.StartGame, Role.HOST, Phase.LOBBY),
    (c.CloseQuestion, Role.HOST, Phase.QUESTION_ACTIVE),
    (c.OpenReview, Role.HOST, Phase.QUESTION_CLOSED),
    (c.Judge, Role.HOST, Phase.REVIEW),
    (c.RevealAnswer, Role.HOST, Phase.REVIEW),
    (c.ShowLeaderboard, Role.HOST, Phase.ANSWER_REVEALED),
    (c.Next, Role.HOST, Phase.ANSWER_REVEALED),
    (c.Next, Role.HOST, Phase.LEADERBOARD),
    (c.Finish, Role.HOST, Phase.LOBBY),
    (c.Finish, Role.HOST, Phase.ANSWER_REVEALED),
    (c.Finish, Role.HOST, Phase.LEADERBOARD),
    (c.SubmitAnswer, Role.TEAM, Phase.QUESTION_ACTIVE),
    # Allowed by the table so a queued answer can be judged by its arrival time; the
    # handler refuses anything that arrived after the close (test_deadline_fairness).
    (c.SubmitAnswer, Role.TEAM, Phase.QUESTION_CLOSED),
    *((c.Timeout, Role.SYSTEM, phase) for phase in Phase),
    *((c.TeamJoined, Role.SYSTEM, phase) for phase in Phase if phase != Phase.FINISHED),
}

ALL_CASES = [
    (command_type, role, phase) for command_type in RULES for role in Role for phase in Phase
]


def test_rules_table_matches_the_specification() -> None:
    actual = {case for case in ALL_CASES if is_allowed(*case)}

    assert actual == EXPECTED_ALLOWED


@pytest.mark.parametrize(
    ("command_type", "role", "phase"),
    ALL_CASES,
    ids=lambda v: getattr(v, "__name__", str(v)),
)
def test_every_combination(command_type: type, role: Role, phase: Phase) -> None:
    game = Game().drive_to(phase)
    before = copy.deepcopy(game.state)
    command = sample_command(command_type, game)
    if isinstance(command, c.SubmitAnswer) and game.state.question_closed_at is not None:
        # In QUESTION_CLOSED only an answer that arrived before the close may be applied.
        arrived = game.state.question_closed_at - timedelta(milliseconds=1)
        command = dataclasses.replace(command, received_at=arrived)
    allowed = (command_type, role, phase) in EXPECTED_ALLOWED

    table_errors = {ErrorCode.FORBIDDEN, ErrorCode.NOT_OWNER, RULES[command_type].wrong_phase}
    if allowed:
        # The table lets it through. A business rule may still say no
        # (e.g. RevealAnswer with unjudged answers), but never a table error.
        try:
            apply(game.state, command, ACTORS[role], game.clock.now())
        except EngineError as error:
            assert error.code not in table_errors, error
    else:
        with pytest.raises(EngineError) as error:
            apply(game.state, command, ACTORS[role], game.clock.now())
        expected = RULES[command_type]
        if role not in expected.roles:
            assert error.value.code == ErrorCode.FORBIDDEN
        else:
            assert error.value.code == expected.wrong_phase

    # The input state is never modified, whether the command succeeded or not.
    assert game.state == before


@pytest.mark.parametrize(
    "command",
    [c.StartGame(), c.Finish()],
    ids=["StartGame", "Finish"],
)
def test_another_host_cannot_control_the_game(command: c.Command) -> None:
    game = Game()

    with pytest.raises(EngineError) as error:
        game.send(command, Actor.host(OTHER_HOST_ID))

    assert error.value.code == ErrorCode.NOT_OWNER
    assert game.state.phase == Phase.LOBBY


@pytest.mark.parametrize("phase", list(Phase))
def test_screen_can_never_change_anything(phase: Phase) -> None:
    game = Game().drive_to(phase)
    for command_type in RULES:
        with pytest.raises(EngineError) as error:
            game.send(sample_command(command_type, game), Actor.screen())
        assert error.value.code == ErrorCode.FORBIDDEN


def test_target_phases() -> None:
    """The happy path visits phases in the documented order."""
    game = Game()
    visited = [game.state.phase]
    for command in [c.StartGame(), c.CloseQuestion(), c.OpenReview()]:
        game.send(command)
        visited.append(game.state.phase)
    game.judge_all()  # no answers -> no groups, nothing to judge
    for command in [c.RevealAnswer(), c.ShowLeaderboard(), c.Next()]:
        game.send(command)
        visited.append(game.state.phase)

    assert visited == [
        Phase.LOBBY,
        Phase.QUESTION_ACTIVE,
        Phase.QUESTION_CLOSED,
        Phase.REVIEW,
        Phase.ANSWER_REVEALED,
        Phase.LEADERBOARD,
        Phase.QUESTION_ACTIVE,  # second question
    ]
