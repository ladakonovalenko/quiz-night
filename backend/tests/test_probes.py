"""Platform health probes (Kubernetes, Cloud Run) call the container by its IP, so the
Host header is not one of ALLOWED_HOSTS; Django would answer 400 and the platform would
restart a healthy instance. /health and /ready answer them; nothing else changes."""

from typing import Any

import pytest
from httpx import AsyncClient


@pytest.fixture
def strict_hosts(settings: Any) -> None:
    settings.ALLOWED_HOSTS = ["quiz.example.com"]


@pytest.mark.parametrize("path", ["/health", "/ready"])
async def test_a_probe_by_ip_gets_an_answer(
    client: AsyncClient, strict_hosts: None, path: str
) -> None:
    response = await client.get(path, headers={"Host": "10.12.0.7:8000"})
    assert response.status_code == 200, response.text


@pytest.mark.parametrize(
    ("path", "headers"),
    [
        ("/auth/me", {}),  # other paths keep the host check
        ("/health", {"X-Forwarded-For": "203.0.113.9"}),  # came through a proxy
        ("/healthz", {}),
    ],
)
async def test_everything_else_keeps_the_host_check(
    client: AsyncClient, strict_hosts: None, path: str, headers: dict[str, str]
) -> None:
    response = await client.get(path, headers={"Host": "evil.example", **headers})
    assert response.status_code == 400


async def test_the_allowed_host_still_works(client: AsyncClient, strict_hosts: None) -> None:
    response = await client.get("/health", headers={"Host": "quiz.example.com"})
    assert response.status_code == 200
