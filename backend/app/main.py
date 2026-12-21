"""FastAPI application factory."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app import __version__
from app.api import auth, games, health, quizzes, ws
from app.config import Settings, get_settings
from app.db import create_engine, create_sessionmaker
from app.engine.clock import Clock, SystemClock
from app.engine.state import Role
from app.errors import AppError, app_error_handler, validation_error_handler
from app.logging_setup import configure_app_logging, install_log_redaction
from app.realtime.broadcast import LocalBroadcaster, RedisBroadcaster
from app.realtime.connections import ConnectionManager
from app.realtime.hub import GameHub, Sleeper
from app.realtime.rate_limit import SlidingWindow
from app.realtime.redis_store import (
    LocalGameLocks,
    RedisGameLocks,
    RedisStateStore,
    RedisTimerClaims,
)
from app.realtime.store import InMemoryStateStore


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    install_log_redaction()
    configure_app_logging()
    await app.state.hub.broadcaster.start()
    yield
    # Stop timers and the Redis listener, then close connections.
    await app.state.hub.shutdown()
    await app.state.hub.broadcaster.stop()
    if app.state.redis is not None:
        await app.state.redis.aclose()
    await app.state.engine.dispose()


def create_hub(
    settings: Settings,
    sessionmaker: async_sessionmaker[AsyncSession],
    clock: Clock,
    sleeper: Sleeper | None,
) -> tuple[GameHub, Redis | None]:
    """Picks the single-process or the multi-process (Redis) set of parts."""
    connections = ConnectionManager(
        limits={
            Role.TEAM: settings.ws_max_connections_per_team,
            Role.SCREEN: settings.ws_max_connections_per_screen,
            Role.HOST: settings.ws_max_connections_per_host,
        }
    )
    # Tests pass a controllable sleeper for the question timers; production uses asyncio.
    sleep = sleeper or asyncio.sleep

    if settings.state_store == "memory":
        hub = GameHub(
            store=InMemoryStateStore(),
            locks=LocalGameLocks(),
            connections=connections,
            broadcaster=LocalBroadcaster(connections),
            sessionmaker=sessionmaker,
            clock=clock,
            sleeper=sleep,
        )
        return hub, None

    redis = Redis.from_url(settings.redis_url, decode_responses=True)
    prefix = settings.redis_prefix
    hub = GameHub(
        store=RedisStateStore(redis, prefix),
        locks=RedisGameLocks(redis, prefix),
        connections=connections,
        broadcaster=RedisBroadcaster(redis, connections, prefix),
        sessionmaker=sessionmaker,
        clock=clock,
        timer_claims=RedisTimerClaims(redis, prefix),
        sleeper=sleep,
    )
    return hub, redis


def create_app(
    settings: Settings | None = None,
    *,
    clock: Clock | None = None,
    sleeper: Sleeper | None = None,
) -> FastAPI:
    # Settings, clock and sleeper are arguments so tests can control them.
    settings = settings or get_settings()

    app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)
    app.state.settings = settings
    # Creating the engine does not connect yet; connections open on first query.
    app.state.engine = create_engine(settings.database_url, settings.database_null_pool)
    app.state.sessionmaker = create_sessionmaker(app.state.engine)

    app.state.hub, app.state.redis = create_hub(
        settings, app.state.sessionmaker, clock or SystemClock(), sleeper
    )
    app.state.rest_limiters = {
        "auth": SlidingWindow(settings.rest_auth_per_minute),
        "join": SlidingWindow(settings.rest_join_per_minute),
        "lookup": SlidingWindow(settings.rest_lookup_per_minute),
    }
    app.state.ws_handshake_limiter = SlidingWindow(settings.ws_handshakes_per_minute)

    # Auth uses the Authorization header, not cookies, so credentials are off.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.frontend_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(RequestValidationError, validation_error_handler)

    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(quizzes.router)
    app.include_router(games.router)
    app.include_router(ws.router)
    return app


app = create_app()
