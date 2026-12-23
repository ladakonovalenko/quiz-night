"""Everything the engine knows about one game, as plain dataclasses."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum


class Phase(StrEnum):
    LOBBY = "lobby"
    QUESTION_ACTIVE = "question_active"
    QUESTION_CLOSED = "question_closed"
    REVIEW = "review"
    ANSWER_REVEALED = "answer_revealed"
    LEADERBOARD = "leaderboard"
    FINISHED = "finished"


# Phases in which the correct answer of the current question is public.
REVEALED_PHASES = frozenset({Phase.ANSWER_REVEALED, Phase.LEADERBOARD, Phase.FINISHED})


class Role(StrEnum):
    HOST = "host"
    TEAM = "team"
    SCREEN = "screen"
    # Internal events (timer, team joined via REST). Never accepted from the network.
    SYSTEM = "system"


@dataclass(frozen=True)
class QuestionData:
    """A copy of a question taken at game start. Editing the quiz later does not affect it."""

    id: int
    round_number: int
    round_title: str
    number_in_round: int
    text: str
    correct_answer: str
    accepted_variants: tuple[str, ...]
    answer_time_sec: int  # already resolved: question value or the quiz default
    points: int
    explanation: str | None = None


@dataclass
class TeamState:
    id: int
    name: str


@dataclass
class AnswerState:
    team_id: int
    question_id: int
    raw_text: str
    normalized_text: str
    submitted_at: datetime
    is_correct: bool | None = None  # None = not judged yet
    points_awarded: int = 0
    judged_at: datetime | None = None


@dataclass(frozen=True)
class GroupVariant:
    """One spelling inside a group, e.g. "І. Франко" ×2."""

    text: str  # how teams typed it (most common form)
    normalized: str
    team_ids: tuple[int, ...]

    @property
    def count(self) -> int:
        return len(self.team_ids)


@dataclass(frozen=True)
class AnswerGroup:
    id: str  # "g1", "g2"... stable while the question is in review
    variants: tuple[GroupVariant, ...]  # first one is the representative
    match_score: float  # best similarity to the correct answer or accepted variants
    likely_correct: bool

    @property
    def representative(self) -> str:
        return self.variants[0].text

    @property
    def team_ids(self) -> tuple[int, ...]:
        return tuple(team_id for v in self.variants for team_id in v.team_ids)


@dataclass(frozen=True)
class Standing:
    team_id: int
    name: str
    score: int
    delta: int  # change since the previously shown leaderboard
    place: int  # 1, 1, 3 ranking


@dataclass
class GameState:
    game_id: int
    code: str
    host_id: int
    quiz_title: str
    similarity_threshold: int
    questions: tuple[QuestionData, ...]

    phase: Phase = Phase.LOBBY
    question_index: int = -1  # -1 before the first question
    question_started_at: datetime | None = None
    question_ends_at: datetime | None = None
    # When the question was closed (by the host or the timer). An answer that reached the
    # server before min(ends_at, closed_at) counts even if its turn came after the close.
    # Not kept in Postgres: a game rebuilt from the database after a close has None here,
    # and then a queued answer is refused (the safe side).
    question_closed_at: datetime | None = None

    # dicts keep insertion order: teams are listed in join order.
    teams: dict[int, TeamState] = field(default_factory=dict)
    # question_id -> team_id -> answer
    answers: dict[int, dict[int, AnswerState]] = field(default_factory=dict)
    groups: tuple[AnswerGroup, ...] = ()

    leaderboard: tuple[Standing, ...] = ()
    last_shown_scores: dict[int, int] = field(default_factory=dict)

    # Grows by one with every change. Lets clients and stores spot stale data.
    version: int = 0

    @property
    def current_question(self) -> QuestionData | None:
        if 0 <= self.question_index < len(self.questions):
            return self.questions[self.question_index]
        return None

    @property
    def is_last_question(self) -> bool:
        return self.question_index == len(self.questions) - 1

    def answers_for(self, question_id: int) -> dict[int, AnswerState]:
        return self.answers.setdefault(question_id, {})


def new_game_state(
    *,
    game_id: int,
    code: str,
    host_id: int,
    quiz_title: str,
    similarity_threshold: int,
    questions: list[QuestionData],
    teams: list[TeamState] | None = None,
) -> GameState:
    if not questions:
        raise ValueError("A game needs at least one question")
    return GameState(
        game_id=game_id,
        code=code,
        host_id=host_id,
        quiz_title=quiz_title,
        similarity_threshold=similarity_threshold,
        questions=tuple(questions),
        teams={team.id: team for team in teams or []},
    )
