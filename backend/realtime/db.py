"""Database work of the realtime layer: load a game, save a state change, check a token.

The Django ORM is synchronous. Each call runs in a worker thread (not the event loop)
and closes stale connections afterwards, like Django does after each request.
"""

from collections.abc import Callable
from datetime import datetime
from typing import Any

from asgiref.sync import sync_to_async
from django.db import close_old_connections, transaction

from games.engine.state import GameState
from games.models import Game
from realtime import persistence, state_loader, ws_auth


async def run_db[T](fn: Callable[..., T], *args: Any) -> T:
    def call() -> T:
        close_old_connections()
        try:
            return fn(*args)
        finally:
            close_old_connections()

    # Not thread_sensitive: games must not queue behind each other in one thread.
    return await sync_to_async(call, thread_sensitive=False)()


def _load(game_id: int) -> GameState:
    return state_loader.build_state(Game.objects.get(id=game_id))


def _persist(old: GameState, new: GameState, now: datetime) -> None:
    with transaction.atomic():
        persistence.persist_changes(old, new, now)


def _no_tickets(_ticket: str) -> None:
    return None


class GameDatabase:
    """What the hub needs from Postgres, as coroutines."""

    async def load(self, game_id: int) -> GameState:
        return await run_db(_load, game_id)

    async def persist(self, old: GameState, new: GameState, now: datetime) -> None:
        await run_db(_persist, old, new, now)

    async def authenticate(
        self, code: str, query: dict[str, str], redeem: Any = None
    ) -> ws_auth.WsIdentity:
        return await run_db(ws_auth.authenticate, code, query, redeem or _no_tickets)
