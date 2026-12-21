from datetime import datetime
from typing import Annotated, ClassVar

from pydantic import Field, field_validator, model_validator

from app import limits
from app.schemas.common import (
    AnswerText,
    ApiModel,
    OptionalLongText,
    PatchModel,
    QuestionText,
    QuizTitle,
    RoundTitle,
)

AnswerTime = Annotated[int, Field(ge=limits.MIN_ANSWER_TIME_SEC, le=limits.MAX_ANSWER_TIME_SEC)]
Points = Annotated[int, Field(ge=limits.MIN_POINTS, le=limits.MAX_POINTS)]
Similarity = Annotated[int, Field(ge=limits.MIN_SIMILARITY, le=limits.MAX_SIMILARITY)]
Variants = Annotated[list[AnswerText], Field(max_length=limits.MAX_ACCEPTED_VARIANTS)]


def clean_variants(variants: list[str], correct_answer: str | None) -> list[str]:
    """Drop duplicates (case-insensitive) and the correct answer itself; keep order."""
    seen: set[str] = set()
    if correct_answer is not None:
        seen.add(correct_answer.casefold())
    result: list[str] = []
    for variant in variants:
        key = variant.casefold()
        if key not in seen:
            seen.add(key)
            result.append(variant)
    return result


# ---------- quiz ----------


class QuizCreate(ApiModel):
    title: QuizTitle
    description: OptionalLongText = None
    default_answer_time_sec: AnswerTime = 60
    similarity_threshold: Similarity = 85


class QuizUpdate(PatchModel):
    NON_NULLABLE: ClassVar[frozenset[str]] = frozenset(
        {"title", "default_answer_time_sec", "similarity_threshold"}
    )

    title: QuizTitle | None = None
    description: OptionalLongText = None
    default_answer_time_sec: AnswerTime | None = None
    similarity_threshold: Similarity | None = None


# ---------- round ----------


class RoundCreate(ApiModel):
    title: RoundTitle


class RoundUpdate(PatchModel):
    NON_NULLABLE: ClassVar[frozenset[str]] = frozenset({"title"})

    title: RoundTitle | None = None


# ---------- question ----------


class QuestionCreate(ApiModel):
    text: QuestionText
    correct_answer: AnswerText
    accepted_variants: Variants = []
    answer_time_sec: AnswerTime | None = None
    points: Points = 1
    explanation: OptionalLongText = None

    @model_validator(mode="after")
    def dedupe_variants(self) -> "QuestionCreate":
        self.accepted_variants = clean_variants(self.accepted_variants, self.correct_answer)
        return self


class QuestionUpdate(PatchModel):
    NON_NULLABLE: ClassVar[frozenset[str]] = frozenset(
        {"text", "correct_answer", "accepted_variants", "points"}
    )

    text: QuestionText | None = None
    correct_answer: AnswerText | None = None
    accepted_variants: Variants | None = None
    answer_time_sec: AnswerTime | None = None
    points: Points | None = None
    explanation: OptionalLongText = None


# ---------- ordering ----------


class ReorderRequest(ApiModel):
    """The full list of child ids in the new order."""

    ids: list[int] = Field(min_length=1)

    @field_validator("ids")
    @classmethod
    def no_duplicates(cls, ids: list[int]) -> list[int]:
        if len(set(ids)) != len(ids):
            raise ValueError("ids must not repeat")
        return ids


# ---------- responses ----------


class QuestionOut(ApiModel):
    id: int
    round_id: int
    position: int
    text: str
    correct_answer: str
    accepted_variants: list[str]
    answer_time_sec: int | None
    points: int
    explanation: str | None


class RoundOut(ApiModel):
    id: int
    quiz_id: int
    position: int
    title: str
    questions: list[QuestionOut] = []


class QuizSummary(ApiModel):
    id: int
    title: str
    description: str | None
    round_count: int
    question_count: int
    created_at: datetime
    updated_at: datetime


class QuizDetail(ApiModel):
    id: int
    title: str
    description: str | None
    default_answer_time_sec: int
    similarity_threshold: int
    created_at: datetime
    updated_at: datetime
    rounds: list[RoundOut]
