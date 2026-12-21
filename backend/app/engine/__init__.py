"""Pure game engine. See docs/learning/03-game-engine.md.

Public API:
    apply(state, command, actor, now) -> Result(state, messages)
    build_snapshot(state, viewer, now) -> dict
"""

from app.engine.clock import Clock, FakeClock, SystemClock
from app.engine.commands import Actor
from app.engine.engine import Result, apply
from app.engine.errors import EngineError, ErrorCode
from app.engine.snapshot import build_snapshot
from app.engine.state import GameState, Phase, QuestionData, Role, TeamState, new_game_state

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
