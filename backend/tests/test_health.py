from httpx import AsyncClient

from app import __version__
from tests.conftest import TEST_FRONTEND_ORIGIN


async def test_health_returns_ok(client: AsyncClient) -> None:
    response = await client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "version": __version__, "env": "test"}


async def test_cors_allows_frontend_origin(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": TEST_FRONTEND_ORIGIN})

    assert response.headers.get("access-control-allow-origin") == TEST_FRONTEND_ORIGIN


async def test_cors_rejects_unknown_origin(client: AsyncClient) -> None:
    response = await client.get("/health", headers={"Origin": "https://evil.example"})

    # The request itself succeeds, but without the header the browser blocks the response.
    assert "access-control-allow-origin" not in response.headers


async def test_cors_allows_each_configured_origin(settings) -> None:
    from httpx import ASGITransport

    from app.main import create_app

    app = create_app(settings.model_copy(update={"frontend_origin": "https://a.app,https://b.app"}))
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        for origin in ("https://a.app", "https://b.app"):
            response = await client.get("/health", headers={"Origin": origin})
            assert response.headers.get("access-control-allow-origin") == origin
        other = await client.get("/health", headers={"Origin": "https://c.app"})
        assert "access-control-allow-origin" not in other.headers
    await app.state.engine.dispose()
