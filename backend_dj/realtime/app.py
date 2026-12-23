"""The ASGI application: Django (HTTP) + Channels (WebSocket) + lifespan.

create_app() builds one app instance with its own Runtime. Production uses the
module-level `application` in config/asgi.py; tests call create_app() with their own
settings, clock and sleeper (two calls = two server instances).
"""

import logging
from collections.abc import Awaitable, Callable, MutableMapping
from typing import Any

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application

from common.app_settings import AppSettings, get_app_settings
from common.runtime import SCOPE_KEY, Runtime
from common.throttling import rest_limiters

logger = logging.getLogger(__name__)

Scope = MutableMapping[str, Any]
Receive = Callable[[], Awaitable[MutableMapping[str, Any]]]
Send = Callable[[MutableMapping[str, Any]], Awaitable[None]]


class QuizApp:
    def __init__(self, runtime: Runtime, router: Any) -> None:
        self.runtime = runtime
        self._router = router

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "lifespan":
            await self._lifespan(receive, send)
            return
        await self._router({**scope, SCOPE_KEY: self.runtime}, receive, send)

    async def _lifespan(self, receive: Receive, send: Send) -> None:
        while True:
            event = await receive()
            if event["type"] == "lifespan.startup":
                try:
                    await self.runtime.start()
                except Exception as error:  # pragma: no cover - reported to the server
                    logger.exception("Startup failed")
                    await send({"type": "lifespan.startup.failed", "message": str(error)})
                    return
                await send({"type": "lifespan.startup.complete"})
            elif event["type"] == "lifespan.shutdown":
                await self.runtime.stop()
                await send({"type": "lifespan.shutdown.complete"})
                return


def create_app(settings: AppSettings | None = None, **options: Any) -> QuizApp:
    from realtime.routing import websocket_urlpatterns

    settings = settings or get_app_settings()
    runtime = Runtime(settings=settings, services={"rest_limiters": rest_limiters(settings)})
    router = ProtocolTypeRouter(
        {
            "http": get_asgi_application(),
            "websocket": URLRouter(websocket_urlpatterns),
        }
    )
    return QuizApp(runtime, router)
