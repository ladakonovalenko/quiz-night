"""Quizzes: a quiz has rounds, a round has questions. Positions are 1..n without gaps,
kept in order by the services (reordering, deleting)."""

from django.conf import settings
from django.contrib.postgres.fields import ArrayField
from django.db import models
from django.db.models import Q

from common import limits


class Quiz(models.Model):
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="quizzes"
    )
    title = models.CharField(max_length=limits.QUIZ_TITLE_MAX_LENGTH)
    # NULL, not "": the API returns null for "no description" (parity).
    description = models.TextField(null=True, blank=True)  # noqa: DJ001
    default_answer_time_sec = models.IntegerField(default=60, db_default=60)
    similarity_threshold = models.IntegerField(default=85, db_default=85)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "quizzes"
        verbose_name = "квіз"
        verbose_name_plural = "квізи"
        constraints = [
            models.CheckConstraint(
                condition=Q(similarity_threshold__gte=limits.MIN_SIMILARITY)
                & Q(similarity_threshold__lte=limits.MAX_SIMILARITY),
                name="ck_quizzes_similarity_range",
            ),
            models.CheckConstraint(
                condition=Q(default_answer_time_sec__gte=limits.MIN_ANSWER_TIME_SEC)
                & Q(default_answer_time_sec__lte=limits.MAX_ANSWER_TIME_SEC),
                name="ck_quizzes_answer_time_range",
            ),
        ]

    def __str__(self) -> str:
        return self.title


class Round(models.Model):
    quiz = models.ForeignKey(Quiz, on_delete=models.CASCADE, related_name="rounds")
    position = models.IntegerField()
    title = models.CharField(max_length=limits.ROUND_TITLE_MAX_LENGTH)

    class Meta:
        db_table = "rounds"
        verbose_name = "раунд"
        verbose_name_plural = "раунди"
        ordering = ["position", "id"]

    def __str__(self) -> str:
        return f"{self.position}. {self.title}"


class Question(models.Model):
    round = models.ForeignKey(Round, on_delete=models.CASCADE, related_name="questions")
    position = models.IntegerField()
    text = models.TextField()
    correct_answer = models.CharField(max_length=limits.ANSWER_MAX_LENGTH)
    accepted_variants = ArrayField(
        models.CharField(max_length=limits.ANSWER_MAX_LENGTH), default=list, blank=True
    )
    # NULL means "use the quiz default".
    answer_time_sec = models.IntegerField(null=True, blank=True)
    points = models.IntegerField(default=1, db_default=1)
    explanation = models.TextField(null=True, blank=True)  # noqa: DJ001

    class Meta:
        db_table = "questions"
        verbose_name = "питання"
        verbose_name_plural = "питання"
        ordering = ["position", "id"]
        constraints = [
            models.CheckConstraint(
                condition=Q(points__gte=limits.MIN_POINTS) & Q(points__lte=limits.MAX_POINTS),
                name="ck_questions_points_range",
            ),
            models.CheckConstraint(
                condition=Q(answer_time_sec__isnull=True)
                | (
                    Q(answer_time_sec__gte=limits.MIN_ANSWER_TIME_SEC)
                    & Q(answer_time_sec__lte=limits.MAX_ANSWER_TIME_SEC)
                ),
                name="ck_questions_answer_time_range",
            ),
        ]

    def __str__(self) -> str:
        return self.text[:60]
