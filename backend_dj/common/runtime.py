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
    # Filled by later stages: hub, limiters, ...
    services: dict[str, Any] = field(default_factory=dict)

    async def start(self) -> None:
        for service in self.services.values():
            start = getattr(service, "start", None)
            if start is not None:
                await start()

    async def stop(self) -> None:
        for service in reversed(list(self.services.values())):
            stop = getattr(service, "stop", None)
            if stop is not None:
                await stop()


def runtime_of(request: Any) -> Runtime:
    """The runtime of the app that serves this DRF request or Channels scope."""
    scope = getattr(request, "scope", None)
    if scope is None:  # DRF Request wraps Django's ASGIRequest
        scope = request._request.scope
    return scope[SCOPE_KEY]
