"""common/env_check.py and scripts/check_env.py: production settings checked before they hurt.

Two checks: the Blueprint (render.yaml) declares everything production needs and holds no
literal secret; and the real environment of a container is valid for production. Neither
ever prints a value, only names.
"""

import copy
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
import yaml

from common import env_check

ROOT = Path(__file__).resolve().parents[2]
STRONG = "s" * 40


@pytest.fixture
def blueprint() -> dict[str, Any]:
    return yaml.safe_load((ROOT / "render.yaml").read_text())


def service(data: dict[str, Any], kind: str) -> dict[str, Any]:
    return next(s for s in data["services"] if s["type"] == kind)


def drop(entry: dict[str, Any], key: str) -> None:
    entry["envVars"] = [e for e in entry["envVars"] if e.get("key") != key]


# ---------- the Blueprint ----------


def test_the_repository_blueprint_is_complete(blueprint: dict[str, Any]) -> None:
    report = env_check.check_blueprint(blueprint, ROOT)
    assert report.problems == []
    assert report.to_fill == ["quiz-night: ADMIN_URL"]


def test_a_literal_secret_is_refused_without_printing_it(blueprint: dict[str, Any]) -> None:
    web = service(blueprint, "web")
    drop(web, "JWT_SECRET")
    web["envVars"].append({"key": "JWT_SECRET", "value": "very-secret-value-123"})
    problems = env_check.check_blueprint(blueprint, ROOT).problems
    assert any("JWT_SECRET" in p and "literal" in p for p in problems)
    assert not any("very-secret-value-123" in p for p in problems)


def test_a_misspelt_variable_is_reported(blueprint: dict[str, Any]) -> None:
    service(blueprint, "web")["envVars"].append({"key": "STATE_STOR", "value": "redis"})
    problems = env_check.check_blueprint(blueprint, ROOT).problems
    assert any("STATE_STOR" in p and "not read by the app" in p for p in problems)


def test_missing_variables_are_reported_per_service(blueprint: dict[str, Any]) -> None:
    broken = copy.deepcopy(blueprint)
    drop(service(broken, "worker"), "ALLOWED_HOSTS")
    drop(service(broken, "web"), "DATABASE_URL")
    problems = env_check.check_blueprint(broken, ROOT).problems
    assert any(p.startswith("quiz-night-worker: ALLOWED_HOSTS") for p in problems)
    assert any(p.startswith("quiz-night: DATABASE_URL") for p in problems)


def test_the_web_service_must_migrate_and_check_readiness(blueprint: dict[str, Any]) -> None:
    web = service(blueprint, "web")
    web["healthCheckPath"] = "/health"
    drop(web, "RUN_MIGRATIONS")
    problems = env_check.check_blueprint(blueprint, ROOT).problems
    assert any("healthCheckPath" in p and "/ready" in p for p in problems)
    assert any("migrations" in p for p in problems)
    # A pre-deploy command is the other way to migrate.
    web["preDeployCommand"] = "python manage.py migrate --noinput"
    assert not any("migrations" in p for p in env_check.check_blueprint(blueprint, ROOT).problems)


def test_live_games_must_not_be_evicted(blueprint: dict[str, Any]) -> None:
    service(blueprint, "keyvalue")["maxmemoryPolicy"] = "allkeys-lru"
    problems = env_check.check_blueprint(blueprint, ROOT).problems
    assert any("noeviction" in p for p in problems)


# ---------- the environment of a running container ----------


@pytest.fixture
def prod_env(monkeypatch: pytest.MonkeyPatch) -> pytest.MonkeyPatch:
    for name in list(env_check.known_variables()):
        monkeypatch.delenv(name, raising=False)
    for name, value in {
        "APP_ENV": "prod",
        "JWT_SECRET": STRONG,
        "DJANGO_SECRET_KEY": STRONG + "d",
        "DATABASE_URL": "postgresql://u:pw-SECRET@db.internal:5432/quiz",
        "REDIS_URL": "redis://red-x:6379",
        "STATE_STORE": "redis",
        "RENDER_EXTERNAL_HOSTNAME": "quiz-night-ab12.onrender.com",
        "TRUSTED_PROXY_HOPS": "1",
    }.items():
        monkeypatch.setenv(name, value)
    return monkeypatch


def test_a_good_production_environment_passes(prod_env: pytest.MonkeyPatch) -> None:
    assert env_check.check_environment() == []


def test_problems_name_the_variable_and_never_the_value(prod_env: pytest.MonkeyPatch) -> None:
    prod_env.setenv("JWT_SECRET", "short-SECRET")
    prod_env.setenv("STATE_STORE", "memory")
    prod_env.setenv("FRONTEND_ORIGIN", "http://quiz.example.com")
    prod_env.setenv("TRUSTED_PROXY_HOPS", "0")
    problems = env_check.check_environment()
    text = "\n".join(problems)
    assert "JWT_SECRET must be at least 32" in text
    assert "STATE_STORE" in text
    assert "FRONTEND_ORIGIN" in text and "https" in text
    assert "TRUSTED_PROXY_HOPS" in text
    assert "SECRET" not in text.replace("JWT_SECRET", "").replace("DJANGO_SECRET_KEY", "")


def test_development_is_not_checked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "dev")
    assert env_check.check_environment() == []


# ---------- the command line ----------


def test_the_script_checks_the_blueprint() -> None:
    result = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "check_env.py"), "--blueprint", "render.yaml"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "render.yaml: OK" in result.stdout
    assert "ADMIN_URL" in result.stdout  # what the person fills in when creating it
