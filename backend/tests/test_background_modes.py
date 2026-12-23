"""BACKGROUND_TASKS: "celery" (a worker and beat) or "inline" (no worker, e.g. Render free).

celery: the report is queued for the worker; beat runs the clean-up; the web process
        starts no background loop.
inline: the report is built in the web process right after the commit; the clean-up runs
        periodically inside the web process, once per interval across all instances
        (a Redis lock), and never stops the loop when one run fails.
"""

import asyncio
from datetime import timedelta
from typing import Any

import pytest
from django.conf import settings as django_settings
from django.db import transaction
from django.utils import timezone

from common.app_settings import AppSettings
from games import background, tasks
from games.models import Game, GameReport, GameStatus
from realtime.app import create_app
from tests.test_tasks import finished_game

pytestmark = pytest.mark.django_db(transaction=True)


def never_queue(*_args: object) -> None:
    raise AssertionError("inline mode must not use the broker")


# ---------- the report after a game ----------


def test_inline_builds_the_report_after_the_commit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(django_settings.APP, "background_tasks", "inline")
    monkeypatch.setattr(tasks.build_game_report, "delay", never_queue)
    game = finished_game()
    with transaction.atomic():
        tasks.schedule_report(game.id)
        assert not GameReport.objects.exists()  # not before the commit
    assert GameReport.objects.filter(game=game).count() == 1


def test_inline_report_failure_does_not_break_the_game(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(django_settings.APP, "background_tasks", "inline")

    def broken(*_args: object, **_kwargs: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(tasks.build_game_report, "apply", broken)
    tasks.schedule_report(finished_game().id)  # outside a transaction: runs at once
    assert not GameReport.objects.exists()  # nothing built, nothing raised


def test_celery_mode_queues_the_report(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(django_settings.APP, "background_tasks", "celery")
    queued: list[int] = []
    monkeypatch.setattr(tasks.build_game_report, "delay", lambda game_id: queued.append(game_id))
    game = finished_game()
    tasks.schedule_report(game.id)
    assert queued == [game.id]
    assert not GameReport.objects.exists()  # the worker builds it, not this process


# ---------- the clean-up of stale games ----------


def stale_lobby() -> Game:
    game = finished_game()
    lobby = Game.objects.create(
        quiz=game.quiz, host=game.host, code="AAAAAA", screen_token_hash="h", status="lobby"
    )
    Game.objects.filter(id=lobby.id).update(created_at=timezone.now() - timedelta(hours=13))
    return lobby


def inline_settings(**extra: Any) -> AppSettings:
    return AppSettings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        background_tasks="inline",
        **extra,
    )


async def test_one_cleanup_run_finishes_stale_games() -> None:
    lobby = await asyncio.to_thread(stale_lobby)
    cleanup = background.InlineCleanup(inline_settings(state_store="memory"))
    assert await cleanup.run_once() == 1
    status = await asyncio.to_thread(lambda: Game.objects.get(id=lobby.id).status)
    assert status == GameStatus.FINISHED


async def test_two_instances_clean_up_once_per_interval() -> None:
    """With Redis, only the instance that takes the lock runs; the other one skips."""
    await asyncio.to_thread(stale_lobby)
    settings = inline_settings(state_store="redis", redis_prefix=f"test-{id(object())}")
    first, second = background.InlineCleanup(settings), background.InlineCleanup(settings)
    try:
        assert await first.run_once() == 1
        assert await second.run_once() is None  # the lock is held for this interval
    finally:
        await first.release_for_tests()
        await first.stop()
        await second.stop()


async def test_the_loop_keeps_running_after_a_failed_run(monkeypatch: pytest.MonkeyPatch) -> None:
    runs: list[str] = []

    async def flaky(self: background.InlineCleanup) -> int:
        runs.append("run")
        if len(runs) == 1:
            raise RuntimeError("database hiccup")
        return 0

    monkeypatch.setattr(background.InlineCleanup, "run_once", flaky)
    cleanup = background.InlineCleanup(
        inline_settings(state_store="memory", cleanup_interval_seconds=60),
        sleep=lambda _seconds: asyncio.sleep(0),
    )
    await cleanup.start()
    for _ in range(50):
        if len(runs) >= 3:
            break
        await asyncio.sleep(0.01)
    await cleanup.stop()
    assert len(runs) >= 3  # the failure was logged, the next intervals still ran


# ---------- which mode starts what ----------


def test_only_inline_mode_starts_a_cleanup_loop_in_the_web_process() -> None:
    def loops(mode: str) -> list[Any]:
        app = create_app(
            AppSettings(_env_file=None, app_env="test", background_tasks=mode)  # type: ignore[call-arg]
        )
        return [s for s in app.runtime.managed if isinstance(s, background.InlineCleanup)]

    assert len(loops("inline")) == 1
    assert loops("celery") == []


def test_the_default_is_celery() -> None:
    settings = AppSettings(_env_file=None)  # type: ignore[call-arg]
    assert settings.background_tasks == "celery"
    assert settings.cleanup_interval_seconds == 3600
