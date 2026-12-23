"""Text fields with the same cleaning rules as the FastAPI (pydantic) version.

- OneLine:   collapse runs of spaces ("  Нічні   сови " -> "Нічні сови"), then check length.
- MultiLine: strip the ends, keep line breaks.
- Optional:  a blank string becomes None.
- VisibleName: no invisible characters (zero-width, direction controls), at least one
  visible character (team names).

Strings must be strings: a number sent as a title is an error, not "42".
"""

from typing import Any

from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from games.engine.errors import require
from games.engine.normalize import has_visible_character, hidden_characters


def collapse_spaces(value: str) -> str:
    return " ".join(value.split())


@extend_schema_field(OpenApiTypes.STR)
class StrictText(serializers.Field):
    default_error_messages = {
        "type": "Input should be a valid string",
        "min": "String should have at least {min} character",
        "max": "String should have at most {max} characters",
    }

    def __init__(
        self,
        *,
        max_length: int,
        min_length: int = 1,
        collapse: bool = True,
        optional: bool = False,
        **kwargs: Any,
    ) -> None:
        self.max_length = max_length
        self.min_length = min_length
        self.collapse = collapse
        self.optional = optional
        if optional:
            kwargs.setdefault("allow_null", True)
        super().__init__(**kwargs)

    def clean(self, value: str) -> str:
        return collapse_spaces(value) if self.collapse else value.strip()

    def to_internal_value(self, data: Any) -> str | None:
        if not isinstance(data, str):
            self.fail("type")
        if self.optional:
            if len(data) > self.max_length:
                self.fail("max", max=self.max_length)
            return data.strip() or None
        value = self.clean(data)
        if len(value) < self.min_length:
            self.fail("min", min=self.min_length)
        if len(value) > self.max_length:
            self.fail("max", max=self.max_length)
        return value

    def to_representation(self, value: Any) -> Any:
        return value


class VisibleName(StrictText):
    def to_internal_value(self, data: Any) -> str | None:
        value = require(super().to_internal_value(data), "team name")  # never optional
        if hidden := hidden_characters(value):
            codes = ", ".join(f"U+{ord(ch):04X}" for ch in dict.fromkeys(hidden))
            raise serializers.ValidationError(
                f"Value error, must not contain invisible characters ({codes})"
            )
        if not has_visible_character(value):
            raise serializers.ValidationError(
                "Value error, must contain at least one visible character"
            )
        return value


class StrictInt(serializers.IntegerField):
    """An integer, not a boolean and not a float with a fraction (pydantic's rules)."""

    def to_internal_value(self, data: Any) -> int:
        if isinstance(data, bool):
            self.fail("invalid")
        return super().to_internal_value(data)


class Strict(serializers.Serializer):
    """Unknown fields are an error (pydantic extra="forbid"): a typo is not silently ignored."""

    def to_internal_value(self, data: Any) -> Any:
        if not isinstance(data, dict):
            raise serializers.ValidationError(
                {"non_field_errors": ["Input should be a valid dictionary"]}
            )
        unknown = sorted(set(data) - set(self.fields))
        errors: dict[str, list[str]] = {
            name: ["Extra inputs are not permitted"] for name in unknown
        }
        try:
            value = super().to_internal_value(data)
        except serializers.ValidationError as error:
            merged: dict[str, Any] = {}
            if isinstance(error.detail, dict):
                merged.update({str(k): v for k, v in error.detail.items()})
            merged.update(errors)
            raise serializers.ValidationError(merged) from error
        if errors:
            raise serializers.ValidationError(errors)
        return value


class PatchSerializer(Strict):
    """PATCH: omitted fields stay unchanged; these ones may be omitted but not null."""

    non_nullable: tuple[str, ...] = ()

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        for name in self.non_nullable:
            if name in attrs and attrs[name] is None:
                raise serializers.ValidationError({name: [f"{name} cannot be null"]})
        return attrs
