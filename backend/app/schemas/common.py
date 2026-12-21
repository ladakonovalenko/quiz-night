"""Reusable field types and helpers for request/response schemas."""

from typing import Annotated, Any, ClassVar

from pydantic import AfterValidator, BaseModel, ConfigDict, StringConstraints, model_validator

from app import limits
from app.engine.normalize import has_visible_character, hidden_characters


def collapse_spaces(value: str) -> str:
    # "  Нічні   сови " -> "Нічні сови"
    return " ".join(value.split())


def visible_name(value: str) -> str:
    """Rejects names that cannot be seen or that hide text tricks (see normalize.py)."""
    if hidden := hidden_characters(value):
        codes = ", ".join(f"U+{ord(ch):04X}" for ch in dict.fromkeys(hidden))
        raise ValueError(f"must not contain invisible characters ({codes})")
    if not has_visible_character(value):
        raise ValueError("must contain at least one visible character")
    return value


def blank_to_none(value: str) -> str | None:
    stripped = value.strip()
    return stripped or None


# Field types. Validators run left to right: clean the text first, then check its length.

# One-line required text, e.g. a title or a team name.
QuizTitle = Annotated[
    str,
    AfterValidator(collapse_spaces),
    StringConstraints(min_length=1, max_length=limits.QUIZ_TITLE_MAX_LENGTH),
]
RoundTitle = Annotated[
    str,
    AfterValidator(collapse_spaces),
    StringConstraints(min_length=1, max_length=limits.ROUND_TITLE_MAX_LENGTH),
]
TeamName = Annotated[
    str,
    AfterValidator(collapse_spaces),
    StringConstraints(min_length=1, max_length=limits.TEAM_NAME_MAX_LENGTH),
    AfterValidator(visible_name),
]
DisplayName = Annotated[
    str, AfterValidator(collapse_spaces), StringConstraints(min_length=1, max_length=80)
]
AnswerText = Annotated[
    str,
    AfterValidator(collapse_spaces),
    StringConstraints(min_length=1, max_length=limits.ANSWER_MAX_LENGTH),
]

# Multi-line required text: trimmed, line breaks kept.
QuestionText = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=limits.LONG_TEXT_MAX_LENGTH),
]

# Optional text: a blank string becomes None.
OptionalLongText = (
    Annotated[
        str,
        StringConstraints(max_length=limits.LONG_TEXT_MAX_LENGTH),
        AfterValidator(blank_to_none),
    ]
    | None
)
VenueName = Annotated[str, StringConstraints(max_length=120), AfterValidator(blank_to_none)] | None


class ApiModel(BaseModel):
    # from_attributes: build responses straight from ORM objects.
    # extra="forbid": a typo in a field name is an error, not silently ignored.
    model_config = ConfigDict(from_attributes=True, extra="forbid")


class PatchModel(ApiModel):
    """Base for PATCH bodies: only the fields that were sent are applied.

    Fields listed in NON_NULLABLE may be omitted, but not sent as null.
    """

    NON_NULLABLE: ClassVar[frozenset[str]] = frozenset()

    @model_validator(mode="after")
    def reject_null_for_required_columns(self) -> "PatchModel":
        for field in self.NON_NULLABLE:
            if field in self.model_fields_set and getattr(self, field) is None:
                raise ValueError(f"{field} cannot be null")
        return self

    def changes(self) -> dict[str, Any]:
        return self.model_dump(exclude_unset=True)
