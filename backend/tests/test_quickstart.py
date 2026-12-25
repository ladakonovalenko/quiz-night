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
