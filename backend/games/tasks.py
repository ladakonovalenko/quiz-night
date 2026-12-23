"""Background tasks (Celery).

Both tasks are idempotent: running one twice (a retry, a redelivery after a worker
crash with acks_late) gives the same result as running it once.
"""

import logging
from datetime import timedelta

from celery import shared_task
from django.conf import settings
from django.db import OperationalError, transaction
from django.db.models import Max, Q
from django.db.models.functions import Coalesce
from django.utils import timezone

from games.models import Game, GameReport, GameStatus
from games.reports import game_csv

logger = logging.getLogger(__name__)

# Database hiccups are retried: 2 s, 4 s, 8 s ... up to 5 times, with jitter.
RETRY = {
    "autoretry_for": (OperationalError,),
    "retry_backoff": 2,
    "retry_backoff_max": 60,
    "retry_jitter": True,
    "max_retries": 5,
}


@shared_task(name="games.tasks.build_game_report", **RETRY)
def build_game_report(game_id: int) -> str:
    """Builds (or rebuilds) the CSV report of a finished game."""
    game = Game.objects.get(id=game_id)
    if game.status != GameStatus.FINISHED:
        return "not finished"  # nothing to report yet; the finish will trigger it again
    GameReport.objects.update_or_create(
        game=game, format=GameReport.Format.CSV, defaults={"content": game_csv(game)}
    )
    logger.info("Report of game %s is ready", game.code)
    return "built"


def schedule_report(game_id: int) -> None:
    """The report after the current transaction commits; never breaks the game.

    BACKGROUND_TASKS=celery: queued for the worker. inline (no worker): built here.
    """
    if settings.APP.background_tasks == "inline":

        def build_here() -> None:
            try:
                build_game_report.apply(args=[game_id])
            except Exception:  # the host can still download it: built on demand
                logger.warning("Could not build the report of game %s", game_id, exc_info=True)

        transaction.on_commit(build_here)
        return

    def enqueue() -> None:
        try:
            build_game_report.delay(game_id)
        except Exception:  # broker down: the host can still download it (built on demand)
            logger.warning("Could not queue the report of game %s", game_id, exc_info=True)

    transaction.on_commit(enqueue)


@shared_task(name="games.tasks.finish_stale_games", **RETRY)
def finish_stale_games() -> int:
    """Finishes games abandoned in the lobby or in the middle (Celery beat, hourly).

    A lobby older than STALE_LOBBY_HOURS, or a started game whose last question or
    answer is older than STALE_GAME_HOURS, gets status and phase "finished". The version
    goes up, so a server that still holds the old live state cannot write over it, and
    the live state in Redis is dropped. Returns how many games were finished.
    """
    app = settings.APP
    now = timezone.now()
    lobby_before = now - timedelta(hours=app.stale_lobby_hours)
    game_before = now - timedelta(hours=app.stale_game_hours)
    stale = (
        Game.objects.exclude(status=GameStatus.FINISHED)
        .annotate(
            last_activity=Coalesce(
                Max("answers__submitted_at"), "question_started_at", "started_at", "created_at"
            )
        )
        .filter(
            Q(status=GameStatus.LOBBY, created_at__lt=lobby_before)
            | Q(status=GameStatus.IN_PROGRESS, last_activity__lt=game_before)
        )
    )
    finished = 0
    for game in stale:
        with transaction.atomic():
            updated = Game.objects.filter(id=game.id, state_version=game.state_version).update(
                status=GameStatus.FINISHED,
                phase="finished",
                finished_at=now,
                question_ends_at=None,
                state_version=game.state_version + 1,
            )
        if updated:
            finished += 1
            _drop_live_state(game.id)
            if game.status == GameStatus.IN_PROGRESS:
                schedule_report(game.id)
    if finished:
        logger.info("Finished %s stale game(s)", finished)
    return finished


def _drop_live_state(game_id: int) -> None:
    app = settings.APP
    if app.state_store != "redis":
        return  # memory store: lives in the server process, gone with it
    import redis

    client = redis.Redis.from_url(app.redis_url)
    try:
        client.delete(f"{app.redis_prefix}:game:{game_id}:state")
    finally:
        client.close()
