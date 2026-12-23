import pytest
from pydantic import ValidationError

from common.app_settings import AppSettings, database_config

STRONG = "x" * 40


def test_prod_refuses_default_secrets() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET must be set"):
        AppSettings(_env_file=None, app_env="prod", django_secret_key=STRONG)
    with pytest.raises(ValidationError, match="DJANGO_SECRET_KEY must be set"):
        AppSettings(_env_file=None, app_env="prod", jwt_secret=STRONG)


def test_prod_refuses_short_secrets() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        AppSettings(_env_file=None, app_env="prod", jwt_secret="short", django_secret_key=STRONG)


def test_prod_accepts_strong_secrets() -> None:
    s = AppSettings(_env_file=None, app_env="prod", jwt_secret=STRONG, django_secret_key=STRONG)
    assert s.app_env == "prod"


@pytest.mark.parametrize(
    "url",
    [
        "postgres://u:p%40ss@db.example:6543/quiz?sslmode=require",
        "postgresql://u:p%40ss@db.example:6543/quiz?sslmode=require",
        "postgresql+asyncpg://u:p%40ss@db.example:6543/quiz?ssl=require",
    ],
)
def test_database_url_forms(url: str) -> None:
    config = database_config(url)
    assert config["ENGINE"] == "django.db.backends.postgresql"
    assert (config["NAME"], config["USER"], config["PASSWORD"]) == ("quiz", "u", "p@ss")
    assert (config["HOST"], config["PORT"]) == ("db.example", "6543")
    assert config["OPTIONS"] == {"sslmode": "require"}


def test_database_pool_bounds_connections_per_process() -> None:
    url = "postgresql://u:p@h:5432/quiz"
    pooled = database_config(url, pool_size=7)
    assert pooled["OPTIONS"] == {"pool": {"min_size": 1, "max_size": 7, "timeout": 10}}
    assert pooled["CONN_MAX_AGE"] == 0  # Django refuses persistent connections with a pool
    plain = database_config(url)
    assert plain["OPTIONS"] == {} and plain["CONN_MAX_AGE"] == 0


def test_database_url_must_be_postgres() -> None:
    with pytest.raises(ValueError, match="PostgreSQL"):
        database_config("mysql://u:p@h/db")


def test_origin_lists() -> None:
    s = AppSettings(_env_file=None, frontend_origin=" http://a/ , http://b ", allowed_hosts="x, y")
    assert s.frontend_origins == ["http://a", "http://b"]
    assert s.allowed_host_list == ["x", "y"]
