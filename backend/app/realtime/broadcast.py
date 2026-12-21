"""Getting engine messages to every connection of a game, on every server instance.

LocalBroadcaster  - one process: hand messages straight to the ConnectionManager.
RedisBroadcaster  - many processes: publish to a Redis channel; every instance
                    (including the sender) is subscribed and delivers to its own sockets.
"""

import asyncio
import contextlib
import json
import logging
from typing import Any, Protocol

from redis.asyncio import Redis

from app.engine.messages import Audience, Outgoing
from app.engine.state import Role
from app.realtime.connections import ConnectionManager
from app.realtime.redis_store import game_key

logger = logging.getLogger(__name__)


class Broadcaster(Protocol):
    async def publish(self, game_id: int, version: int, messages: tuple[Outgoing, ...]) -> None: ...

    async def start(self) -> None: ...

    async def stop(self) -> None: ...


class LocalBroadcaster:
    def __init__(self, connections: ConnectionManager) -> None:
        self._connections = connections

    async def publish(self, game_id: int, version: int, messages: tuple[Outgoing, ...]) -> None:
        await self._connections.deliver(game_id, messages, version)

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass


# ---------- wire format ----------


def encode_batch(game_id: int, version: int, messages: tuple[Outgoing, ...]) -> str:
    return json.dumps(
        {
            "game_id": game_id,
            "version": version,
            "messages": [
                {
                    "roles": sorted(role.value for role in m.audience.roles),
                    "team_id": m.audience.team_id,
                    "type": m.type,
                    "payload": m.payload,
                }
                for m in messages
            ],
        },
        ensure_ascii=False,
    )


def decode_batch(raw: str | bytes) -> tuple[int, int, tuple[Outgoing, ...]]:
    data: dict[str, Any] = json.loads(raw)
    messages = tuple(
        Outgoing(
            audience=Audience(frozenset(Role(r) for r in m["roles"]), team_id=m["team_id"]),
            type=m["type"],
            payload=m["payload"],
        )
        for m in data["messages"]
    )
    return data["game_id"], data["version"], messages


# Pauses between publish attempts (seconds): about 0.75 s in total.
PUBLISH_RETRY_DELAYS = (0.05, 0.2, 0.5)


class RedisBroadcaster:
    def __init__(
        self,
        redis: Redis,
        connections: ConnectionManager,
        prefix: str = "quiz",
        startup_timeout: float = 10.0,
    ) -> None:
        self._redis = redis
        self._startup_timeout = startup_timeout
        self._connections = connections
        self._prefix = prefix
        self._task: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()

    def _channel(self, game_id: int) -> str:
        return game_key(self._prefix, game_id, "events")

    async def publish(self, game_id: int, version: int, messages: tuple[Outgoing, ...]) -> None:
        """The change is already committed when we get here, so a Redis hiccup must not
        lose its messages: retry a few times, then at least deliver to our own sockets."""
        batch = encode_batch(game_id, version, messages)
        for delay in (*PUBLISH_RETRY_DELAYS, None):
            try:
                await self._redis.publish(self._channel(game_id), batch)
                return
            except Exception:
                if delay is None:
                    break
                await asyncio.sleep(delay)
        logger.error(
            "Game %s: could not publish version %s; delivering to this instance only "
            "(clients on other instances get the change with their next snapshot)",
            game_id,
            version,
        )
        await self._connections.deliver(game_id, messages, version)

    async def start(self) -> None:
        self._task = asyncio.create_task(self._listen(), name="redis-broadcast")
        try:
            # Do not accept games before we are subscribed; fail fast if Redis is down.
            await asyncio.wait_for(self._ready.wait(), self._startup_timeout)
        except TimeoutError as error:
            await self.stop()
            raise RuntimeError("Redis is not reachable: check REDIS_URL") from error

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task

    async def _listen(self) -> None:
        pattern = f"{self._prefix}:game:*:events"
        while True:
            try:
                async with self._redis.pubsub() as pubsub:
                    await pubsub.psubscribe(pattern)
                    self._ready.set()
                    async for item in pubsub.listen():
                        if item["type"] != "pmessage":
                            continue
                        await self._deliver(item["data"])
            except asyncio.CancelledError:
                raise
            except Exception:
                # Redis restarted or the network blinked: resubscribe after a pause.
                logger.exception("Redis subscription lost; reconnecting")
                await asyncio.sleep(1)

    async def _deliver(self, raw: str | bytes) -> None:
        try:
            game_id, version, messages = decode_batch(raw)
        except Exception:
            logger.exception("Bad broadcast payload")
            return
        # One batch at a time: messages of a game keep their order.
        await self._connections.deliver(game_id, messages, version)
