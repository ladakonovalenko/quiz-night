"""Who is connected to which game, and delivery of engine messages to them."""

import asyncio
import itertools
import logging
from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any

from fastapi import WebSocket

from app.engine.commands import Actor
from app.engine.messages import Outgoing
from app.engine.state import Role
from app.realtime.protocol import message
from app.realtime.rate_limit import TokenBucket

logger = logging.getLogger(__name__)

SEND_TIMEOUT_SECONDS = 5.0
_ids = itertools.count(1)


@dataclass(eq=False)
class Connection:
    websocket: WebSocket
    game_id: int
    actor: Actor
    rate_limiter: TokenBucket
    id: int = field(default_factory=lambda: next(_ids))
    # Version of the state in the snapshot this connection got. Broadcasts of the same
    # or older versions are already included in it and must not be delivered again.
    snapshot_version: int = -1

    async def send(self, data: dict[str, Any]) -> None:
        await self.websocket.send_json(data)


class TooManyConnections(Exception):
    """This actor already has the maximum number of open connections to the game."""

    def __init__(self, role: Role, limit: int) -> None:
        super().__init__(f"Too many open connections for this {role.value} (max {limit})")


class ConnectionManager:
    def __init__(self, limits: Mapping[Role, int] | None = None) -> None:
        self._by_game: dict[int, set[Connection]] = {}
        # Max open connections per actor and game; a role missing here is unlimited.
        self._limits = dict(limits or {})

    def add(self, connection: Connection) -> None:
        """Registers the connection, or raises TooManyConnections.

        Counting and adding happen without an await in between, so two connections
        arriving at the same time cannot both take the last slot.
        """
        actor = connection.actor
        limit = self._limits.get(actor.role)
        if limit is not None:
            open_now = sum(
                1
                for conn in self._by_game.get(connection.game_id, ())
                if conn.actor.role == actor.role and conn.actor.team_id == actor.team_id
            )
            if open_now >= limit:
                raise TooManyConnections(actor.role, limit)
        self._by_game.setdefault(connection.game_id, set()).add(connection)

    def remove(self, connection: Connection) -> None:
        connections = self._by_game.get(connection.game_id)
        if connections is not None:
            connections.discard(connection)
            if not connections:
                del self._by_game[connection.game_id]

    def connections(self, game_id: int) -> list[Connection]:
        return list(self._by_game.get(game_id, ()))

    async def deliver(self, game_id: int, messages: tuple[Outgoing, ...], version: int) -> None:
        """Sends every message to the connections in its audience, in order.

        `version` is the game state version these messages lead to.
        """
        for outgoing in messages:
            targets = [
                conn
                for conn in self.connections(game_id)
                if conn.snapshot_version < version
                and outgoing.audience.includes(conn.actor.role, conn.actor.team_id)
            ]
            data = message(outgoing.type, outgoing.payload)
            # Send to everyone at once; one slow phone must not delay the projector.
            results = await asyncio.gather(
                *(self._send_safely(conn, data) for conn in targets), return_exceptions=True
            )
            for conn, ok in zip(targets, results, strict=True):
                if ok is not True:
                    self.remove(conn)

    async def _send_safely(self, connection: Connection, data: dict[str, Any]) -> bool:
        try:
            await asyncio.wait_for(connection.send(data), SEND_TIMEOUT_SECONDS)
            return True
        except Exception:  # dead socket, timeout, closed browser tab...
            logger.info("Dropping connection %s of game %s", connection.id, connection.game_id)
            return False
