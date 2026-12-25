"""Logs with request_id / game_code, Sentry only with a DSN, /ready and /metrics."""

import io
import json
import logging
from typing import Any

import pytest
from httpx import AsyncClient

from common import observability
from common.app_settings import AppSettings
from common.metrics import ANSWERS, LIVE, REGISTRY
from common.observability import (
    ContextFilter,
    JsonFormatter,
    RequestIdMiddleware,
    game_code_var,
    logging_config,
    new_request_id,
    request_id_var,
)
from tests.conftest import orm

# ---------- logs ----------


def capture(formatter: logging.Formatter) -> tuple[logging.Logger, io.StringIO]:
    stream = io.StringIO()
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    handler.addFilter(ContextFilter(instance="web1"))
    logger = logging.getLogger(f"test.obs.{id(stream)}")
    logger.handlers = [handler]
    logger.propagate = False
    logger.setLevel(logging.INFO)
    return logger, stream


def test_json_lines_carry_request_and_game_and_hide_tokens() -> None:
    logger, stream = capture(JsonFormatter())
    id_token = request_id_var.set("req-12345678")
    code_token = game_code_var.set("K7MP4Q")
    try:
        logger.warning("refused /ws/games/K7MP4Q?team_token=%s", "secret-value")
    finally:
        request_id_var.reset(id_token)
        game_code_var.reset(code_token)
    line = json.loads(stream.getvalue())
    assert line["level"] == "WARNING"
    assert (line["request_id"], line["game_code"], line["instance"]) == (
        "req-12345678",
        "K7MP4Q",
        "web1",
    )
    assert line["message"] == "refused /ws/games/K7MP4Q?team_token=***"
    assert "secret-value" not in stream.getvalue()


def test_json_lines_include_the_exception() -> None:
    logger, stream = capture(JsonFormatter())
    try:
        raise RuntimeError("boom")
    except RuntimeError:
        logger.exception("failed")
    line = json.loads(stream.getvalue())
    assert "RuntimeError: boom" in line["exception"]
    assert line["request_id"] == "-"  # outside a request


def test_logging_config_formats() -> None:
    text = logging_config(AppSettings(_env_file=None, log_format="text"))  # type: ignore[call-arg]
    as_json = logging_config(AppSettings(_env_file=None, log_format="json"))  # type: ignore[call-arg]
    assert "%(request_id)s" in text["formatters"]["main"]["format"]
    assert as_json["formatters"]["main"] == {"()": JsonFormatter}
    assert as_json["loggers"]["uvicorn.error"]["handlers"] == ["console"]  # uvicorn too
    assert as_json["loggers"]["uvicorn.access"]["level"] == "WARNING"  # replaced by ours


@pytest.mark.parametrize(
    ("incoming", "kept"),
    [
        ("a1b2c3d4-e5f6", True),
        ("short", False),
        ("has space in it", False),
        ('quote"injection', False),
        ("x" * 65, False),
        (None, False),
    ],
)
def test_incoming_request_ids_are_kept_only_when_harmless(incoming: str | None, kept: bool) -> None:
    result = new_request_id(incoming)
    assert (result == incoming) is kept
    assert 8 <= len(result) <= 64


async def test_access_line_has_the_request_id_and_no_tokens(
    client: AsyncClient, caplog: pytest.LogCaptureFixture
) -> None:
    with caplog.at_level(logging.INFO, logger="quiz.access"):
        response = await client.get(
            "/join/k7mp4q?token=secret", headers={"X-Request-ID": "trace-12345678"}
        )
    (record,) = [r for r in caplog.records if r.name == "quiz.access"]
    assert record.getMessage().startswith(f"GET /join/k7mp4q?token=*** {response.status_code} ")
    assert "secret" not in record.getMessage()


async def test_every_response_has_a_request_id(client: AsyncClient) -> None:
    fresh = await client.get("/health")
    passed = await client.get("/health", headers={"X-Request-ID": "trace-from-proxy-1"})
    assert len(fresh.headers["x-request-id"]) == 32
    assert passed.headers["x-request-id"] == "trace-from-proxy-1"


def test_the_game_code_of_a_join_url_is_noted() -> None:
    middleware = RequestIdMiddleware(lambda _request: None)  # type: ignore[arg-type,return-value]
    token = game_code_var.set("-")
    try:
        middleware.process_view(None, None, (), {"code": "k7mp4q"})  # type: ignore[arg-type]
        assert game_code_var.get() == "K7MP4Q"
    finally:
        game_code_var.reset(token)


# ---------- Sentry ----------


def test_sentry_stays_off_without_a_dsn(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentry_sdk

    calls: list[Any] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
    assert observability.init_sentry(AppSettings(_env_file=None), "1.0") is False  # type: ignore[call-arg]
    assert calls == []


def test_sentry_starts_with_a_dsn_and_masks_tokens(monkeypatch: pytest.MonkeyPatch) -> None:
    import sentry_sdk

    calls: list[dict[str, Any]] = []
    monkeypatch.setattr(sentry_sdk, "init", lambda **kw: calls.append(kw))
    app = AppSettings(_env_file=None, sentry_dsn="https://key@sentry.example/1")  # type: ignore[call-arg]
    assert observability.init_sentry(app, "1.0") is True
    options = calls[0]
    assert not options.get("send_default_pii") and options["release"] == "1.0"
    event = {"request": {"url": "https://x/ws/games/A?token=abc", "query_string": "token=abc"}}
    scrubbed = options["before_send"](event, None)
    assert scrubbed["request"] == {
        "url": "https://x/ws/games/A?token=***",
        "query_string": "token=***",
    }


# ---------- /ready ----------


async def test_ready_checks_the_database(client: AsyncClient) -> None:
    response = await client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready", "checks": {"database": "ok"}}


async def test_not_ready_without_the_database(
    client: AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from common import readiness

    monkeypatch.setattr(readiness, "_check_database", lambda: "error")
    response = await client.get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"


def test_redis_check() -> None:
    from common.readiness import _check_redis
    from tests.conftest import TEST_REDIS_URL

    assert _check_redis("redis://127.0.0.1:1/0") == "error"  # nothing listens on port 1
    if not TEST_REDIS_URL:
        pytest.skip("no test Redis")
    assert _check_redis(TEST_REDIS_URL) == "ok"


# ---------- /metrics ----------


def sample(name: str, labels: dict[str, str]) -> float:
    value = REGISTRY.get_sample_value(name, labels)
    return value or 0.0


async def test_metrics_are_in_the_prometheus_format(client: AsyncClient) -> None:
    await client.get("/health")
    response = await client.get("/metrics")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/plain")
    body = response.text
    for name in ("quiz_answers_total", "quiz_ws_command_seconds", "quiz_games{status="):
        assert name in body
    assert 'quiz_http_request_seconds_count{method="GET",status="200",view="health"}' in body


async def test_metrics_can_require_a_token(client: AsyncClient, settings_obj: AppSettings) -> None:
    settings_obj.metrics_token = "scrape-token-1234"
    try:
        assert (await client.get("/metrics")).status_code == 401
        wrong = await client.get("/metrics", headers={"Authorization": "Bearer nope"})
        right = await client.get("/metrics", headers={"Authorization": "Bearer scrape-token-1234"})
    finally:
        settings_obj.metrics_token = ""
    assert wrong.status_code == 401
    assert right.status_code == 200


async def test_metrics_count_unfinished_games(client: AsyncClient, host_headers: dict) -> None:
    from tests.factories import create_game

    await create_game(client, host_headers)
    # The collector queries the ORM: read it from a thread, as /metrics does.
    assert await orm(lambda: sample("quiz_games", {"status": "lobby"})) == 1


def test_live_collector_without_a_hub_or_broker(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.conf import settings

    monkeypatch.setattr(LIVE, "hub_source", None)
    monkeypatch.setattr(settings, "CELERY_BROKER_URL", "memory://")
    names = {family.name for family in LIVE._connections()} | {
        family.name for family in LIVE._celery_queue()
    }
    assert names == set()


def test_celery_queue_length_is_read_from_redis(monkeypatch: pytest.MonkeyPatch) -> None:
    from django.conf import settings
    from redis import Redis

    from tests.conftest import TEST_REDIS_URL

    if not TEST_REDIS_URL:
        pytest.skip("no test Redis")
    queue = "quiz-test-metrics-queue"
    monkeypatch.setattr(settings, "CELERY_BROKER_URL", TEST_REDIS_URL)
    monkeypatch.setattr(settings, "CELERY_TASK_DEFAULT_QUEUE", queue)
    client = Redis.from_url(TEST_REDIS_URL)
    client.delete(queue)
    client.rpush(queue, "a", "b")
    try:
        (family,) = list(LIVE._celery_queue())
        assert family.samples[0].value == 2
    finally:
        client.delete(queue)
        client.close()


def test_answers_counter_exists_with_both_results() -> None:
    before = sample("quiz_answers_total", {"result": "accepted"})
    ANSWERS.labels("accepted").inc()
    assert sample("quiz_answers_total", {"result": "accepted"}) == before + 1


async def test_metrics_without_a_token_only_answer_the_private_network(
    app: object, settings_obj: AppSettings
) -> None:
    """With no METRICS_TOKEN, /metrics answers only a scraper inside the private network
    that talks to the instance directly: not through a proxy (X-Forwarded-For) and not
    from a public address (audit S-05: on Render there is no nginx to hide it)."""
    from httpx import ASGITransport

    async def get(peer: str, headers: dict[str, str] | None = None) -> int:
        transport = ASGITransport(app=app, client=(peer, 5000))  # type: ignore[arg-type]
        async with AsyncClient(transport=transport, base_url="http://t") as c:
            return (await c.get("/metrics", headers=headers)).status_code

    assert await get("127.0.0.1") == 200
    assert await get("10.0.3.7") == 200  # e.g. Prometheus in the same Docker network
    assert await get("172.18.0.5", {"X-Forwarded-For": "203.0.113.9"}) == 404  # via a proxy
    assert await get("203.0.113.9") == 404  # a public (documentation) address
    assert await get("8.8.8.8") == 404
    settings_obj.metrics_token = "scrape-token-1234"
    try:  # with a token, the token decides, from anywhere
        assert await get("203.0.113.9", {"Authorization": "Bearer scrape-token-1234"}) == 200
    finally:
        settings_obj.metrics_token = ""


@pytest.mark.django_db
def test_readiness_is_a_metric_too(monkeypatch: pytest.MonkeyPatch) -> None:
    """quiz_ready{check} = 1/0: the alert "instance not ready" without a blackbox exporter."""
    from common import readiness

    families = {family.name: family for family in LIVE._readiness()}
    ready = {s.labels["check"]: s.value for s in families["quiz_ready"].samples}
    assert ready == {"database": 1.0, **({"redis": 1.0} if "redis" in ready else {})}

    monkeypatch.setattr(readiness, "_check_database", lambda: "error")
    (family,) = list(LIVE._readiness())
    assert {s.labels["check"]: s.value for s in family.samples}["database"] == 0.0


async def test_metrics_page_lists_readiness(client: AsyncClient) -> None:
    body = (await client.get("/metrics")).text
    assert 'quiz_ready{check="database"} 1.0' in body
