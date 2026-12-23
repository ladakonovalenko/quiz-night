"""WebSocket message format: {"type": "...", "payload": {...}}.

Incoming messages are validated in two steps:
1. the envelope (type + payload object);
2. the payload, with the schema chosen by `type`.
Then they are turned into engine commands. Unknown types are an error, not a crash.
"""

from typing import Any

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from common import limits
from games.engine import commands as c


class Envelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: str = Field(min_length=1, max_length=64)
    payload: dict[str, Any] = Field(default_factory=dict)


class EmptyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubmitAnswerPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question_id: int
    # Generous cap against abuse; the engine applies the real 200-char rule
    # and answers with a friendly answer_rejected {reason: "too_long"}.
    text: str = Field(max_length=limits.ANSWER_MAX_LENGTH * 5)


class JudgePayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_correct: bool
    group_id: str | None = Field(default=None, max_length=16)
    team_ids: list[int] | None = Field(
        default=None, min_length=1, max_length=limits.MAX_TEAMS_PER_GAME
    )

    @model_validator(mode="after")
    def exactly_one_target(self) -> "JudgePayload":
        if (self.group_id is None) == (self.team_ids is None):
            raise ValueError("Send either group_id or team_ids")
        return self


class UnknownMessageType(Exception):
    pass


# Host commands without payload: message type -> engine command.
_SIMPLE_HOST_COMMANDS: dict[str, type] = {
    "host:start_game": c.StartGame,
    "host:close_question": c.CloseQuestion,
    "host:open_review": c.OpenReview,
    "host:reveal_answer": c.RevealAnswer,
    "host:show_leaderboard": c.ShowLeaderboard,
    "host:next": c.Next,
    "host:finish": c.Finish,
}

PING = "ping"


def parse_command(envelope: Envelope) -> c.Command:
    """Envelope -> engine command. Raises UnknownMessageType or ValidationError."""
    if envelope.type in _SIMPLE_HOST_COMMANDS:
        EmptyPayload.model_validate(envelope.payload)
        return _SIMPLE_HOST_COMMANDS[envelope.type]()

    if envelope.type == "submit_answer":
        data = SubmitAnswerPayload.model_validate(envelope.payload)
        return c.SubmitAnswer(question_id=data.question_id, text=data.text)

    if envelope.type == "host:judge":
        judge = JudgePayload.model_validate(envelope.payload)
        return c.Judge(
            is_correct=judge.is_correct,
            group_id=judge.group_id,
            team_ids=tuple(judge.team_ids) if judge.team_ids is not None else None,
        )

    raise UnknownMessageType(envelope.type)


def message(type_: str, payload: dict[str, Any] | None = None) -> dict[str, Any]:
    return {"type": type_, "payload": payload or {}}


def error_message(code: str, message_text: str) -> dict[str, Any]:
    return message("error", {"code": code, "message": message_text})


def short_validation_error(error: ValidationError) -> str:
    first = error.errors()[0]
    location = ".".join(str(part) for part in first["loc"]) or "payload"
    return f"{location}: {first['msg']}"
