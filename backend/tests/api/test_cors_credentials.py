"""An app on an allowed origin may send the cookies to an API on another host; others not."""

from httpx import AsyncClient

ALLOWED = "http://localhost:5173"  # FRONTEND_ORIGIN in the test settings


async def test_preflight_allows_credentials_and_the_csrf_header_for_the_app(
    client: AsyncClient,
) -> None:
    response = await client.options(
        "/quizzes",
        headers={
            "Origin": ALLOWED,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )
    assert response.headers["access-control-allow-origin"] == ALLOWED
    assert response.headers["access-control-allow-credentials"] == "true"
    assert "x-csrf-token" in response.headers["access-control-allow-headers"]


async def test_another_site_gets_no_cors_permission(client: AsyncClient) -> None:
    response = await client.options(
        "/quizzes",
        headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "POST"},
    )
    assert "access-control-allow-origin" not in response.headers
