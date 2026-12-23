"""Getting engine messages to every connection of a game, on every server instance.

A Channels group per game: every consumer (WebSocket) of the game joins it, on
whichever instance it lives. The hub sends one "game.batch" event per state change;
each consumer keeps only the messages for its own role / team (consumers.py).

With channels-redis the group spans all instances; with the in-memory layer it is one
process. If the layer fails after the change is committed, the messages are delivered
at least to this instance's own sockets (the others catch up with their next snapshot).
"""

import asyncio
import json
import logging
from typing import Any

from games.engine.messages import Audience, Outgoing
from games.engine.state import Role
from realtime.connections import ConnectionManager

logger = logging.getLogger(__name__)

EVENT_TYPE = "game.batch"  # -> GameConsumer.game_batch
# Pauses between attempts (seconds): about 0.75 s in total, as before.
PUBLISH_RETRY_DELAYS = (0.05, 0.2, 0.5)


def group_name(prefix: str, game_id: int) -> str:
    # Channels group names: letters, digits, "-", "_", "." and shorter than 100.
    return f"{prefix}.game.{game_id}"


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


class ChannelLayerBroadcaster:
    def __init__(self, layer: Any, connections: ConnectionManager, prefix: str) -> None:
        self.layer = layer
        self._connections = connections
        self._prefix = prefix

    def group(self, game_id: int) -> str:
        return group_name(self._prefix, game_id)

    async def publish(self, game_id: int, version: int, messages: tuple[Outgoing, ...]) -> None:
        """The change is already committed: a layer hiccup must not lose its messages."""
        event = {"type": EVENT_TYPE, "batch": encode_batch(game_id, version, messages)}
        for delay in (*PUBLISH_RETRY_DELAYS, None):
            try:
                await self.layer.group_send(self.group(game_id), event)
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
        """Fail fast at startup if the layer (Redis) is not reachable."""
        try:
            channel = await asyncio.wait_for(self.layer.new_channel(), 10)
            await asyncio.wait_for(self.layer.group_add(f"{self._prefix}.startup", channel), 10)
            await self.layer.group_discard(f"{self._prefix}.startup", channel)
        except Exception as error:
            raise RuntimeError("Redis is not reachable: check REDIS_URL") from error

    async def stop(self) -> None:
        close = getattr(self.layer, "close_pools", None)
        if close is not None:
            await close()
