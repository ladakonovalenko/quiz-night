"""Pure game engine. See docs/learning/03-game-engine.md.

Public API:
    apply(state, command, actor, now) -> Result(state, messages)
    build_snapshot(state, viewer, now) -> dict
"""

from games.engine.clock import Clock, FakeClock, SystemClock
from games.engine.commands import Actor
from games.engine.engine import Result, apply
from games.engine.errors import EngineError, ErrorCode
from games.engine.snapshot import build_snapshot
from games.engine.state import GameState, Phase, QuestionData, Role, TeamState, new_game_state

__all__ = [
    "Actor",
    "Clock",
    "EngineError",
    "ErrorCode",
    "FakeClock",
    "GameState",
    "Phase",
    "QuestionData",
    "Result",
    "Role",
    "SystemClock",
    "TeamState",
    "apply",
    "build_snapshot",
    "new_game_state",
]
