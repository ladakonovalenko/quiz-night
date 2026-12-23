"""Per-application runtime: settings and live-game services of one ASGI app instance.

Django settings are global to the process. Quiz Night also needs objects that live as
long as the app (the game hub, rate limiters) and that tests create with other limits,
two at a time (two "server instances" in one test). The ASGI wrapper puts the runtime
into every scope; views and consumers read it from there.
"""

from dataclasses import dataclass, field
from typing import Any

from common.app_settings import AppSettings

SCOPE_KEY = "quiz_runtime"


@dataclass
class Runtime:
    settings: AppSettings
    # Named objects for views and consumers: hub, limiters, channel layer alias...
    services: dict[str, Any] = field(default_factory=dict)
    # Objects with async start()/stop(), run by the ASGI lifespan (stopped in reverse).
    managed: list[Any] = field(default_factory=list)

    async def start(self) -> None:
        for service in self.managed:
            await service.start()

    async def stop(self) -> None:
        for service in reversed(self.managed):
            await service.stop()


def runtime_of(request: Any) -> Runtime:
    """The runtime of the app that serves this DRF request or Channels scope."""
    scope = getattr(request, "scope", None)
    if scope is None:  # DRF Request wraps Django's ASGIRequest
        scope = request._request.scope
    return scope[SCOPE_KEY]
