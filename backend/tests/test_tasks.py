"""Celery tasks: the report after a game and the cleanup of stale games.

Tasks run eagerly in tests (CELERY_TASK_ALWAYS_EAGER): .delay() executes at once.
"""

import csv
import io
from datetime import timedelta

import pytest
from django.db import OperationalError
from django.utils import timezone

from accounts.models import Host
from common.security import hash_token
from games import tasks
from games.models import Answer, Game, GameReport, GameStatus, Team
from quizzes.models import Question, Quiz, Round

pytestmark = pytest.mark.django_db(transaction=True)


def finished_game() -> Game:
    host = Host.objects.create_user("t@example.com", "password1", display_name="T")
    quiz = Quiz.objects.create(host=host, title="Вечір")
    round_ = Round.objects.create(quiz=quiz, position=1, title="Р1")
    q1 = Question.objects.create(round=round_, position=1, text="Хто?", correct_answer="Франко")
    Question.objects.create(round=round_, position=2, text="Де?", correct_answer="Київ")
    game = Game.objects.create(
        quiz=quiz,
        host=host,
        code="K7MP4Q",
        screen_token_hash=hash_token("s"),
        status=GameStatus.FINISHED,
        phase="finished",
    )
    cats = Team.objects.create(game=game, name="Котики", name_key="котики", token_hash="a")
    Team.objects.create(game=game, name="Сови", name_key="сови", token_hash="b")
    Answer.objects.create(
        game=game,
        question=q1,
        team=cats,
        raw_text="Франко",
        normalized_text="франко",
        is_correct=True,
        points_awarded=1,
    )
    return game


def rows(content: str) -> list[list[str]]:
    assert content.startswith("\ufeff")  # BOM: Excel reads it as UTF-8
    return list(csv.reader(io.StringIO(content[1:])))


def test_report_lists_teams_by_place_with_their_answers() -> None:
    game = finished_game()
    assert tasks.build_game_report.delay(game.id).get() == "built"
    table = rows(GameReport.objects.get(game=game).content)
    assert table[0] == [
        "place",
        "team",
        "score",
        "Q1 answer",
        "Q1 points",
        "Q2 answer",
        "Q2 points",
    ]
    assert table[1] == ["1", "Котики", "1", "Франко", "1", "", "0"]
    assert table[2] == ["2", "Сови", "0", "", "0", "", "0"]
    assert ["Q1", "Хто?", "Франко"] in table


def test_report_task_is_idempotent() -> None:
    game = finished_game()
    tasks.build_game_report.delay(game.id)
    tasks.build_game_report.delay(game.id)
    assert GameReport.objects.filter(game=game).count() == 1


def test_report_waits_for_the_end_of_the_game() -> None:
    game = finished_game()
    Game.objects.filter(id=game.id).update(status=GameStatus.IN_PROGRESS)
    assert tasks.build_game_report.delay(game.id).get() == "not finished"
    assert not GameReport.objects.exists()


def test_tasks_retry_database_hiccups_with_backoff() -> None:
    for task in (tasks.build_game_report, tasks.finish_stale_games):
        assert OperationalError in task.autoretry_for
        assert task.retry_backoff == 2 and task.retry_jitter is True
        assert task.max_retries == 5


def test_a_broker_outage_does_not_break_the_game(monkeypatch: pytest.MonkeyPatch) -> None:
    def broker_down(*_args: object) -> None:
        raise ConnectionError("Redis is unreachable")

    monkeypatch.setattr(tasks.build_game_report, "delay", broker_down)
    tasks.schedule_report(1)  # outside a transaction: on_commit runs at once
    assert not GameReport.objects.exists()  # nothing built, nothing raised


def test_stale_games_are_finished_and_fresh_ones_kept() -> None:
    game = finished_game()
    host, quiz = game.host, game.quiz
    old = timezone.now() - timedelta(hours=13)

    def make(code: str, status: str, **fields: object) -> Game:
        return Game.objects.create(
            quiz=quiz, host=host, code=code, screen_token_hash="h", status=status, **fields
        )

    old_lobby = make("AAAAAA", GameStatus.LOBBY)
    fresh_lobby = make("BBBBBB", GameStatus.LOBBY)
    abandoned = make(
        "CCCCCC",
        GameStatus.IN_PROGRESS,
        started_at=old,
        question_started_at=old,
        phase="question_active",
        state_version=7,
    )
    playing = make(
        "DDDDDD",
        GameStatus.IN_PROGRESS,
        started_at=old,
        question_started_at=timezone.now(),
        phase="review",
    )
    Game.objects.filter(id=old_lobby.id).update(created_at=old)

    assert tasks.finish_stale_games.delay().get() == 2
    assert tasks.finish_stale_games.delay().get() == 0  # idempotent

    by_code = {g.code: g for g in Game.objects.all()}
    assert by_code["AAAAAA"].status == GameStatus.FINISHED
    assert by_code["CCCCCC"].status == GameStatus.FINISHED
    assert by_code["CCCCCC"].phase == "finished" and by_code["CCCCCC"].state_version == 8
    assert by_code["BBBBBB"].status == GameStatus.LOBBY
    assert by_code["DDDDDD"].status == GameStatus.IN_PROGRESS
    assert GameReport.objects.filter(game=abandoned).exists()  # a started game gets its table
    assert fresh_lobby.id and playing.id


def test_stale_cleanup_drops_the_live_state_in_redis(
    redis_prefix: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    from django.conf import settings as django_settings
    from redis import Redis

    from tests.conftest import TEST_REDIS_URL

    app = django_settings.APP
    monkeypatch.setattr(app, "state_store", "redis")
    monkeypatch.setattr(app, "redis_url", TEST_REDIS_URL)
    monkeypatch.setattr(app, "redis_prefix", redis_prefix)
    game = finished_game()
    Game.objects.filter(id=game.id).update(
        status=GameStatus.LOBBY, created_at=timezone.now() - timedelta(days=1)
    )
    client = Redis.from_url(TEST_REDIS_URL)
    key = f"{redis_prefix}:game:{game.id}:state"
    client.set(key, "x")
    try:
        assert tasks.finish_stale_games.delay().get() == 1
        assert not client.exists(key)
    finally:
        client.close()


def test_report_of_a_quiz_without_questions_lists_the_teams() -> None:
    game = finished_game()
    Answer.objects.filter(game=game).delete()  # answers protect their questions
    Question.objects.filter(round__quiz=game.quiz).delete()
    assert tasks.build_game_report.delay(game.id).get() == "built"
    table = rows(GameReport.objects.get(game=game).content)
    assert table[0] == ["place", "team", "score"]
    assert ["", "Котики", "0"] in table


def test_celery_uses_redis_and_schedules_the_cleanup() -> None:
    from django.conf import settings

    from config.celery import app

    assert settings.APP.redis_url == settings.CELERY_BROKER_URL  # no separate broker by default
    assert app.conf.task_acks_late is True and app.conf.task_time_limit == 120
    entry = app.conf.beat_schedule["finish-stale-games"]
    assert entry["task"] == tasks.finish_stale_games.name and entry["schedule"] == 3600.0


def test_report_cells_cannot_become_spreadsheet_formulas() -> None:
    """CSV/formula injection (audit S-02): a team name or answer starting with = + - @
    would run as a formula when the host opens the file in Excel or Google Sheets."""
    game = finished_game()
    Team.objects.filter(name="Сови").update(name='=HYPERLINK("http://x","win")')
    Answer.objects.filter(game=game).update(raw_text="+SUM(1,2)")
    tasks.build_game_report.delay(game.id)
    table = rows(GameReport.objects.get(game=game).content)
    cells = [cell for row in table for cell in row]
    assert "'=HYPERLINK(\"http://x\",\"win\")" in cells
    assert "'+SUM(1,2)" in cells
    assert not [c for c in cells if c[:1] in ("=", "+", "-", "@", "\t", "\r")]
