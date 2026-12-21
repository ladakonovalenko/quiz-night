"""Unit tests for the small realtime building blocks (no network, no database)."""

import logging
from datetime import UTC, datetime

import pytest
from pydantic import ValidationError

from app.engine import commands as c
from app.engine.state import AnswerState
from app.logging_setup import RedactTokensFilter, redact
from app.realtime.persistence import changed_answers
from app.realtime.protocol import Envelope, UnknownMessageType, parse_command
from app.realtime.rate_limit import SlidingWindow, TokenBucket
from tests.engine.helpers import make_state


class FakeMonotonic:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


# ---------- token bucket (WebSocket) ----------


def test_token_bucket_allows_a_burst_then_refuses() -> None:
    clock = FakeMonotonic()
    bucket = TokenBucket(rate=5, monotonic=clock)

    results = [bucket.allow() for _ in range(7)]

    assert results == [True] * 5 + [False] * 2


def test_token_bucket_refills_over_time() -> None:
    clock = FakeMonotonic()
    bucket = TokenBucket(rate=5, monotonic=clock)
    for _ in range(5):
        bucket.allow()

    clock.now += 0.2  # 0.2 s * 5 tokens/s = 1 token
    assert bucket.allow() is True
    assert bucket.allow() is False

    clock.now += 10  # long pause: refills, but never above the capacity
    assert [bucket.allow() for _ in range(6)] == [True] * 5 + [False]


# ---------- sliding window (REST) ----------


def test_sliding_window_counts_per_key() -> None:
    clock = FakeMonotonic()
    window = SlidingWindow(limit=2, window=60, monotonic=clock)

    assert [window.allow("1.1.1.1") for _ in range(3)] == [True, True, False]
    assert window.allow("2.2.2.2") is True  # another IP has its own budget


def test_sliding_window_forgets_old_hits() -> None:
    clock = FakeMonotonic()
    window = SlidingWindow(limit=2, window=60, monotonic=clock)
    window.allow("ip")
    clock.now += 30
    window.allow("ip")

    assert window.allow("ip") is False
    assert window.retry_after("ip") == 31
    clock.now += 31  # the first hit is now older than 60 s
    assert window.allow("ip") is True


# ---------- protocol ----------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ({"type": "host:start_game"}, c.StartGame()),
        ({"type": "host:reveal_answer", "payload": {}}, c.RevealAnswer()),
        (
            {"type": "submit_answer", "payload": {"question_id": 5, "text": "Франко"}},
            c.SubmitAnswer(5, "Франко"),
        ),
        (
            {"type": "host:judge", "payload": {"group_id": "g2", "is_correct": False}},
            c.Judge(is_correct=False, group_id="g2"),
        ),
        (
            {"type": "host:judge", "payload": {"team_ids": [3, 4], "is_correct": True}},
            c.Judge(is_correct=True, team_ids=(3, 4)),
        ),
    ],
)
def test_parse_command(raw: dict, expected: c.Command) -> None:
    assert parse_command(Envelope.model_validate(raw)) == expected


@pytest.mark.parametrize(
    "payload",
    [
        {"is_correct": True},  # no target
        {"is_correct": True, "group_id": "g1", "team_ids": [1]},  # both targets
        {"is_correct": True, "team_ids": []},  # empty list
        {"is_correct": "maybe", "group_id": "g1"},
    ],
)
def test_invalid_judge_payloads(payload: dict) -> None:
    with pytest.raises(ValidationError):
        parse_command(Envelope.model_validate({"type": "host:judge", "payload": payload}))


def test_unknown_type() -> None:
    with pytest.raises(UnknownMessageType):
        parse_command(Envelope.model_validate({"type": "host:delete_everything"}))


# ---------- persistence diff ----------


def test_changed_answers_finds_new_and_modified_only() -> None:
    moment = datetime(2026, 1, 1, tzinfo=UTC)
    old = make_state()
    old.answers = {11: {101: AnswerState(101, 11, "Франко", "франко", moment)}}
    new = make_state()
    new.answers = {
        11: {
            101: AnswerState(
                101, 11, "Франко", "франко", moment, is_correct=True, points_awarded=1
            ),
            102: AnswerState(102, 11, "Шевченко", "шевченко", moment),
        }
    }
    unchanged = make_state()
    unchanged.answers = {11: {101: AnswerState(101, 11, "Франко", "франко", moment)}}

    assert {a.team_id for a in changed_answers(old, new)} == {101, 102}
    assert changed_answers(old, unchanged) == []


# ---------- secrets in logs ----------


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        (
            "GET /ws/games/K7MP4Q?token=eyJhbGci.abc.def HTTP/1.1",
            "GET /ws/games/K7MP4Q?token=*** HTTP/1.1",
        ),
        ("/ws/games/K7MP4Q?team_token=Zx_9-abc", "/ws/games/K7MP4Q?team_token=***"),
        ("/ws/games/A?screen_token=s3cr3t&x=1", "/ws/games/A?screen_token=***&x=1"),
        ("/health", "/health"),
    ],
)
def test_redact(line: str, expected: str) -> None:
    assert redact(line) == expected


def test_log_filter_redacts_access_log_arguments() -> None:
    record = logging.LogRecord(
        "uvicorn.access", logging.INFO, "", 0,
        '%s - "%s %s HTTP/%s" %d',
        ("127.0.0.1:5000", "GET", "/ws/games/A?token=SECRET", "1.1", 101),
        None,
    )  # fmt: skip

    RedactTokensFilter().filter(record)

    assert "SECRET" not in record.getMessage()
    assert "token=***" in record.getMessage()


# ---------- delivery filtered by snapshot version ----------


class RecordingSocket:
    def __init__(self) -> None:
        self.sent: list[dict] = []

    async def send_json(self, data: dict) -> None:
        self.sent.append(data)


def connection(role: str, snapshot_version: int, team_id: int | None = None):
    from app.engine.commands import Actor
    from app.realtime.connections import Connection

    actor = {"host": Actor.host(1), "screen": Actor.screen(), "team": Actor.team(team_id or 0)}[
        role
    ]
    conn = Connection(
        websocket=RecordingSocket(),  # type: ignore[arg-type]
        game_id=7,
        actor=actor,
        rate_limiter=TokenBucket(5),
    )
    conn.snapshot_version = snapshot_version
    return conn


async def test_broadcast_older_than_the_snapshot_is_not_delivered() -> None:
    from app.engine.messages import Audience, Outgoing
    from app.realtime.connections import ConnectionManager

    manager = ConnectionManager()
    old_screen = connection("screen", snapshot_version=4)  # snapshot before version 5
    new_screen = connection("screen", snapshot_version=5)  # snapshot already includes version 5
    manager.add(old_screen)
    manager.add(new_screen)
    joined = (Outgoing(Audience.host_and_screen(), "team_joined", {"team": {"id": 1}}),)

    await manager.deliver(7, joined, version=5)

    assert [m["type"] for m in old_screen.websocket.sent] == ["team_joined"]
    assert new_screen.websocket.sent == []  # would be a duplicate: skipped

    await manager.deliver(7, joined, version=6)  # a newer event reaches everyone
    assert len(new_screen.websocket.sent) == 1


async def test_delivery_respects_audience() -> None:
    from app.engine.messages import Audience, Outgoing
    from app.realtime.connections import ConnectionManager

    manager = ConnectionManager()
    host, screen = connection("host", 0), connection("screen", 0)
    team_a, team_b = connection("team", 0, team_id=101), connection("team", 0, team_id=102)
    for conn in (host, screen, team_a, team_b):
        manager.add(conn)

    await manager.deliver(
        7,
        (
            Outgoing(Audience.host(), "review_ready", {}),
            Outgoing(Audience.team(101), "answer_accepted", {}),
        ),
        version=1,
    )

    assert [m["type"] for m in host.websocket.sent] == ["review_ready"]
    assert [m["type"] for m in team_a.websocket.sent] == ["answer_accepted"]
    assert screen.websocket.sent == [] and team_b.websocket.sent == []


# ---------- connection limits per actor ----------

LIMITS = {"team": 2, "screen": 3, "host": 2}


def limited_manager():
    from app.engine.state import Role
    from app.realtime.connections import ConnectionManager

    return ConnectionManager(limits={Role(role): limit for role, limit in LIMITS.items()})


@pytest.mark.parametrize(("role", "limit"), list(LIMITS.items()))
def test_actor_cannot_open_more_than_its_limit(role: str, limit: int) -> None:
    from app.realtime.connections import TooManyConnections

    manager = limited_manager()
    for _ in range(limit):
        manager.add(connection(role, 0, team_id=101))

    with pytest.raises(TooManyConnections, match=f"max {limit}"):
        manager.add(connection(role, 0, team_id=101))
    assert len(manager.connections(7)) == limit  # the rejected one is not registered


def test_closing_a_connection_frees_its_slot() -> None:
    manager = limited_manager()
    first, second = connection("team", 0, team_id=101), connection("team", 0, team_id=101)
    manager.add(first)
    manager.add(second)

    manager.remove(first)
    manager.add(connection("team", 0, team_id=101))  # the reconnecting phone gets in

    assert len(manager.connections(7)) == 2


def test_limit_is_per_team_not_shared_between_teams() -> None:
    manager = limited_manager()
    for team_id in (101, 101, 102, 102):
        manager.add(connection("team", 0, team_id=team_id))
    assert len(manager.connections(7)) == 4


def test_limit_is_per_game() -> None:
    from app.realtime.connections import TooManyConnections

    manager = limited_manager()
    for _ in range(LIMITS["screen"]):  # game 7 is full
        manager.add(connection("screen", 0))
    with pytest.raises(TooManyConnections):
        manager.add(connection("screen", 0))

    other_game = connection("screen", 0)
    other_game.game_id = 8
    manager.add(other_game)  # a full game 7 does not block game 8
    assert len(manager.connections(8)) == 1


def test_no_limits_means_unlimited() -> None:
    from app.realtime.connections import ConnectionManager

    manager = ConnectionManager()
    for _ in range(10):
        manager.add(connection("team", 0, team_id=101))
    assert len(manager.connections(7)) == 10


def test_app_logs_are_visible_once_and_redacted() -> None:
    from app.logging_setup import configure_app_logging

    for _ in range(3):  # every create_app() calls it
        configure_app_logging()

    logger = logging.getLogger("app")
    ours = [h for h in logger.handlers if getattr(h, "quiz_app_handler", False)]
    assert len(ours) == 1
    assert logger.getEffectiveLevel() == logging.INFO
    assert any(isinstance(f, RedactTokensFilter) for f in ours[0].filters)

    record = logging.LogRecord("app.x", logging.INFO, "", 0, "url %s", ("?token=abc",), None)
    ours[0].filters[0].filter(record)
    assert record.getMessage() == "url ?token=***"


# ---------- publish after a committed change (hardening) ----------


def team_joined_batch():
    from app.engine.messages import Audience, Outgoing

    return (Outgoing(Audience.host_and_screen(), "team_joined", {"team": {"id": 1}}),)


class FlakyRedis:
    """Fails the first `failures` publishes, then works."""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.published: list[str] = []

    async def publish(self, _channel: str, data: str) -> None:
        if self.failures > 0:
            self.failures -= 1
            raise ConnectionError("Redis is unreachable")
        self.published.append(data)


def flaky_broadcaster(failures: int, monkeypatch: pytest.MonkeyPatch):
    from app.realtime import broadcast
    from app.realtime.connections import ConnectionManager

    monkeypatch.setattr(broadcast, "PUBLISH_RETRY_DELAYS", (0, 0, 0))  # no real waiting
    manager = ConnectionManager()
    screen = connection("screen", 0)
    manager.add(screen)
    redis = FlakyRedis(failures)
    return broadcast.RedisBroadcaster(redis, manager), redis, screen  # type: ignore[arg-type]


async def test_publish_retries_a_redis_hiccup(monkeypatch: pytest.MonkeyPatch) -> None:
    broadcaster, redis, screen = flaky_broadcaster(failures=2, monkeypatch=monkeypatch)

    await broadcaster.publish(7, 3, team_joined_batch())

    assert len(redis.published) == 1  # third try went through, once
    assert screen.websocket.sent == []  # delivered by the subscription, not twice


async def test_publish_falls_back_to_local_sockets_when_redis_stays_down(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    broadcaster, redis, screen = flaky_broadcaster(failures=99, monkeypatch=monkeypatch)

    await broadcaster.publish(7, 3, team_joined_batch())

    assert redis.published == []
    assert [m["type"] for m in screen.websocket.sent] == ["team_joined"]  # our own socket got it
    assert any("could not publish" in r.getMessage() for r in caplog.records)


# ---------- client IP behind proxies (audit A-01) ----------


@pytest.mark.parametrize(
    ("header", "hops", "expected"),
    [
        (None, 1, "peer"),  # no header: the socket address
        ("203.0.113.7", 0, "peer"),  # no trusted proxy: the header is ignored
        ("203.0.113.7", 1, "203.0.113.7"),
        ("1.2.3.4, 203.0.113.7", 1, "203.0.113.7"),  # forged left part is ignored
        ("1.2.3.4, 203.0.113.7, 10.1.1.1", 2, "203.0.113.7"),  # two proxies
        (" 203.0.113.7 , ", 1, "203.0.113.7"),  # spaces and an empty entry
        ("203.0.113.7", 2, "peer"),  # fewer entries than proxies: not through them
    ],
)
def test_ip_from_forwarded(header: str | None, hops: int, expected: str) -> None:
    from app.api.rate_limits import ip_from_forwarded

    assert ip_from_forwarded(header, hops, "peer") == expected
