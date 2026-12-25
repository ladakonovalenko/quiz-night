"""Prints the SQL of the app's key queries and their EXPLAIN (ANALYZE, BUFFERS).

    DATABASE_URL=postgresql://…/quiz_bench python manage.py explain_queries [--only join]

The querysets are the app's own (services, state loader, clean-up task), built the same
way here, so the plans are the plans production runs. Everything runs in a transaction
that is rolled back (EXPLAIN ANALYZE executes the query; the join locks a row).
docs/SQL_GUIDE.md explains the output.
"""

import re
import statistics
from collections.abc import Callable
from typing import Any

from django.core.management.base import BaseCommand, CommandParser
from django.db import connection, transaction
from django.db.models import Count, QuerySet
from django.utils import timezone

from games import tasks
from games.models import Answer, Game, GameStatus, Team
from games.sql import leaderboard_sql


def _execution_ms(plan: str) -> float:
    match = re.search(r"Execution Time: ([0-9.]+) ms", plan)
    return float(match.group(1)) if match else float("nan")


class _Rollback(Exception):
    pass


def _active_code() -> str:
    game = Game.objects.filter(status=GameStatus.IN_PROGRESS).order_by("id").first()
    return game.code if game else "AAAAAA"


def _busy_host() -> int:
    row = Game.objects.values("host_id").annotate(n=Count("id")).order_by("-n", "host_id").first()
    return int(row["host_id"]) if row else 1


def _finished_game() -> int:
    game = Game.objects.filter(status=GameStatus.FINISHED).order_by("-id").first()
    return game.id if game else 1


def queries() -> dict[str, Callable[[], QuerySet[Any] | tuple[str, list[Any]]]]:
    def join_game() -> QuerySet[Any]:
        # games.services.get_active_game_by_code(code, for_update=True)
        return (
            Game.objects.filter(code=_active_code())
            .exclude(status=GameStatus.FINISHED)
            .select_for_update()
            .select_related("quiz")[:1]
        )

    def join_count() -> QuerySet[Any]:
        # games.services.join_game: the 50-teams limit
        game = Game.objects.get(code=_active_code(), status=GameStatus.IN_PROGRESS)
        return Team.objects.filter(game=game)

    def host_history() -> QuerySet[Any]:
        # games.services.list_games (GET /games), host 1 has 300 games
        return Game.objects.filter(host_id=_busy_host()).order_by("-created_at", "-id")[:20]

    def game_answers() -> QuerySet[Any]:
        # realtime.state_loader._load_answers: grouping, scores and the report
        return Answer.objects.filter(game_id=_finished_game()).order_by("id")

    def game_teams() -> QuerySet[Any]:
        # realtime.state_loader._load_teams and the report rows
        return Team.objects.filter(game_id=_finished_game()).order_by("joined_at", "id")

    def stale_games() -> QuerySet[Any]:
        # games.tasks.stale_games (beat / inline clean-up, every hour)
        return tasks.stale_games(timezone.now())

    def leaderboard_raw() -> tuple[str, list[Any]]:
        # games.sql.leaderboard_sql: the window-function version (docs/SQL_GUIDE.md)
        return leaderboard_sql(), [_finished_game()]

    return {
        "join": join_game,
        "join_count": join_count,
        "host_history": host_history,
        "game_answers": game_answers,
        "game_teams": game_teams,
        "stale_games": stale_games,
        "leaderboard_sql": leaderboard_raw,
    }


def explain(name: str, *, prefer_indexes: bool = False) -> tuple[str, str]:
    """(SQL, plan) of one query, executed and rolled back.

    prefer_indexes: SET LOCAL enable_seqscan = off, for tables so small that reading them
    whole is cheaper: the plan then shows whether an index CAN serve the query.
    """
    made = queries()[name]()
    result: dict[str, str] = {}
    try:
        with transaction.atomic():
            if prefer_indexes:
                with connection.cursor() as cursor:
                    cursor.execute("SET LOCAL enable_seqscan = off")
            if isinstance(made, tuple):
                sql, params = made
                with connection.cursor() as cursor:
                    cursor.execute("EXPLAIN (ANALYZE, BUFFERS) " + sql, params)
                    plan = "\n".join(row[0] for row in cursor.fetchall())
                result["sql"] = cursor.mogrify(sql, params) if hasattr(cursor, "mogrify") else sql
            else:
                result["sql"] = str(made.query)
                plan = made.explain(analyze=True, buffers=True)
            result["plan"] = plan
            raise _Rollback
    except _Rollback:
        pass
    sql = result["sql"]
    return (sql.decode() if isinstance(sql, bytes) else str(sql)), result["plan"]


class Command(BaseCommand):
    help = "SQL and EXPLAIN (ANALYZE, BUFFERS) of the key queries."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--only", action="append", choices=sorted(queries()))
        parser.add_argument(
            "--timing",
            type=int,
            metavar="N",
            help="run each query N times; print the median, min and max Execution Time",
        )

    def handle(self, *args: Any, **options: Any) -> None:
        if options["timing"]:
            for name in options["only"] or queries():
                times = sorted(_execution_ms(explain(name)[1]) for _ in range(options["timing"]))
                median = statistics.median(times)
                self.stdout.write(
                    f"{name:16} median {median:8.3f} ms  ({times[0]:.3f}–{times[-1]:.3f}, "
                    f"{len(times)} runs)"
                )
            return
        for name in options["only"] or queries():
            sql, plan = explain(name)
            self.stdout.write(f"\n===== {name}\n-- SQL\n{sql}\n-- PLAN\n{plan}\n")
