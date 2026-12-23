"""The table of allowed commands: command x role x phase.

Anything not listed here is rejected with an error and the state stays unchanged.
The target phase of each command is documented in docs/learning/03-game-engine.md
and implemented by its handler in engine.py.
"""

from dataclasses import dataclass

from games.engine import commands as c
from games.engine.errors import ErrorCode
from games.engine.state import Phase, Role

ALL_PHASES = frozenset(Phase)
NOT_FINISHED = ALL_PHASES - {Phase.FINISHED}


@dataclass(frozen=True)
class Rule:
    roles: frozenset[Role]
    phases: frozenset[Phase]
    # Error code when the role is fine but the phase is wrong.
    wrong_phase: ErrorCode = ErrorCode.INVALID_TRANSITION


HOST = frozenset({Role.HOST})

RULES: dict[type, Rule] = {
    c.StartGame: Rule(HOST, frozenset({Phase.LOBBY})),
    c.CloseQuestion: Rule(HOST, frozenset({Phase.QUESTION_ACTIVE})),
    c.OpenReview: Rule(HOST, frozenset({Phase.QUESTION_CLOSED})),
    c.Judge: Rule(HOST, frozenset({Phase.REVIEW})),
    c.RevealAnswer: Rule(HOST, frozenset({Phase.REVIEW})),
    c.ShowLeaderboard: Rule(HOST, frozenset({Phase.ANSWER_REVEALED})),
    c.Next: Rule(HOST, frozenset({Phase.ANSWER_REVEALED, Phase.LEADERBOARD})),
    c.Finish: Rule(HOST, frozenset({Phase.LOBBY, Phase.ANSWER_REVEALED, Phase.LEADERBOARD})),
    # QUESTION_CLOSED too: an answer that arrived before the close may get its turn after
    # it (the handler checks the arrival time and refuses everything else).
    c.SubmitAnswer: Rule(
        frozenset({Role.TEAM}),
        frozenset({Phase.QUESTION_ACTIVE, Phase.QUESTION_CLOSED}),
        wrong_phase=ErrorCode.QUESTION_CLOSED,
    ),
    # A timer may fire in any phase; its handler ignores stale timers.
    c.Timeout: Rule(frozenset({Role.SYSTEM}), ALL_PHASES),
    c.TeamJoined: Rule(frozenset({Role.SYSTEM}), NOT_FINISHED, wrong_phase=ErrorCode.GAME_FINISHED),
}


def is_allowed(command_type: type, role: Role, phase: Phase) -> bool:
    rule = RULES[command_type]
    return role in rule.roles and phase in rule.phases
