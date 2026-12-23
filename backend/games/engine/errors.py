"""Engine errors. A rejected command never changes the state."""

from enum import StrEnum


class ErrorCode(StrEnum):
    # who may send what
    FORBIDDEN = "forbidden"  # this role may not send this command
    NOT_OWNER = "not_owner"  # a host, but not the host of this game
    INVALID_TRANSITION = "invalid_transition"  # not allowed in the current phase
    GAME_FINISHED = "game_finished"
    NO_TEAMS = "no_teams"
    INVALID_PAYLOAD = "invalid_payload"

    # answers (sent to the team as answer_rejected.reason)
    QUESTION_CLOSED = "question_closed"
    TIME_IS_UP = "time_is_up"
    WRONG_QUESTION = "wrong_question"
    EMPTY_ANSWER = "empty"
    ANSWER_TOO_LONG = "too_long"
    UNKNOWN_TEAM = "unknown_team"

    # review
    UNKNOWN_GROUP = "unknown_group"
    UNKNOWN_ANSWER = "unknown_answer"
    UNJUDGED_ANSWERS = "unjudged_answers"


class EngineError(Exception):
    def __init__(self, code: ErrorCode, message: str) -> None:
        super().__init__(f"{code}: {message}")
        self.code = code
        self.message = message


# ---------- invariants (bugs, not bad requests) ----------


class InvariantError(RuntimeError):
    """The code reached a state its own rules forbid: a bug, never a user error.

    Used instead of `assert`, which `python -O` silently removes.
    """


def require[T](value: T | None, what: str) -> T:
    """Returns value, or raises InvariantError if it is None."""
    if value is None:
        raise InvariantError(f"{what} is missing")
    return value


def expect_type[T](value: object, kind: type[T]) -> T:
    """Returns value narrowed to `kind`, or raises InvariantError."""
    if not isinstance(value, kind):
        raise InvariantError(f"expected {kind.__name__}, got {type(value).__name__}")
    return value
