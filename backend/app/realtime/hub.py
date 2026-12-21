"""GameHub: the imperative shell around the pure engine.

For every command it does, in this order, under a per-game lock:
    load state -> engine.apply -> write to Postgres -> save state -> publish messages
If the engine rejects the command, nothing is written and nothing is sent to others.
If Postgres fails, the state is not saved either: state and database stay in sync.

Where state lives, how the lock works and how messages reach sockets is pluggable:
- one process:     InMemoryStateStore + LocalGameLocks + LocalBroadcaster
- many processes:  RedisStateStore    + RedisGameLocks + RedisBroadcaster
"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any, Protocol

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.engine import apply, build_snapshot
from app.engine import commands as c
from app.engine.clock import Clock
from app.engine.commands import Actor
from app.engine.errors import EngineError, require
from app.engine.state import GameState, Phase
from app.models import Game
from app.realtime.broadcast import Broadcaster
from app.realtime.connections import Connection, ConnectionManager
from app.realtime.persistence import StaleGameState, persist_changes
from app.realtime.protocol import message
from app.realtime.redis_store import LocalTimerClaims
from app.realtime.state_loader import build_state
from app.realtime.store import GameStateStore

logger = logging.getLogger(__name__)

Sleeper = Callable[[float], Awaitable[Any]]


class GameLocks(Protocol):
    def acquire(self, game_id: int) -> Any: ...  # an async context manager


class TimerClaims(Protocol):
    async def claim(self, game_id: int, question_id: int) -> bool: ...


class GameHub:
    def __init__(
        self,
        *,
        store: GameStateStore,
        locks: GameLocks,
        connections: ConnectionManager,
        broadcaster: Broadcaster,
        sessionmaker: async_sessionmaker[AsyncSession],
        clock: Clock,
        sleeper: Sleeper = asyncio.sleep,
        timer_claims: TimerClaims | None = None,
    ) -> None:
        self.store = store
        self.locks = locks
        self.connections = connections
        self.broadcaster = broadcaster
        self._sessionmaker = sessionmaker
        self.clock = clock
        self._sleep = sleeper
        self._claims = timer_claims or LocalTimerClaims()
        self._timers: dict[int, tuple[int, asyncio.Task[None]]] = {}  # game -> (question, task)

    # ---------- loading ----------

    async def _get_or_load(self, game_id: int) -> GameState:
        state = await self.store.get(game_id)
        if state is None:
            async with self._sessionmaker() as session:
                game = await session.scalar(select(Game).where(Game.id == game_id))
                game = require(game, f"game {game_id}")
                state = await build_state(session, game)
            await self.store.save(state)
        # After a restart (Redis store) the question may still be running: resume its timer.
        self._ensure_timer(state)
        return state

    # ---------- connections ----------

    async def connect(self, connection: Connection) -> None:
        """Registers the connection and sends it a full snapshot, under the game lock:
        the client gets the snapshot first and then every later update."""
        async with self.locks.acquire(connection.game_id):
            state = await self._get_or_load(connection.game_id)
            connection.snapshot_version = state.version
            self.connections.add(connection)
            snapshot = build_snapshot(state, connection.actor, self.clock.now())
            try:
                await connection.send(message("snapshot", snapshot))
            except Exception:
                # The client left while we were sending (lost signal, closed tab, or React
                # StrictMode mounting twice in dev): do not keep a dead connection registered.
                self.connections.remove(connection)
                raise

    def disconnect(self, connection: Connection) -> None:
        self.connections.remove(connection)

    # ---------- commands ----------

    async def handle(self, game_id: int, actor: Actor, command: c.Command) -> None:
        """Applies a command. Raises EngineError if the engine says no."""
        async with self.locks.acquire(game_id):
            try:
                await self._apply_and_save(game_id, actor, command)
            except StaleGameState:
                # The store had an older copy than Postgres (e.g. a save that failed after
                # a commit). Drop it and run the command once more on the game rebuilt
                # from Postgres; without this every command would be refused from now on.
                logger.warning("Game %s: stored state was behind Postgres, rebuilding", game_id)
                await self.store.delete(game_id)
                await self._apply_and_save(game_id, actor, command)

    async def _apply_and_save(self, game_id: int, actor: Actor, command: c.Command) -> None:
        state = await self._get_or_load(game_id)
        now = self.clock.now()
        result = apply(state, command, actor, now)

        if result.state is not state:
            async with self._sessionmaker() as session:
                await persist_changes(session, state, result.state, now)
                await session.commit()
            # Postgres has the change now: from here on the command has happened.
            try:
                await self.store.save(result.state)
            except Exception:
                # Drop the old copy, so the next load rebuilds the game from Postgres.
                logger.exception("Game %s: saving the state failed after the commit", game_id)
                with contextlib.suppress(Exception):
                    await self.store.delete(game_id)
            self._sync_timer(state, result.state)

        if result.messages:
            await self.broadcaster.publish(game_id, result.state.version, result.messages)

    async def notify_team_joined(self, game_id: int, team_id: int, name: str) -> None:
        """Called by the REST join endpoint after the team row is committed."""
        # Checked under the lock: a load that is running right now (and may have read
        # the teams before our commit) finishes first, then we see its state and add the team.
        async with self.locks.acquire(game_id):
            loaded = await self.store.get(game_id) is not None
        if not loaded:
            return  # not loaded yet: the next load reads the team from the database
        try:
            await self.handle(game_id, Actor.system(), c.TeamJoined(team_id, name))
        except EngineError as error:
            logger.warning("TeamJoined rejected for game %s: %s", game_id, error)

    # ---------- question timer ----------

    def _ensure_timer(self, state: GameState) -> None:
        if state.phase != Phase.QUESTION_ACTIVE or state.current_question is None:
            return
        question_id = state.current_question.id
        running = self._timers.get(state.game_id)
        if running and running[0] == question_id and not running[1].done():
            return
        self._start_timer(state.game_id, question_id)

    def _sync_timer(self, old: GameState, new: GameState) -> None:
        question_started = new.phase == Phase.QUESTION_ACTIVE and (
            old.phase != Phase.QUESTION_ACTIVE or old.question_index != new.question_index
        )
        if question_started:
            question = require(new.current_question, "started question")
            self._start_timer(new.game_id, question.id)
        elif new.phase != Phase.QUESTION_ACTIVE:
            self._cancel_timer(new.game_id)

    def _start_timer(self, game_id: int, question_id: int) -> None:
        self._cancel_timer(game_id)
        task = asyncio.create_task(self._run_timer(game_id, question_id), name=f"timer-{game_id}")
        self._timers[game_id] = (question_id, task)

    def _cancel_timer(self, game_id: int) -> None:
        entry = self._timers.pop(game_id, None)
        if entry is not None and entry[1] is not asyncio.current_task():
            entry[1].cancel()

    async def _run_timer(self, game_id: int, question_id: int) -> None:
        """Closes the question at its deadline. Keeps trying until it is closed: by us,
        by the host, or by another instance (whose claim we then respect)."""
        while True:
            try:
                state = await self.store.get(game_id)
                if not _is_active(state, question_id):
                    return
                state = require(state, f"state of game {game_id}")
                ends_at = require(state.question_ends_at, "question deadline")
                delay = _seconds_until(ends_at, self.clock.now())
                if delay > 0:
                    await self._sleep(delay)
                    continue  # re-check: the clock may differ from the sleep (or time jumped)
                # Several instances may wake up for the same question: only one closes it.
                if await self._claims.claim(game_id, question_id):
                    await self.handle(game_id, Actor.system(), c.Timeout(question_id))
                    return
                # Another instance is closing it. If it dies first, its claim expires
                # (TIMER_CLAIM_TTL_MS) and we find the question still open: then we close it.
            except asyncio.CancelledError:
                raise
            except Exception:
                logger.exception("Timer of game %s failed, trying again", game_id)
            await self._sleep(TIMER_RETRY_SECONDS)

    async def shutdown(self) -> None:
        tasks = [task for _, task in self._timers.values()]
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        self._timers.clear()


# How often a timer looks again after a failure or after another instance claimed the
# question. Shorter than the claim TTL, so a dead claimer is replaced within seconds.
TIMER_RETRY_SECONDS = 2.0


def _is_active(state: GameState | None, question_id: int) -> bool:
    if state is None or state.phase != Phase.QUESTION_ACTIVE:
        return False
    question = state.current_question
    return question is not None and question.id == question_id


def _seconds_until(moment: datetime, now: datetime) -> float:
    return (moment - now).total_seconds()
