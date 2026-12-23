import pytest
from httpx import AsyncClient
from starlette.testclient import TestClient

from common import __version__
from common.app_settings import AppSettings
from realtime.app import create_app


def test_health_answers_without_database(settings_obj: AppSettings) -> None:
    with TestClient(create_app(settings_obj)) as client:
        response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "env": "test"}


def test_openapi_schema_is_served(settings_obj: AppSettings) -> None:
    with TestClient(create_app(settings_obj)) as client:
        response = client.get("/api/schema", headers={"Accept": "application/json"})
    assert response.status_code == 200
    assert "openapi" in response.text


# ---------- CORS (same origins as before) ----------


async def test_cors_allows_frontend_origin(client) -> None:  # type: ignore[no-untyped-def]
    from tests.conftest import TEST_FRONTEND_ORIGIN

    response = await client.get("/health", headers={"Origin": TEST_FRONTEND_ORIGIN})
    assert response.headers.get("access-control-allow-origin") == TEST_FRONTEND_ORIGIN


async def test_cors_rejects_unknown_origin(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.get("/health", headers={"Origin": "https://evil.example"})
    # The request itself succeeds, but without the header the browser blocks the response.
    assert "access-control-allow-origin" not in response.headers


async def test_cors_allows_each_configured_origin(client, settings) -> None:  # type: ignore[no-untyped-def]
    settings.CORS_ALLOWED_ORIGINS = ["https://a.app", "https://b.app"]
    for origin in ("https://a.app", "https://b.app"):
        response = await client.get("/health", headers={"Origin": origin})
        assert response.headers.get("access-control-allow-origin") == origin
    other = await client.get("/health", headers={"Origin": "https://c.app"})
    assert "access-control-allow-origin" not in other.headers


async def test_unknown_url_and_method_answer_in_the_error_shape(client) -> None:  # type: ignore[no-untyped-def]
    missing = await client.get("/no-such-page")
    assert missing.status_code == 404 and missing.json()["error"]["code"] == "not_found"
    wrong_method = await client.put("/health")
    assert wrong_method.status_code == 405
    assert wrong_method.json()["error"]["code"] == "method_not_allowed"


async def test_broken_json_is_a_validation_error(client) -> None:  # type: ignore[no-untyped-def]
    response = await client.post(
        "/auth/login", content=b"{not json", headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert response.json()["error"] == {
        "code": "validation_error",
        "message": "JSON decode error",
        "fields": [{"field": "", "message": "JSON decode error"}],
    }


async def test_pagination_is_opt_in(client, host_headers) -> None:  # type: ignore[no-untyped-def]
    from tests.factories import create_quiz

    for title in ("A", "B", "C"):
        await create_quiz(client, host_headers, title)
    plain = (await client.get("/quizzes", headers=host_headers)).json()
    assert [q["title"] for q in plain] == ["C", "B", "A"]
    page = (await client.get("/quizzes?limit=2&offset=1", headers=host_headers)).json()
    assert page["count"] == 3 and [q["title"] for q in page["results"]] == ["B", "A"]
    games = (await client.get("/games?limit=5", headers=host_headers)).json()
    assert games["count"] == 0 and games["results"] == []


@pytest.mark.parametrize(
    ("old", "new"),
    [("/docs", "/api/docs"), ("/redoc", "/api/docs"), ("/openapi.json", "/api/schema")],
)
async def test_old_api_doc_urls_lead_to_the_new_ones(
    client: AsyncClient, old: str, new: str
) -> None:
    """The FastAPI version served its docs at /docs, /redoc and /openapi.json (audit P-08)."""
    response = await client.get(old)
    assert response.status_code == 301
    assert response.headers["location"] == new
