"""Commands: what someone wants to happen. The engine decides whether it may."""

from dataclasses import dataclass
from datetime import datetime

from games.engine.state import Role


@dataclass(frozen=True)
class Actor:
    """Who sends the command. Filled in by the server from the token, never by the client."""

    role: Role
    host_id: int | None = None
    team_id: int | None = None

    @classmethod
    def host(cls, host_id: int) -> "Actor":
        return cls(Role.HOST, host_id=host_id)

    @classmethod
    def team(cls, team_id: int) -> "Actor":
        return cls(Role.TEAM, team_id=team_id)

    @classmethod
    def screen(cls) -> "Actor":
        return cls(Role.SCREEN)

    @classmethod
    def system(cls) -> "Actor":
        return cls(Role.SYSTEM)


# ---------- host ----------


@dataclass(frozen=True)
class StartGame:
    pass


@dataclass(frozen=True)
class CloseQuestion:
    pass


@dataclass(frozen=True)
class OpenReview:
    pass


@dataclass(frozen=True)
class Judge:
    """Judge a whole group, or individual teams' answers (exactly one of the two)."""

    is_correct: bool
    group_id: str | None = None
    team_ids: tuple[int, ...] | None = None


@dataclass(frozen=True)
class RevealAnswer:
    pass


@dataclass(frozen=True)
class ShowLeaderboard:
    pass


@dataclass(frozen=True)
class Next:
    pass


@dataclass(frozen=True)
class Finish:
    pass


# ---------- team ----------


@dataclass(frozen=True)
class SubmitAnswer:
    question_id: int
    text: str
    # When the answer reached the server, stamped by the server (never by the client).
    # Commands of one game wait for each other, so this can be well before "now".
    received_at: datetime | None = None


# ---------- system ----------


@dataclass(frozen=True)
class Timeout:
    """The timer of a specific question fired. A stale timer (other question) is ignored."""

    question_id: int


@dataclass(frozen=True)
class TeamJoined:
    team_id: int
    name: str


Command = (
    StartGame
    | CloseQuestion
    | OpenReview
    | Judge
    | RevealAnswer
    | ShowLeaderboard
    | Next
    | Finish
    | SubmitAnswer
    | Timeout
    | TeamJoined
)
