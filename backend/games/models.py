"""Games, teams and answers, plus the live game cursor (see docs/FEATURE_INVENTORY.md G-14)."""

from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from common import limits


class GameStatus(models.TextChoices):
    LOBBY = "lobby"
    IN_PROGRESS = "in_progress"
    FINISHED = "finished"


PHASES = (
    "lobby",
    "question_active",
    "question_closed",
    "review",
    "answer_revealed",
    "leaderboard",
    "finished",
)


class Game(models.Model):
    # PROTECT: a quiz with games cannot be deleted (answers point to its questions).
    quiz = models.ForeignKey("quizzes.Quiz", on_delete=models.PROTECT, related_name="games")
    # No separate index on host_id: ix_games_host_created below starts with it.
    host = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="games", db_index=False
    )
    code = models.CharField(max_length=limits.GAME_CODE_LENGTH)
    screen_token_hash = models.CharField(max_length=64)
    status = models.CharField(
        max_length=16, choices=GameStatus.choices, default=GameStatus.LOBBY, db_default="lobby"
    )
    # NULL, not "": the API returns null for "no venue" (same as the FastAPI version).
    venue_name = models.CharField(max_length=120, null=True, blank=True)  # noqa: DJ001
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    # ---- live game cursor ----
    # Written in the same transaction as the answers on every state change, so a game in
    # progress can be rebuilt from Postgres alone if the state store (Redis) loses it.
    state_version = models.IntegerField(default=0, db_default=0)
    phase = models.CharField(max_length=20, default="lobby", db_default="lobby")
    question_index = models.IntegerField(default=-1, db_default=-1)
    question_started_at = models.DateTimeField(null=True, blank=True)
    question_ends_at = models.DateTimeField(null=True, blank=True)
    # When the current question was closed (host or timer): an answer that reached the
    # server before it still counts if its turn comes later (see the engine's _submit).
    question_closed_at = models.DateTimeField(null=True, blank=True)
    # What the engine froze at game start: {"title", "similarity_threshold", "questions"}.
    quiz_snapshot = models.JSONField(null=True, blank=True)
    groups = models.JSONField(default=list)
    leaderboard = models.JSONField(default=list)
    # {"<team id>": score} at the last leaderboard shown; JSON keys are strings.
    last_shown_scores = models.JSONField(default=dict)

    class Meta:
        db_table = "games"
        verbose_name = "гра"
        verbose_name_plural = "ігри"
        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=GameStatus.values), name="ck_games_status_valid"
            ),
            models.CheckConstraint(condition=Q(phase__in=PHASES), name="ck_games_phase_valid"),
            # A code is unique only among games that are not finished: codes are reused.
            models.UniqueConstraint(
                fields=["code"],
                condition=~Q(status=GameStatus.FINISHED),
                name="uq_games_active_code",
            ),
        ]
        # Every WebSocket connection looks a game up by code, finished games included,
        # so the partial unique index above cannot serve it.
        indexes = [
            models.Index(fields=["code"], name="ix_games_code"),
            # The host's games, newest first (GET /games): read in order, no sort step.
            models.Index(fields=["host", "-created_at", "-id"], name="ix_games_host_created"),
        ]

    def __str__(self) -> str:
        return f"{self.code} ({self.status})"


class Team(models.Model):
    # No separate index on game_id: uq_teams_game_id_name_key starts with it.
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="teams", db_index=False)
    name = models.CharField(max_length=limits.TEAM_NAME_MAX_LENGTH)
    # normalize.team_name_key(name); NFKC may make it longer than the name itself.
    name_key = models.CharField(max_length=200)
    # sha256 of the team token; unique so a token maps to exactly one team.
    token_hash = models.CharField(max_length=64, unique=True)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "teams"
        verbose_name = "команда"
        verbose_name_plural = "команди"
        constraints = [
            # "Котики", "котики" and "Kотики" (Latin K) are one name inside a game.
            models.UniqueConstraint(fields=["game", "name_key"], name="uq_teams_game_id_name_key")
        ]

    def __str__(self) -> str:
        return self.name


class Answer(models.Model):
    # No separate index on game_id: the unique constraint below starts with it.
    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="answers", db_index=False)
    # PROTECT: a question that has answers cannot be deleted.
    question = models.ForeignKey(
        "quizzes.Question", on_delete=models.PROTECT, related_name="answers"
    )
    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="answers")
    raw_text = models.CharField(max_length=limits.ANSWER_MAX_LENGTH)
    normalized_text = models.CharField(max_length=limits.ANSWER_MAX_LENGTH)
    # Set by the game engine's clock (not auto_now_add, which would overwrite it).
    submitted_at = models.DateTimeField(default=timezone.now)
    is_correct = models.BooleanField(null=True, blank=True)
    points_awarded = models.IntegerField(default=0, db_default=0)
    judged_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "answers"
        verbose_name = "відповідь"
        verbose_name_plural = "відповіді"
        constraints = [
            # A re-submitted answer updates this row instead of creating a new one.
            models.UniqueConstraint(
                fields=["game", "question", "team"], name="uq_answers_game_question_team"
            )
        ]
        indexes = [
            # The last answer of one game (clean-up of stale games): one index probe
            # instead of reading every answer of every game (docs/SQL_GUIDE.md).
            models.Index(fields=["game", "-submitted_at"], name="ix_answers_game_submitted"),
        ]

    def __str__(self) -> str:
        return self.raw_text


class GameReport(models.Model):
    """A results table built by a background task when the game ends (games.tasks)."""

    class Format(models.TextChoices):
        CSV = "csv"

    game = models.ForeignKey(Game, on_delete=models.CASCADE, related_name="reports")
    format = models.CharField(max_length=8, choices=Format.choices, default=Format.CSV)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "game_reports"
        verbose_name = "звіт"
        verbose_name_plural = "звіти"
        constraints = [
            # One report per game and format: running the task twice updates it.
            models.UniqueConstraint(fields=["game", "format"], name="uq_game_reports_game_format")
        ]

    def __str__(self) -> str:
        return f"{self.game.code}.{self.format}"
