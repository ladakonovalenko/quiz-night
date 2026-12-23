"""Django Admin as a quiz editor: a host sees and edits only their own quizzes.

Quiz page: rounds inline (title, position). Round page: questions inline, ordered by
position; change the numbers to reorder. A superuser sees every quiz.
"""

from typing import Any

from django.contrib import admin
from django.db.models import Count, QuerySet
from django.http import HttpRequest

from quizzes.models import Question, Quiz, Round


def _is_superuser(request: HttpRequest) -> bool:
    return bool(getattr(request.user, "is_superuser", False))


def _host_id(request: HttpRequest) -> int:
    return int(request.user.pk or 0)


class OwnedByHost:
    """Limits list, search and object pages to the signed-in host's quizzes."""

    owner_path = "host"

    def get_queryset(self, request: HttpRequest) -> QuerySet[Any]:
        queryset = super().get_queryset(request)  # type: ignore[misc]
        if _is_superuser(request):
            return queryset
        return queryset.filter(**{f"{self.owner_path}_id": _host_id(request)})


class RoundInline(admin.TabularInline):
    model = Round
    fields = ("position", "title")
    extra = 0
    show_change_link = True
    ordering = ("position",)


class QuestionInline(admin.StackedInline):
    model = Question
    fields = (
        ("position", "points", "answer_time_sec"),
        "text",
        "correct_answer",
        "accepted_variants",
        "explanation",
    )
    extra = 0
    ordering = ("position",)


@admin.register(Quiz)
class QuizAdmin(OwnedByHost, admin.ModelAdmin):
    list_display = ("title", "round_count", "question_count", "similarity_threshold", "updated_at")
    list_filter = ("similarity_threshold", "default_answer_time_sec", "created_at")
    search_fields = ("title", "description", "rounds__questions__text")
    readonly_fields = ("created_at", "updated_at")
    inlines = [RoundInline]
    exclude = ("host",)

    def get_queryset(self, request: HttpRequest) -> QuerySet[Any]:
        return (
            super()
            .get_queryset(request)
            .annotate(
                _rounds=Count("rounds", distinct=True),
                _questions=Count("rounds__questions", distinct=True),
            )
        )

    @admin.display(description="rounds", ordering="_rounds")
    def round_count(self, quiz: Any) -> int:
        return quiz._rounds

    @admin.display(description="questions", ordering="_questions")
    def question_count(self, quiz: Any) -> int:
        return quiz._questions

    def save_model(self, request: HttpRequest, obj: Quiz, form: Any, change: bool) -> None:
        if not change:
            obj.host = request.user  # type: ignore[assignment]
        super().save_model(request, obj, form, change)


@admin.register(Round)
class RoundAdmin(OwnedByHost, admin.ModelAdmin):
    owner_path = "quiz__host"
    list_display = ("title", "quiz", "position")
    list_filter = ("quiz",)
    search_fields = ("title", "questions__text")
    ordering = ("quiz", "position")
    inlines = [QuestionInline]

    def formfield_for_foreignkey(self, db_field: Any, request: HttpRequest, **kwargs: Any) -> Any:
        if db_field.name == "quiz" and not _is_superuser(request):
            kwargs["queryset"] = Quiz.objects.filter(host_id=_host_id(request))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)


@admin.register(Question)
class QuestionAdmin(OwnedByHost, admin.ModelAdmin):
    owner_path = "round__quiz__host"
    list_display = ("text", "correct_answer", "points", "round", "position")
    list_filter = ("points", "round__quiz")
    search_fields = ("text", "correct_answer", "accepted_variants")
    ordering = ("round__quiz", "round__position", "position")

    def formfield_for_foreignkey(self, db_field: Any, request: HttpRequest, **kwargs: Any) -> Any:
        if db_field.name == "round" and not _is_superuser(request):
            kwargs["queryset"] = Round.objects.filter(quiz__host_id=_host_id(request))
        return super().formfield_for_foreignkey(db_field, request, **kwargs)
