"""The API server also serves the built app (one site for app and API, S-08).

FRONTEND_DIST points at `npm run build`'s output. Files are served as they are; any other
GET that is not an API path gets index.html, so /host/games/5 or /play/K7MP4Q work on a
reload. Without FRONTEND_DIST nothing changes: unknown paths are a JSON 404.
"""

import html
import json
import re
from pathlib import Path

import pytest
from django.conf import settings
from django.test import Client


@pytest.fixture
def dist(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<!doctype html><title>Quiz Night</title>")
    (tmp_path / "assets" / "app-1a2b.js").write_text("console.log(1)")
    (tmp_path / "manifest.webmanifest").write_text("{}")
    (tmp_path.parent / "secret.txt").write_text("nope")
    monkeypatch.setattr(settings.APP, "frontend_dist", str(tmp_path))
    return tmp_path


@pytest.mark.django_db
@pytest.mark.parametrize("path", ["/", "/host", "/host/games/5", "/play/K7MP4Q", "/screen/K7MP4Q"])
def test_app_routes_get_index_html(dist: Path, path: str) -> None:
    response = Client().get(path)
    assert response.status_code == 200
    assert b"<title>Quiz Night</title>" in b"".join(response.streaming_content)
    assert response["Cache-Control"] == "no-cache"  # a new deploy is picked up at once


@pytest.mark.django_db
def test_hashed_assets_are_cached_for_a_year(dist: Path) -> None:
    response = Client().get("/assets/app-1a2b.js")
    assert response.status_code == 200
    assert "javascript" in response["Content-Type"]
    assert response["Cache-Control"] == "public, max-age=31536000, immutable"


@pytest.mark.django_db
def test_the_manifest_has_its_type(dist: Path) -> None:
    response = Client().get("/manifest.webmanifest")
    assert response["Content-Type"] == "application/manifest+json"


@pytest.mark.django_db
@pytest.mark.parametrize(
    "path", ["/../secret.txt", "/assets/../../secret.txt", "/%2e%2e/secret.txt"]
)
def test_no_file_outside_dist(dist: Path, path: str) -> None:
    response = Client().get(path)
    body = b"".join(response.streaming_content) if response.streaming else response.content
    assert b"nope" not in body


@pytest.mark.django_db
def test_api_paths_stay_json(dist: Path) -> None:
    missing = Client().get("/api/no-such-thing")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


@pytest.mark.django_db
def test_without_a_dist_unknown_paths_are_a_json_404(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings.APP, "frontend_dist", "")
    response = Client().get("/host")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "not_found"


@pytest.mark.django_db
def test_the_app_gets_its_security_headers(dist: Path) -> None:
    """What vercel.json set when the app lived there; now the API server sets it."""
    response = Client().get("/host")
    csp = response["Content-Security-Policy"]
    assert "script-src 'self'" in csp and "frame-ancestors 'none'" in csp
    assert "connect-src 'self'" in csp  # the API and its sockets are on this site
    assert response["X-Frame-Options"] == "DENY"
    assert response["X-Content-Type-Options"] == "nosniff"
    assert response["Permissions-Policy"] == "camera=(), microphone=(), geolocation=()"


# ---------- Sentry in the browser (SENTRY_FRONTEND_DSN) ----------


def _body(response: object) -> str:
    content = getattr(response, "content", None)
    if content is None:
        content = b"".join(response.streaming_content)  # type: ignore[attr-defined]
    return content.decode()


@pytest.mark.django_db
def test_without_a_frontend_dsn_the_page_is_untouched(dist: Path) -> None:
    response = Client().get("/host")
    assert "quiz-sentry" not in _body(response)
    assert "sentry" not in response["Content-Security-Policy"]


@pytest.mark.django_db
def test_a_frontend_dsn_goes_into_the_page_and_the_csp(
    dist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The DSN is a Render variable, not a build argument: the server writes it into
    index.html, and lets the browser send events to that host (connect-src)."""
    monkeypatch.setattr(
        settings.APP, "sentry_frontend_dsn", "https://pub123@o42.ingest.sentry.io/7"
    )
    monkeypatch.setenv("RENDER_GIT_COMMIT", "0aa55fc0123456789")
    response = Client().get("/play/K7MP4Q")
    body = _body(response)
    match = re.search(r'<meta name="quiz-sentry" content="([^"]*)">', body)
    assert match, body
    assert json.loads(html.unescape(match.group(1))) == {
        "dsn": "https://pub123@o42.ingest.sentry.io/7",
        "release": "quiz-night@0aa55fc01234",
        "environment": settings.APP.app_env,
    }
    assert "https://o42.ingest.sentry.io" in response["Content-Security-Policy"]
    # Other files are served as they are.
    assert "quiz-sentry" not in _body(Client().get("/assets/app-1a2b.js"))


@pytest.mark.django_db
def test_a_dsn_cannot_break_out_of_the_meta_tag(
    dist: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(
        settings.APP, "sentry_frontend_dsn", 'https://k@o1.ingest.sentry.io/1"><script>x</script>'
    )
    body = _body(Client().get("/"))
    assert "<script>x</script>" not in body
