"""Redis building blocks and concurrency of the hub (async tests, real Redis and Postgres)."""

import asyncio
import logging
from collections.abc import AsyncIterator

import pytest
from httpx import ASGITransport, AsyncClient
from redis.asyncio import Redis

from common.app_settings import AppSettings as Settings
from games.engine import commands as c
from games.engine.commands import Actor
from games.engine.messages import Audience, Outgoing
from games.engine.state import Phase
from games.models import Answer
from realtime.app import QuizApp, create_app
from realtime.broadcast import decode_batch, encode_batch
from realtime.redis_store import (
    LocalGameLocks,
    LockTimeout,
    RedisGameLocks,
    RedisStateStore,
    RedisTimerClaims,
    StaleStateError,
)
from tests.conftest import TEST_REDIS_URL, orm
from tests.engine.helpers import make_state
from tests.factories import create_game, join, register_host


@pytest.fixture
async def redis(redis_prefix: str) -> AsyncIterator[Redis]:
    client = Redis.from_url(TEST_REDIS_URL, decode_responses=True)
    yield client
    await client.aclose()


# ---------- state store ----------


async def test_store_round_trip(redis: Redis, redis_prefix: str) -> None:
    store = RedisStateStore(redis, redis_prefix)
    state = make_state()

    await store.save(state)

    assert await store.get(state.game_id) == state
    assert await store.get(999) is None
    assert await redis.ttl(f"{redis_prefix}:game:{state.game_id}:state") > 0


async def test_store_refuses_to_overwrite_a_newer_version(redis: Redis, redis_prefix: str) -> None:
    store = RedisStateStore(redis, redis_prefix)
    newer = make_state()
    newer.version = 5
    await store.save(newer)

    older = make_state()
    older.version = 4
    with pytest.raises(StaleStateError):
        await store.save(older)
    same = make_state()
    same.version = 5
    with pytest.raises(StaleStateError):
        await store.save(same)

    stored = await store.get(newer.game_id)
    assert stored is not None and stored.version == 5


# ---------- locks ----------


@pytest.mark.parametrize("kind", ["local", "redis"])
async def test_lock_gives_exclusive_access(kind: str, redis: Redis, redis_prefix: str) -> None:
    locks = LocalGameLocks() if kind == "local" else RedisGameLocks(redis, redis_prefix)
    inside = 0
    max_inside = 0

    async def worker() -> None:
        nonlocal inside, max_inside
        async with locks.acquire(7):
            inside += 1
            max_inside = max(max_inside, inside)
            await asyncio.sleep(0.002)  # give others a chance to sneak in
            inside -= 1

    await asyncio.gather(*(worker() for _ in range(20)))

    assert max_inside == 1


async def test_redis_lock_is_shared_between_instances(redis: Redis, redis_prefix: str) -> None:
    # Two lock objects = two server processes (their local asyncio.Locks are separate).
    instance_a = RedisGameLocks(redis, redis_prefix)
    instance_b = RedisGameLocks(redis, redis_prefix)
    order: list[str] = []

    async def hold(locks: RedisGameLocks, name: str) -> None:
        async with locks.acquire(7):
            order.append(f"{name}+")
            await asyncio.sleep(0.02)
            order.append(f"{name}-")

    await asyncio.gather(hold(instance_a, "A"), hold(instance_b, "B"))

    # Never interleaved: one finishes before the other starts.
    assert order in (["A+", "A-", "B+", "B-"], ["B+", "B-", "A+", "A-"])


async def test_lock_of_a_crashed_process_expires(redis: Redis, redis_prefix: str) -> None:
    # A process took the lock and died without releasing it.
    await redis.set(f"{redis_prefix}:game:7:lock", "dead-process", px=100)
    locks = RedisGameLocks(redis, redis_prefix, acquire_timeout=2)

    async with locks.acquire(7):  # waits ~100 ms for the TTL, then gets it
        assert await redis.get(f"{redis_prefix}:game:7:lock") != "dead-process"


async def test_release_never_deletes_someone_elses_lock(redis: Redis, redis_prefix: str) -> None:
    locks = RedisGameLocks(redis, redis_prefix, ttl_ms=50)
    key = f"{redis_prefix}:game:7:lock"

    async with locks.acquire(7):
        # Our lock was lost (the process froze longer than the TTL, so even the watchdog
        # could not extend it) and another process took it.
        await redis.set(key, "another-process", px=5000)

    assert await redis.get(key) == "another-process"  # our release did not delete it


async def test_watchdog_keeps_the_lock_while_the_owner_is_slow(
    redis: Redis, redis_prefix: str
) -> None:
    """A database call slower than the TTL must not let a second instance in."""
    slow = RedisGameLocks(redis, redis_prefix, ttl_ms=150)
    other = RedisGameLocks(redis, redis_prefix, ttl_ms=150, acquire_timeout=0.4)
    entered = asyncio.Event()

    async def slow_command() -> None:
        async with slow.acquire(7):
            entered.set()
            await asyncio.sleep(0.6)  # 4 TTLs: without the watchdog the lock would expire

    task = asyncio.create_task(slow_command())
    await entered.wait()
    with pytest.raises(LockTimeout):
        async with other.acquire(7):
            pass
    await task


async def test_watchdog_stops_after_release(redis: Redis, redis_prefix: str) -> None:
    locks = RedisGameLocks(redis, redis_prefix, ttl_ms=60)
    key = f"{redis_prefix}:game:7:lock"
    async with locks.acquire(7):
        pass
    await asyncio.sleep(0.1)  # longer than a watchdog round
    assert await redis.get(key) is None  # released and not brought back
    assert not [t for t in asyncio.all_tasks() if "_keep_alive" in repr(t.get_coro())]


async def test_watchdog_gives_up_on_a_lost_lock(
    redis: Redis, redis_prefix: str, caplog: pytest.LogCaptureFixture
) -> None:
    locks = RedisGameLocks(redis, redis_prefix, ttl_ms=60)
    key = f"{redis_prefix}:game:7:lock"
    with caplog.at_level(logging.WARNING, logger="realtime.redis_store"):
        async with locks.acquire(7):
            await redis.set(key, "another-process", px=5000)
            await asyncio.sleep(0.05)  # one watchdog round (every 20 ms)
            assert await redis.pttl(key) > 1000  # it did not extend someone else's lock
    assert any("expired while held" in r.getMessage() for r in caplog.records)


async def test_timer_claim_is_won_once(redis: Redis, redis_prefix: str) -> None:
    claims_a = RedisTimerClaims(redis, redis_prefix)
    claims_b = RedisTimerClaims(redis, redis_prefix)

    results = await asyncio.gather(claims_a.claim(7, 11), claims_b.claim(7, 11))

    assert sorted(results) == [False, True]
    assert await claims_a.claim(7, 12) is True  # another question: a new claim


# ---------- broadcast format ----------


def test_broadcast_batch_round_trip() -> None:
    messages = (
        Outgoing(Audience.everyone(), "question_closed", {"question_id": 1, "reason": "timer"}),
        Outgoing(Audience.team(101), "answer_accepted", {"text": "Франко"}),
    )

    game_id, version, decoded = decode_batch(encode_batch(7, 12, messages))

    assert (game_id, version) == (7, 12)
    assert decoded == messages


# ---------- hub concurrency ----------


@pytest.fixture(params=["memory", "redis"])
async def live_app(request, settings_obj: Settings, transactional_db) -> AsyncIterator[QuizApp]:
    overrides: dict = {"state_store": request.param}
    if request.param == "redis":
        overrides |= {
            "redis_url": TEST_REDIS_URL,
            "redis_prefix": request.getfixturevalue("redis_prefix"),
        }
    app = create_app(settings_obj.model_copy(update=overrides))
    await app.runtime.start()
    yield app
    await app.runtime.stop()


async def test_simultaneous_answers_are_all_kept(live_app: QuizApp) -> None:
    """30 teams press "send" at the same moment, some of them twice.
    Without the game lock, concurrent read-modify-write would lose answers."""
    transport = ASGITransport(app=live_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = await register_host(client, "load@example.com")
        game = await create_game(client, headers)
        teams = [(await join(client, game["code"], f"Команда {i}")).json() for i in range(30)]

    hub = live_app.state.hub
    host_id = (await hub._get_or_load(game["id"])).host_id
    await hub.handle(game["id"], Actor.host(host_id), c.StartGame())
    question_id = (await hub.store.get(game["id"])).current_question.id

    async def answer(team: dict, text: str) -> None:
        await hub.handle(game["id"], Actor.team(team["team_id"]), c.SubmitAnswer(question_id, text))

    # Every team answers; the first five change their answer at the same time.
    await asyncio.gather(
        *(answer(t, f"Відповідь {i}") for i, t in enumerate(teams)),
        *(answer(t, f"Змінена {i}") for i, t in enumerate(teams[:5])),
    )

    state = await hub.store.get(game["id"])
    assert state.phase == Phase.QUESTION_ACTIVE
    assert len(state.answers[question_id]) == 30  # nobody lost
    assert state.version == 1 + 35  # start + 35 applied submissions, none overwritten

    rows = await orm(lambda: list(Answer.objects.filter(game_id=game["id"])))
    assert len(rows) == 30  # one row per team: re-submissions updated their row
    by_team = {row.team_id: row.raw_text for row in rows}
    assert by_team == {tid: a.raw_text for tid, a in state.answers[question_id].items()}


async def test_startup_fails_fast_when_redis_is_down() -> None:
    from channels_redis.pubsub import RedisPubSubChannelLayer

    from realtime.broadcast import ChannelLayerBroadcaster
    from realtime.connections import ConnectionManager

    # Nothing listens on port 1.
    unreachable = RedisPubSubChannelLayer(hosts=["redis://localhost:1/0"])
    broadcaster = ChannelLayerBroadcaster(unreachable, ConnectionManager(), "quiz")

    with pytest.raises(RuntimeError, match="Redis is not reachable"):
        await broadcaster.start()


# ---------- client gone during the snapshot (found in an end-to-end run) ----------


async def test_client_that_leaves_during_snapshot_is_not_kept(live_app: QuizApp) -> None:
    from starlette.websockets import WebSocketDisconnect

    from realtime.connections import Connection
    from realtime.rate_limit import TokenBucket

    class GoneSocket:
        async def send_json(self, _data: dict) -> None:
            raise WebSocketDisconnect(code=1006)

    transport = ASGITransport(app=live_app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        headers = await register_host(client, "gone@example.com")
        game = await create_game(client, headers)

    hub = live_app.state.hub
    connection = Connection(
        sender=GoneSocket().send_json,
        game_id=game["id"],
        actor=Actor.screen(),
        rate_limiter=TokenBucket(5),
    )

    with pytest.raises(WebSocketDisconnect):
        await hub.connect(connection)

    assert hub.connections.connections(game["id"]) == []  # no dead connection left behind


# ---------- the connection pool waits instead of failing (load test, 300 teams) ----------


async def test_a_burst_bigger_than_the_pool_waits_for_connections(redis_prefix: str) -> None:
    """redis-py 8 caps a pool at 100 connections and RAISES "Too many connections" past
    that: 51 of 900 answers failed with internal_error at 300 teams on one instance.
    The hub's client uses a blocking pool: the burst queues for a free connection."""
    from realtime.app import redis_client

    settings = Settings(
        state_store="redis",
        redis_url=TEST_REDIS_URL,
        redis_prefix=redis_prefix,
        redis_max_connections=5,
    )
    client = redis_client(settings)
    try:
        results = await asyncio.gather(*(client.incr(f"{redis_prefix}:burst") for _ in range(200)))
        assert sorted(results) == list(range(1, 201))
        assert client.connection_pool.max_connections == 5
    finally:
        await client.aclose()


def test_the_pool_size_is_a_setting() -> None:
    assert Settings().redis_max_connections == 100
