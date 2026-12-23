"""Quiz editor logic, always scoped to the owner.

Ownership rule: an item of another host is "not found" (404), not "forbidden" (403),
so nobody can probe which ids exist. Positions stay 1..n without gaps.
"""

from collections.abc import Sequence
from typing import Any

from django.db import transaction
from django.db.models import Count, Prefetch, QuerySet
from django.utils import timezone

from accounts.models import Host
from common.errors import conflict, not_found, unprocessable
from games.models import Answer, Game
from quizzes.models import Question, Quiz, Round
from quizzes.serializers import clean_variants


def _with_content(queryset: QuerySet[Quiz]) -> QuerySet[Quiz]:
    return queryset.prefetch_related(
        Prefetch("rounds", queryset=Round.objects.order_by("position", "id")),
        Prefetch("rounds__questions", queryset=Question.objects.order_by("position", "id")),
    )


def get_owned_quiz(host: Host, quiz_id: int) -> Quiz:
    quiz = _with_content(Quiz.objects.filter(id=quiz_id, host=host)).first()
    if quiz is None:
        raise not_found("quiz_not_found", "Quiz not found")
    return quiz


def get_owned_round(host: Host, round_id: int) -> Round:
    round_ = (
        Round.objects.filter(id=round_id, quiz__host=host)
        .prefetch_related(
            Prefetch("questions", queryset=Question.objects.order_by("position", "id"))
        )
        .first()
    )
    if round_ is None:
        raise not_found("round_not_found", "Round not found")
    return round_


def get_owned_question(host: Host, question_id: int) -> Question:
    question = Question.objects.filter(id=question_id, round__quiz__host=host).first()
    if question is None:
        raise not_found("question_not_found", "Question not found")
    return question


def _touch_quiz(quiz_id: int) -> None:
    """Bumps quizzes.updated_at when a round or question inside it changes."""
    Quiz.objects.filter(id=quiz_id).update(updated_at=timezone.now())


def renumber(items: Sequence[Any]) -> None:
    for index, item in enumerate(items, start=1):
        if item.position != index:
            item.position = index
            item.save(update_fields=["position"])


def apply_order(items: Sequence[Any], ordered_ids: list[int]) -> None:
    """Reorders by a full list of ids; anything else is ambiguous (422 invalid_order)."""
    by_id = {item.id: item for item in items}
    if set(ordered_ids) != set(by_id):
        raise unprocessable("invalid_order", "ids must list every item exactly once")
    renumber([by_id[item_id] for item_id in ordered_ids])


# ---------- quizzes ----------


def list_quizzes(host: Host) -> QuerySet[Quiz]:
    return (
        Quiz.objects.filter(host=host)
        .annotate(
            round_count=Count("rounds", distinct=True),
            question_count=Count("rounds__questions", distinct=True),
        )
        .order_by("-updated_at", "-id")
    )


def create_quiz(host: Host, data: dict[str, Any]) -> Quiz:
    quiz = Quiz.objects.create(host=host, **data)
    return get_owned_quiz(host, quiz.id)


def update_quiz(host: Host, quiz_id: int, data: dict[str, Any]) -> Quiz:
    quiz = get_owned_quiz(host, quiz_id)
    for field, value in data.items():
        setattr(quiz, field, value)
    quiz.save()
    return get_owned_quiz(host, quiz_id)


def delete_quiz(host: Host, quiz_id: int) -> None:
    quiz = get_owned_quiz(host, quiz_id)
    if Game.objects.filter(quiz=quiz).exists():
        raise conflict("quiz_has_games", "This quiz was used in a game and cannot be deleted")
    quiz.delete()


# ---------- rounds ----------


@transaction.atomic
def create_round(host: Host, quiz_id: int, title: str) -> Round:
    quiz = get_owned_quiz(host, quiz_id)
    round_ = Round.objects.create(quiz=quiz, title=title, position=len(quiz.rounds.all()) + 1)
    _touch_quiz(quiz.id)
    return get_owned_round(host, round_.id)


@transaction.atomic
def update_round(host: Host, round_id: int, data: dict[str, Any]) -> Round:
    round_ = get_owned_round(host, round_id)
    for field, value in data.items():
        setattr(round_, field, value)
    round_.save()
    _touch_quiz(round_.quiz_id)
    return round_


@transaction.atomic
def delete_round(host: Host, round_id: int) -> None:
    round_ = get_owned_round(host, round_id)
    if Answer.objects.filter(question__round=round_).exists():
        raise conflict("round_has_answers", "Teams already answered questions in this round")
    quiz = get_owned_quiz(host, round_.quiz_id)
    round_.delete()
    renumber([r for r in quiz.rounds.all() if r.id != round_id])
    _touch_quiz(quiz.id)


@transaction.atomic
def reorder_rounds(host: Host, quiz_id: int, ids: list[int]) -> Quiz:
    quiz = get_owned_quiz(host, quiz_id)
    apply_order(list(quiz.rounds.all()), ids)
    _touch_quiz(quiz.id)
    return get_owned_quiz(host, quiz_id)


# ---------- questions ----------


@transaction.atomic
def create_question(host: Host, round_id: int, data: dict[str, Any]) -> Question:
    round_ = get_owned_round(host, round_id)
    question = Question.objects.create(
        round=round_, position=len(round_.questions.all()) + 1, **data
    )
    _touch_quiz(round_.quiz_id)
    return question


@transaction.atomic
def update_question(host: Host, question_id: int, data: dict[str, Any]) -> Question:
    question = get_owned_question(host, question_id)
    for field, value in data.items():
        setattr(question, field, value)
    question.accepted_variants = clean_variants(question.accepted_variants, question.correct_answer)
    question.save()
    _touch_quiz(question.round.quiz_id)
    return question


@transaction.atomic
def delete_question(host: Host, question_id: int) -> None:
    question = get_owned_question(host, question_id)
    if Answer.objects.filter(question=question).exists():
        raise conflict("question_has_answers", "Teams already answered this question")
    round_ = get_owned_round(host, question.round_id)
    question.delete()
    renumber([q for q in round_.questions.all() if q.id != question_id])
    _touch_quiz(round_.quiz_id)


@transaction.atomic
def reorder_questions(host: Host, round_id: int, ids: list[int]) -> Round:
    round_ = get_owned_round(host, round_id)
    apply_order(list(round_.questions.all()), ids)
    _touch_quiz(round_.quiz_id)
    return get_owned_round(host, round_id)
