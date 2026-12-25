"""Serves the built frontend (FRONTEND_DIST) from the API server: one site for both, so
the host's cookies are first-party (S-08) and production is a single Render service.

    /assets/<hashed file>    the file, cached for a year (the name changes with the content)
    other existing files     the file (manifest, icons, sw.js), revalidated every time
    any other GET            index.html: the app's router takes it from there
API paths (/api/..., /ws/...) never get here as the app: their 404 stays JSON.
"""

import json
import logging
import mimetypes
from pathlib import Path
from urllib.parse import urlsplit

from django.conf import settings
from django.http import FileResponse, HttpRequest, HttpResponse
from django.http.response import HttpResponseBase
from django.utils.html import escape

from common.errors import json_404
from common.observability import release

logger = logging.getLogger(__name__)

mimetypes.add_type("application/manifest+json", ".webmanifest")
mimetypes.add_type("text/javascript", ".js")

NOT_THE_APP = ("api/", "ws/", "static/")
# The app's own headers (they used to come from frontend/vercel.json). The API and the
# game sockets are on this same site, so connect-src needs nothing but 'self' (CSP Level 3
# lets 'self' cover ws:/wss: of this host; listed explicitly for older browsers below).
CSP = (
    "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; font-src 'self' data:; connect-src 'self' {ws}; media-src 'self'; "
    "object-src 'none'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
)
HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "X-Frame-Options": "DENY",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}
IMMUTABLE = "public, max-age=31536000, immutable"


def _dist() -> Path | None:
    raw = settings.APP.frontend_dist
    if not raw:
        return None
    path = Path(raw).resolve()
    return path if (path / "index.html").is_file() else None


def _inside(root: Path, relative: str) -> Path | None:
    """The file under root, or None (also for any path that would leave root)."""
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root) or not candidate.is_file():
        return None
    return candidate


def _browser_sentry() -> tuple[str, str] | None:
    """(the <meta> tag, the origin for connect-src), or None when Sentry is off.

    Only an https DSN with a host is used; anything else is ignored with a warning.
    """
    dsn = settings.APP.sentry_frontend_dsn.strip()
    if not dsn:
        return None
    parts = urlsplit(dsn)
    if parts.scheme != "https" or not parts.hostname:
        logger.warning("SENTRY_FRONTEND_DSN is not an https URL with a host: ignored")
        return None
    config = {"dsn": dsn, "release": release(), "environment": settings.APP.app_env}
    meta = f'<meta name="quiz-sentry" content="{escape(json.dumps(config))}">'
    port = f":{parts.port}" if parts.port else ""
    return meta, f"https://{parts.hostname}{port}"


def _index(root: Path, sentry: tuple[str, str] | None) -> HttpResponseBase:
    if sentry is None:
        return _file(root / "index.html", "text/html", "no-cache")
    html = (root / "index.html").read_text(encoding="utf-8")
    meta = sentry[0]
    html = html.replace("</head>", meta + "</head>", 1) if "</head>" in html else meta + html
    response = HttpResponse(html, content_type="text/html; charset=utf-8")
    response["Cache-Control"] = "no-cache"
    return response


def spa(request: HttpRequest, path: str = "") -> HttpResponseBase:
    root = _dist()
    is_api = getattr(request, "api_call", False) or path.startswith(NOT_THE_APP)
    if root is None or request.method not in ("GET", "HEAD") or is_api:
        return json_404(request)
    found = _inside(root, path) if path else None
    sentry = _browser_sentry()
    if found is None or found.name == "index.html":
        response = _index(root, sentry)
    else:
        content_type = mimetypes.guess_type(found.name)[0] or "application/octet-stream"
        cache = IMMUTABLE if path.startswith("assets/") else "no-cache"
        response = _file(found, content_type, cache)
    scheme = "wss" if request.is_secure() else "ws"
    connect = f"{scheme}://{request.get_host()}" + (f" {sentry[1]}" if sentry else "")
    response["Content-Security-Policy"] = CSP.format(ws=connect)
    for name, value in HEADERS.items():
        response[name] = value
    return response


def _file(path: Path, content_type: str, cache: str) -> FileResponse:
    # FileResponse closes the file when the response is finished.
    response = FileResponse(path.open("rb"), content_type=content_type)
    response["Cache-Control"] = cache
    return response
