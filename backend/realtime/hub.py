"""GameHub: the imperative shell around the pure engine (unchanged from the FastAPI
version except for where it gets the database from).

For every command it does, in this order, under a per-game lock:
    load state -> engine.apply -> write to Postgres -> save state -> publish messages
If the engine rejects the command, nothing is written and nothing is sent to others.
If Postgres fails, the state is not saved either: state and database stay in sync.

Where state lives, how the lock works and how messages reach sockets is pluggable:
- one process:     InMemoryStateStore + LocalGameLocks + in-memory channel layer
- many processes:  RedisStateStore    + RedisGameLocks + channels-redis layer
"""

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any, Protocol

from common.metrics import GAME_LOCK_WAIT
from games.engine import apply, build_snapshot
from games.engine import commands as c
from games.engine.clock import Clock
from games.engine.commands import Actor
from games.engine.errors import EngineError, require
from games.engine.state import GameState, Phase, Role
from realtime.connections import Connection, ConnectionManager
from realtime.persistence import StaleGameState
from realtime.protocol import message
from realtime.redis_store import LocalInflightAnswers, LocalTimerClaims
from realtime.store import GameStateStore

logger = logging.getLogger(__name__)

Sleeper = Callable[[float], Awaitable[Any]]


class Broadcaster(Protocol):
    async def publish(self, game_id: int, version: int, messages: tuple[Any, ...]) -> None: ...


class Database(Protocol):
    async def load(self, game_id: int) -> GameState: ...
    async def persist(self, old: GameState, new: GameState, now: datetime) -> None: ...


class GameLocks(Protocol):
    def acquire(self, game_id: int) -> Any: ...  # an async context manager


class TimerClaims(Protocol):
    async def claim(self, game_id: int, question_id: int) -> bool: ...


class InflightAnswers(Protocol):
    async def add(self, game_id: int, delta: int) -> None: ...
    async def count(self, game_id: int) -> int: ...


# The longest a review waits for answers that reached a socket before it (seconds): enough
# for a queue behind the game lock under load, short enough if an instance crashed.
REVIEW_WAITS_FOR_ANSWERS_S = 5.0


class GameHub:
    def __init__(
        self,
        *,
        store: GameStateStore,
        locks: GameLocks,
        connections: ConnectionManager,
        broadcaster: Broadcaster,
        database: Database,
        clock: Clock,
        sleeper: Sleeper = asyncio.sleep,
        timer_claims: TimerClaims | None = None,
        inflight: InflightAnswers | None = None,
    ) -> None:
        self.store = store
        self.locks = locks
        self.connections = connections
        self.broadcaster = broadcaster
        self.database = database
        self.clock = clock
        self._sleep = sleeper
        self._claims = timer_claims or LocalTimerClaims()
        self._inflight = inflight or LocalInflightAnswers()
        self._timers: dict[int, tuple[int, asyncio.Task[None]]] = {}  # game -> (question, task)

    # ---------- loading ----------

    async def _get_or_load(self, game_id: int) -> GameState:
        state = await self.store.get(game_id)
        if state is None:
            state = await self.database.load(game_id)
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
            team_id = connection.actor.team_id
            if connection.actor.role == Role.TEAM and team_id not in state.teams:
                # The team is in Postgres (the token was checked there) but not in the
                # live state: it joined while the store was unreachable (audit R-01).
                # Postgres has everything, so rebuild the live state from it.
                logger.warning(
                    "Game %s: team %s missing from the live state, rebuilding",
                    connection.game_id,
                    team_id,
                )
                await self.store.delete(connection.game_id)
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

    # ---------- answers in flight ----------

    async def answer_arrived(self, game_id: int) -> None:
        """A team's answer was read from its socket (it may now wait for the lock)."""
        await self._inflight.add(game_id, 1)

    async def answer_done(self, game_id: int) -> None:
        await self._inflight.add(game_id, -1)

    async def _wait_for_answers_in_flight(self, game_id: int) -> None:
        """Across instances the game lock is not first come, first served: the host's
        open_review could overtake an answer that arrived in time and still waits. So the
        review first lets those answers through (without holding the lock)."""
        loop = asyncio.get_running_loop()
        give_up = loop.time() + REVIEW_WAITS_FOR_ANSWERS_S
        while await self._inflight.count(game_id) > 0:
            if loop.time() >= give_up:
                logger.warning("Game %s: opening the review with answers still in flight", game_id)
                return
            await asyncio.sleep(0.02)

    async def handle(self, game_id: int, actor: Actor, command: c.Command) -> None:
        """Applies a command. Raises EngineError if the engine says no."""
        if isinstance(command, c.OpenReview):
            await self._wait_for_answers_in_flight(game_id)
        waiting = time.perf_counter()
        async with self.locks.acquire(game_id):
            GAME_LOCK_WAIT.observe(time.perf_counter() - waiting)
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
            await self.database.persist(state, result.state, now)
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

    async def question_deadline(self, game_id: int, question_id: int) -> datetime | None:
        """The deadline of this question if it is the game's current one (for metrics)."""
        state = await self.store.get(game_id)
        if state is None or state.current_question is None:
            return None
        if state.current_question.id != question_id:
            return None
        return state.question_ends_at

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
