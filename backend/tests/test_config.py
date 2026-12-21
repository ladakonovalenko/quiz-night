from pathlib import Path

import pytest
from pydantic import ValidationError

from app.config import Settings


def test_dev_allows_default_secret() -> None:
    settings = Settings(_env_file=None, app_env="dev")

    assert settings.jwt_secret


def test_prod_rejects_default_secret() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET must be set"):
        Settings(_env_file=None, app_env="prod")


def test_prod_rejects_short_secret() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        Settings(_env_file=None, app_env="prod", jwt_secret="too-short")


def test_prod_accepts_long_secret() -> None:
    settings = Settings(_env_file=None, app_env="prod", jwt_secret="x" * 32)

    assert settings.app_env == "prod"


@pytest.mark.parametrize(
    ("given", "expected"),
    [
        ("postgres://u:p@db:5432/quiz", "postgresql+asyncpg://u:p@db:5432/quiz"),
        ("postgresql://u:p@db:5432/quiz", "postgresql+asyncpg://u:p@db:5432/quiz"),
        ("postgresql+asyncpg://u:p@db/quiz", "postgresql+asyncpg://u:p@db/quiz"),
        (
            "postgresql://u:p@db/quiz?sslmode=require",
            "postgresql+asyncpg://u:p@db/quiz?ssl=require",
        ),
    ],
)
def test_database_url_from_hosting_is_adapted_for_asyncpg(given: str, expected: str) -> None:
    assert Settings(_env_file=None, database_url=given).database_url == expected


def test_several_frontend_origins() -> None:
    settings = Settings(
        _env_file=None, frontend_origin=" https://quiz.vercel.app/ , http://192.168.1.20:5173"
    )

    assert settings.frontend_origins == ["https://quiz.vercel.app", "http://192.168.1.20:5173"]


def test_join_limit_allows_a_full_bar_behind_one_router() -> None:
    # 50 teams (the game maximum) can join within a minute from one shared IP.
    assert Settings(_env_file=None).rest_join_per_minute >= 50


def test_env_example_lists_every_setting() -> None:
    """Every Settings field must be documented in .env.example (and nothing stale)."""
    example = Path(__file__).resolve().parents[2] / ".env.example"
    documented = {
        line.split("=", 1)[0].strip()
        for line in example.read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }
    expected = {name.upper() for name in Settings.model_fields}
    missing = expected - documented
    assert missing == set(), f"Add to .env.example: {sorted(missing)}"


def test_env_example_numbers_match_code_defaults() -> None:
    """A stale number in .env.example silently undoes a fix once someone copies it to .env
    (it happened: REST_JOIN_PER_MINUTE stayed 20 after the default became 60)."""
    example = Path(__file__).resolve().parents[2] / ".env.example"
    values = {}
    for line in example.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, value = line.split("=", 1)
            values[key.strip()] = value.split("#", 1)[0].strip()

    stale = {
        name.upper(): (values[name.upper()], field.default)
        for name, field in Settings.model_fields.items()
        if field.annotation is int and int(values[name.upper()]) != field.default
    }
    assert stale == {}, f".env.example value != code default: {stale}"
