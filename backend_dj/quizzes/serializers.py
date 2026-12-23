"""Quiz editor: request validation (same rules as before) and response shapes."""

from typing import Any

from rest_framework import serializers

from common import limits
from common.fields import PatchSerializer, Strict, StrictInt, StrictText
from quizzes.models import Question, Quiz, Round


def answer_time(**kwargs: Any) -> StrictInt:
    return StrictInt(
        min_value=limits.MIN_ANSWER_TIME_SEC, max_value=limits.MAX_ANSWER_TIME_SEC, **kwargs
    )


def points(**kwargs: Any) -> StrictInt:
    return StrictInt(min_value=limits.MIN_POINTS, max_value=limits.MAX_POINTS, **kwargs)


def similarity(**kwargs: Any) -> StrictInt:
    return StrictInt(min_value=limits.MIN_SIMILARITY, max_value=limits.MAX_SIMILARITY, **kwargs)


def title(max_length: int, **kwargs: Any) -> StrictText:
    return StrictText(max_length=max_length, **kwargs)


def long_text(**kwargs: Any) -> StrictText:
    return StrictText(max_length=limits.LONG_TEXT_MAX_LENGTH, optional=True, **kwargs)


def answer_text(**kwargs: Any) -> StrictText:
    return StrictText(max_length=limits.ANSWER_MAX_LENGTH, **kwargs)


def variants(**kwargs: Any) -> serializers.ListField:
    return serializers.ListField(
        child=answer_text(), max_length=limits.MAX_ACCEPTED_VARIANTS, **kwargs
    )


def clean_variants(items: list[str], correct_answer: str | None) -> list[str]:
    """No duplicates (case-insensitive) and not the correct answer itself."""
    seen: set[str] = set()
    if correct_answer is not None:
        seen.add(correct_answer.casefold())
    result: list[str] = []
    for variant in items:
        key = variant.casefold()
        if key not in seen:
            seen.add(key)
            result.append(variant)
    return result


# ---------- requests ----------


class QuizCreateSerializer(Strict):
    title = title(limits.QUIZ_TITLE_MAX_LENGTH)
    description = long_text(required=False, default=None)
    default_answer_time_sec = answer_time(required=False, default=60)
    similarity_threshold = similarity(required=False, default=85)


class QuizUpdateSerializer(PatchSerializer):
    title = title(limits.QUIZ_TITLE_MAX_LENGTH, required=False)
    description = long_text(required=False)
    default_answer_time_sec = answer_time(required=False)
    similarity_threshold = similarity(required=False)


class RoundCreateSerializer(Strict):
    title = title(limits.ROUND_TITLE_MAX_LENGTH)


class RoundUpdateSerializer(PatchSerializer):
    title = title(limits.ROUND_TITLE_MAX_LENGTH, required=False)


class QuestionCreateSerializer(Strict):
    text = StrictText(max_length=limits.LONG_TEXT_MAX_LENGTH, collapse=False)
    correct_answer = answer_text()
    accepted_variants = variants(required=False, default=list)
    answer_time_sec = answer_time(required=False, allow_null=True, default=None)
    points = points(required=False, default=1)
    explanation = long_text(required=False, default=None)

    def validate(self, attrs: dict[str, Any]) -> dict[str, Any]:
        attrs["accepted_variants"] = clean_variants(
            attrs["accepted_variants"], attrs["correct_answer"]
        )
        return attrs


class QuestionUpdateSerializer(PatchSerializer):
    text = StrictText(max_length=limits.LONG_TEXT_MAX_LENGTH, collapse=False, required=False)
    correct_answer = answer_text(required=False)
    accepted_variants = variants(required=False)
    answer_time_sec = answer_time(required=False, allow_null=True)
    points = points(required=False)
    explanation = long_text(required=False)


class ReorderSerializer(Strict):
    ids = serializers.ListField(child=StrictInt(), min_length=1)

    def validate_ids(self, ids: list[int]) -> list[int]:
        if len(set(ids)) != len(ids):
            raise serializers.ValidationError("Value error, ids must not repeat")
        return ids


# ---------- responses ----------


class QuestionSerializer(serializers.ModelSerializer[Question]):
    round_id = serializers.IntegerField()

    class Meta:
        model = Question
        fields = [
            "id",
            "round_id",
            "position",
            "text",
            "correct_answer",
            "accepted_variants",
            "answer_time_sec",
            "points",
            "explanation",
        ]
        read_only_fields = fields


class RoundSerializer(serializers.ModelSerializer[Round]):
    quiz_id = serializers.IntegerField()
    questions = QuestionSerializer(many=True)

    class Meta:
        model = Round
        fields = ["id", "quiz_id", "position", "title", "questions"]
        read_only_fields = fields


class QuizDetailSerializer(serializers.ModelSerializer[Quiz]):
    rounds = RoundSerializer(many=True)

    class Meta:
        model = Quiz
        fields = [
            "id",
            "title",
            "description",
            "default_answer_time_sec",
            "similarity_threshold",
            "created_at",
            "updated_at",
            "rounds",
        ]
        read_only_fields = fields


class QuizSummarySerializer(serializers.ModelSerializer[Quiz]):
    round_count = serializers.IntegerField()
    question_count = serializers.IntegerField()

    class Meta:
        model = Quiz
        fields = [
            "id",
            "title",
            "description",
            "round_count",
            "question_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields
