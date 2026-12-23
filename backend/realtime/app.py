"""The ASGI application: Django (HTTP) + Channels (WebSocket) + lifespan.

create_app() builds one app instance with its own Runtime: settings, the game hub, the
channel layer and limiters. Production uses the module-level `application` in
config/asgi.py; tests call create_app() with their own settings, clock and sleeper
(two calls = two server instances sharing Postgres and Redis).
"""

import asyncio
import itertools
import logging
from collections.abc import Awaitable, Callable, MutableMapping
from types import SimpleNamespace
from typing import Any

from channels.layers import InMemoryChannelLayer, channel_layers
from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from redis.asyncio import BlockingConnectionPool, Redis

from common.app_settings import AppSettings, get_app_settings
from common.metrics import LIVE
from common.runtime import SCOPE_KEY, Runtime
from common.throttling import rest_limiters, window
from games.engine.clock import Clock, SystemClock
from games.engine.state import Role
from realtime.broadcast import ChannelLayerBroadcaster
from realtime.connections import ConnectionManager
from realtime.db import GameDatabase
from realtime.hub import GameHub, Sleeper
from realtime.logging_setup import install_log_redaction
from realtime.redis_store import (
    LocalGameLocks,
    RedisGameLocks,
    RedisInflightAnswers,
    RedisStateStore,
    RedisTimerClaims,
)
from realtime.store import InMemoryStateStore

logger = logging.getLogger(__name__)

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]

_app_ids = itertools.count(1)


class HubService:
    """Starts and stops the hub's parts with the app (ASGI lifespan)."""

    def __init__(self, hub: GameHub, broadcaster: ChannelLayerBroadcaster, redis: Redis | None):
        self.hub = hub
        self.broadcaster = broadcaster
        self.redis = redis

    async def start(self) -> None:
        install_log_redaction()
        await self.broadcaster.start()

    async def stop(self) -> None:
        await self.hub.shutdown()
        await self.broadcaster.stop()
        if self.redis is not None:
            await self.redis.aclose()


class QuizApp:
    def __init__(self, runtime: Runtime, router: Any) -> None:
        self.runtime = runtime
        self._router = router

    @property
    def state(self) -> SimpleNamespace:
        """`app.state.hub` / `.redis` / `.settings`: the handles the WebSocket tests use to
        reach into a running app (kept from the FastAPI tests, which were ported as is)."""
        hub_service = self.runtime.services["hub"]
        redis = getattr(hub_service.store, "_redis", None)
        return SimpleNamespace(settings=self.runtime.settings, hub=hub_service, redis=redis)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
            return
        name = self.runtime.settings.instance_name
        if name and scope["type"] == "http":
            send = _with_instance_header(send, name.encode())
        await self._router({**scope, SCOPE_KEY: self.runtime}, receive, send)

    async def _lifespan(self, receive: Receive, send: Send) -> None:
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                try:
                    await self.runtime.start()
                except Exception as error:
                    logger.exception("Startup failed")
                    await send({"type": "lifespan.startup.failed", "message": str(error)})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await self.runtime.stop()
                await send({"type": "lifespan.shutdown.complete"})
                return


def _with_instance_header(send: Send, name: bytes) -> Send:
    async def wrapped(message: MutableMapping[str, Any]) -> None:
        if message["type"] == "http.response.start":
            message = {
                **message,
                "headers": [*message.get("headers", []), (b"x-quiz-instance", name)],
            }
        await send(message)

    return wrapped


def _channel_layer(settings: AppSettings) -> Any:
    if settings.state_store == "memory":
        return InMemoryChannelLayer()
    # The pub/sub flavour keeps no group membership in Redis keys: if Redis loses its data
    # (a free Key Value restarts), live sockets still get their events (see D-36).
    from channels_redis.pubsub import RedisPubSubChannelLayer

    return RedisPubSubChannelLayer(
        hosts=[settings.redis_url], prefix=f"{settings.redis_prefix}:asgi"
    )


def redis_client(settings: AppSettings) -> Redis:
    """The hub's Redis client. A blocking pool: past REDIS_MAX_CONNECTIONS a call waits
    for a free connection instead of raising "Too many connections" (redis-py's default
    pool fails at 100, which 300 teams answering at once reached)."""
    pool = BlockingConnectionPool.from_url(
        settings.redis_url,
        max_connections=settings.redis_max_connections,
        timeout=10,  # waiting for a free connection: queueing under load, not an outage
        decode_responses=True,
        # A Redis that does not answer must fail a command, not hang it (R-02).
        socket_timeout=settings.redis_timeout_seconds,
        socket_connect_timeout=settings.redis_timeout_seconds,
    )
    return Redis(connection_pool=pool)


def _tickets(settings: AppSettings) -> Any:
    """Host WebSocket tickets: in Redis when instances share it, else in this process."""
    from accounts.tickets import MemoryTickets, RedisTickets

    if settings.state_store == "memory":
        return MemoryTickets()
    return RedisTickets.from_url(
        settings.redis_url, settings.redis_prefix, settings.redis_timeout_seconds
    )


def create_hub_service(
    settings: AppSettings, clock: Clock, sleeper: Sleeper | None, layer: Any
) -> HubService:
    """Picks the single-process or the multi-process (Redis) set of parts."""
    connections = ConnectionManager(
        limits={
            Role.TEAM: settings.ws_max_connections_per_team,
            Role.SCREEN: settings.ws_max_connections_per_screen,
            Role.HOST: settings.ws_max_connections_per_host,
        }
    )
    broadcaster = ChannelLayerBroadcaster(layer, connections, settings.redis_prefix)
    sleep = sleeper or asyncio.sleep
    if settings.state_store == "memory":
        hub = GameHub(
            store=InMemoryStateStore(),
            locks=LocalGameLocks(),
            connections=connections,
            broadcaster=broadcaster,
            database=GameDatabase(),
            clock=clock,
            sleeper=sleep,
        )
        return HubService(hub, broadcaster, None)
    redis = redis_client(settings)
    prefix = settings.redis_prefix
    hub = GameHub(
        store=RedisStateStore(redis, prefix),
        locks=RedisGameLocks(redis, prefix),
        connections=connections,
        broadcaster=broadcaster,
        database=GameDatabase(),
        clock=clock,
        timer_claims=RedisTimerClaims(redis, prefix),
        inflight=RedisInflightAnswers(redis, prefix),
        sleeper=sleep,
    )
    return HubService(hub, broadcaster, redis)


def create_app(
    settings: AppSettings | None = None,
    *,
    clock: Clock | None = None,
    sleeper: Sleeper | None = None,
) -> QuizApp:
    from realtime.routing import websocket_urlpatterns

    settings = settings or get_app_settings()
    layer = _channel_layer(settings)
    # Register this app's layer under its own alias; consumers of this app use it.
    alias = f"quiz-app-{next(_app_ids)}"
    channel_layers.backends[alias] = layer
    hub_service = create_hub_service(settings, clock or SystemClock(), sleeper, layer)
    runtime = Runtime(
        settings=settings,
        services={
            "rest_limiters": rest_limiters(settings),
            "ws_handshake_limiter": window(settings, "ws", settings.ws_handshakes_per_minute),
            "layer_alias": alias,
            "broadcaster": hub_service.broadcaster,
            "hub": hub_service.hub,
            "ws_tickets": _tickets(settings),
        },
        managed=[hub_service],
    )
    if settings.background_tasks == "inline":  # no Celery worker: clean up in this process
        from games.background import InlineCleanup

        runtime.managed.append(InlineCleanup(settings))
    # /metrics reads open sockets from the hub of the app that serves this process.
    LIVE.hub_source = lambda: hub_service.hub
    router = ProtocolTypeRouter(
        {
            "http": get_asgi_application(),
            "websocket": URLRouter(websocket_urlpatterns),
        }
    )
    return QuizApp(runtime, router)
