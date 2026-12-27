"""The Windows quick start and its scripts name the same versions as the project's own
configuration, and the one-command start (compose profile "web") stays as documented."""

import json
import re
import tomllib
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
GUIDE = (ROOT / "docs" / "QUICKSTART_WINDOWS.md").read_text(encoding="utf-8")
BOOTSTRAP = (ROOT / "scripts" / "bootstrap_windows.ps1").read_text(encoding="utf-8-sig")


def test_node_minimum_is_the_frontends() -> None:
    engines = json.loads((ROOT / "frontend" / "package.json").read_text())["engines"]["node"]
    minimum = engines.removeprefix(">=")
    assert f"$MinNode = [version]'{minimum}'" in BOOTSTRAP
    assert minimum in GUIDE


def test_python_is_the_backends() -> None:
    pyproject = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text())
    assert pyproject["project"]["requires-python"] == ">=3.12"
    assert "python:3.12-slim" in (ROOT / "Dockerfile").read_text()
    assert "Python.Python.3.12" in BOOTSTRAP and "py -3.12" in GUIDE


def test_compose_minimum_matches_the_env_file_syntax() -> None:
    compose = (ROOT / "docker-compose.yml").read_text()
    assert "required: false" in compose  # needs Docker Compose 2.24.0
    assert "$MinCompose = [version]'2.24.0'" in BOOTSTRAP
    assert "2.24.0" in GUIDE


def test_the_web_profile_runs_the_app_against_the_api() -> None:
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    frontend = services["frontend"]
    assert frontend["profiles"] == ["web"]
    assert frontend["environment"]["VITE_PROXY_TARGET"] == "http://api:8000"
    assert frontend["ports"] == ["5173:5173"]
    assert "frontend-node-modules:/app/node_modules" in frontend["volumes"]
    node_major = re.search(r"FROM node:(\d+)", (ROOT / "Dockerfile").read_text())
    assert node_major and frontend["image"] == f"node:{node_major.group(1)}-alpine"
    # Without the profile, `docker compose up` starts the backend only, as before.
    assert all("web" not in s.get("profiles", []) for n, s in services.items() if n != "frontend")


def test_every_script_the_guide_names_exists() -> None:
    for name in set(re.findall(r"scripts[\\/](\w+\.(?:ps1|py))", GUIDE)):
        assert (ROOT / "scripts" / name).exists(), name


def test_postgres_is_healthy_only_when_it_accepts_tcp() -> None:
    """On first start the image runs initdb on a server that listens on the Unix socket
    only; a socket pg_isready said "healthy" then, and the api's first connection over
    the network timed out (seen on a fresh Windows install)."""
    for name in ("docker-compose.yml", "docker-compose.prod.yml"):
        services = yaml.safe_load((ROOT / name).read_text())["services"]
        test = " ".join(services["postgres"]["healthcheck"]["test"])
        assert "pg_isready -h 127.0.0.1" in test, name


def test_host_ports_of_postgres_and_redis_can_move() -> None:
    """Another Postgres (a course database) on 5432 must not block Quiz Night."""
    services = yaml.safe_load((ROOT / "docker-compose.yml").read_text())["services"]
    assert services["postgres"]["ports"] == ["${POSTGRES_PORT:-5432}:5432"]
    assert services["redis"]["ports"] == ["${REDIS_PORT:-6379}:6379"]
    example = (ROOT / ".env.example").read_text()
    assert "\nPOSTGRES_PORT=5432\n" in example and "\nREDIS_PORT=6379\n" in example
    assert "Get-PortUser" in BOOTSTRAP and "--postgres-port" in BOOTSTRAP


def test_child_pythons_write_utf8_on_windows() -> None:
    common = (ROOT / "scripts" / "_common.ps1").read_text(encoding="utf-8-sig")
    assert "$env:PYTHONUTF8 = '1'" in common
