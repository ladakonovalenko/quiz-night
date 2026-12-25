"""Prometheus metrics: GET /metrics.

Each server instance has its own numbers; Prometheus scrapes every instance and adds
them up (sum by ...). Counters and histograms are updated where things happen; gauges
(rooms, connections, queue length) are read at scrape time, so they are never stale.

    quiz_ws_connections{role}            open WebSockets on this instance
    quiz_rooms                           games with at least one socket on this instance
    quiz_games{status}                   games in the database (lobby / in_progress)
    quiz_answers_total{result}           answers: accepted / rejected
    quiz_answer_rejections_total{reason,arrived}
                                         rejected answers by reason, and whether the answer
                                         reached this server before or after the deadline
    quiz_game_lock_wait_seconds          time a command waited for its game's lock
    quiz_ws_command_seconds{type}        time to handle a WebSocket command (lock + engine
                                         + Redis + Postgres + broadcast)
    quiz_http_request_seconds{view,method,status}
    quiz_celery_queue_length{queue}      tasks waiting in the Celery queue (Redis)
    quiz_ready{check}                    1/0 per /ready check (database, redis)
"""

import time
from collections.abc import Callable, Iterator
from typing import Any

from django.http import HttpRequest, HttpResponse
from prometheus_client import (
    CONTENT_TYPE_LATEST,
    CollectorRegistry,
    Counter,
    Histogram,
    generate_latest,
)
from prometheus_client.core import GaugeMetricFamily
from prometheus_client.registry import Collector

REGISTRY = CollectorRegistry(auto_describe=True)

ANSWERS = Counter("quiz_answers", "Answers submitted by teams", ["result"], registry=REGISTRY)
ANSWER_REJECTIONS = Counter(
    "quiz_answer_rejections",
    "Rejected answers: the engine's reason, and when the answer reached the server",
    ["reason", "arrived"],  # arrived: before_deadline / after_deadline / unknown
    registry=REGISTRY,
)
GAME_LOCK_WAIT = Histogram(
    "quiz_game_lock_wait_seconds",
    "Time a command waited for its game's lock (commands of one game run one at a time)",
    buckets=(0.001, 0.005, 0.025, 0.1, 0.25, 0.5, 1.0, 2.0, 3.0, 5.0, 10.0),
    registry=REGISTRY,
)
WS_COMMAND_SECONDS = Histogram(
    "quiz_ws_command_seconds",
    "Time to handle one WebSocket command",
    ["type"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.0, 5.0),
    registry=REGISTRY,
)
HTTP_SECONDS = Histogram(
    "quiz_http_request_seconds",
    "Time to answer an HTTP request",
    ["view", "method", "status"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
    registry=REGISTRY,
)


class LiveCollector(Collector):
    """Gauges computed when Prometheus asks. Each source may fail on its own."""

    def __init__(self) -> None:
        self.hub_source: Callable[[], Any] | None = None  # set by the ASGI app at startup

    def describe(self) -> list[GaugeMetricFamily]:
        # Without this, registering would call collect() at import time (DB, Redis).
        return []

    def collect(self) -> Iterator[GaugeMetricFamily]:
        yield from self._connections()
        yield from self._games()
        yield from self._celery_queue()
        yield from self._readiness()

    def _connections(self) -> Iterator[GaugeMetricFamily]:
        hub = self.hub_source() if self.hub_source else None
        if hub is None:
            return
        by_game = hub.connections.snapshot_counts()
        connections = GaugeMetricFamily(
            "quiz_ws_connections", "Open WebSockets on this instance", labels=["role"]
        )
        totals: dict[str, int] = {}
        for roles in by_game.values():
            for role, count in roles.items():
                totals[role] = totals.get(role, 0) + count
        for role in ("host", "team", "screen"):
            connections.add_metric([role], totals.get(role, 0))
        yield connections
        yield GaugeMetricFamily(
            "quiz_rooms", "Games with an open socket on this instance", value=len(by_game)
        )

    def _games(self) -> Iterator[GaugeMetricFamily]:
        from django.db.models import Count

        from games.models import Game, GameStatus

        try:
            rows = (
                Game.objects.exclude(status=GameStatus.FINISHED)
                .values("status")
                .annotate(n=Count("id"))
            )
            counts = {row["status"]: row["n"] for row in rows}
        except Exception:
            return
        games = GaugeMetricFamily(
            "quiz_games", "Unfinished games in the database", labels=["status"]
        )
        for status in (GameStatus.LOBBY, GameStatus.IN_PROGRESS):
            games.add_metric([str(status)], counts.get(status, 0))
        yield games

    def _celery_queue(self) -> Iterator[GaugeMetricFamily]:
        from django.conf import settings

        url = str(getattr(settings, "CELERY_BROKER_URL", "") or "")
        queue = str(getattr(settings, "CELERY_TASK_DEFAULT_QUEUE", "celery"))
        if not url.startswith(("redis://", "rediss://")):
            return
        import redis

        client = redis.Redis.from_url(url, socket_timeout=0.5, socket_connect_timeout=0.5)
        try:
            length = int(client.llen(queue))
        except Exception:
            return
        finally:
            client.close()
        gauge = GaugeMetricFamily(
            "quiz_celery_queue_length", "Tasks waiting in the Celery queue", labels=["queue"]
        )
        gauge.add_metric([queue], length)
        yield gauge

    def _readiness(self) -> Iterator[GaugeMetricFamily]:
        """The same checks as GET /ready, as 1/0 per check (alert: instance not ready)."""
        from django.conf import settings

        from common.readiness import readiness_checks

        checks = readiness_checks(settings.APP)
        gauge = GaugeMetricFamily(
            "quiz_ready",
            "1 if a /ready check passes on this instance",
            labels=["check"],
        )
        for check, result in checks.items():
            gauge.add_metric([check], 1.0 if result == "ok" else 0.0)
        yield gauge


LIVE = LiveCollector()
REGISTRY.register(LIVE)


def render() -> tuple[bytes, str]:
    return generate_latest(REGISTRY), CONTENT_TYPE_LATEST


class HttpMetricsMiddleware:
    """Times every request, labelled by the view's route name (few values) not the path."""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        start = time.perf_counter()
        response = self.get_response(request)
        match = getattr(request, "resolver_match", None)
        view = (match.url_name or match.view_name) if match else "unmatched"
        HTTP_SECONDS.labels(view, request.method or "-", str(response.status_code)).observe(
            time.perf_counter() - start
        )
        return response
