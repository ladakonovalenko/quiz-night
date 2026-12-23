"""Serve the API both at /... and at <API_PATH_PREFIX>/... (default /api).

The browser reaches the API on the app's own site under /api (Render serves both, nginx
and Vite forward /api as is), so the host's cookies are first-party (S-08). Programs and
the old clients keep using the bare paths. WebSockets stay at /ws/... either way.
"""

from collections.abc import Callable

from django.conf import settings
from django.http import HttpRequest, HttpResponse
from django.urls import Resolver404, resolve


class ApiPrefixMiddleware:
    def __init__(self, get_response: Callable[[HttpRequest], HttpResponse]) -> None:
        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponse:
        prefix = settings.APP.api_path_prefix
        path = request.path_info
        if prefix and path.startswith(prefix + "/") and not _routes(path):
            # /api/docs and /api/schema are real routes and stay as they are.
            request.path_info = path[len(prefix) :]
            request.api_call = True  # type: ignore[attr-defined]  # never the app (spa.py)
        return self.get_response(request)


def _routes(path: str) -> bool:
    """A real route of its own (not the app's catch-all, which matches anything)."""
    try:
        match = resolve(path)
    except Resolver404:
        return False
    return match.url_name != "spa"
