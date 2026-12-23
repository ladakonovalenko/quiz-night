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
