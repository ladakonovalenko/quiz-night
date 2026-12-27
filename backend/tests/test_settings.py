import pytest
from pydantic import ValidationError

from common.app_settings import AppSettings, database_config

STRONG = "x" * 40


@pytest.mark.usefixtures("no_app_env")
def test_prod_refuses_default_secrets() -> None:
    with pytest.raises(ValidationError, match="JWT_SECRET must be set"):
        AppSettings(_env_file=None, app_env="prod", django_secret_key=STRONG)
    with pytest.raises(ValidationError, match="DJANGO_SECRET_KEY must be set"):
        AppSettings(_env_file=None, app_env="prod", jwt_secret=STRONG)


def test_prod_refuses_short_secrets() -> None:
    with pytest.raises(ValidationError, match="at least 32"):
        AppSettings(_env_file=None, app_env="prod", jwt_secret="short", django_secret_key=STRONG)


PROD_PLACES = {
    "allowed_hosts": "api.example.com",
    "database_url": "postgresql://u:p@db.example:5432/quiz",
    "frontend_origin": "https://quiz.example.com",
}


def test_prod_accepts_strong_secrets() -> None:
    s = AppSettings(
        _env_file=None, app_env="prod", jwt_secret=STRONG, django_secret_key=STRONG, **PROD_PLACES
    )
    assert s.app_env == "prod"


def test_prod_needs_its_addresses_set_explicitly(monkeypatch: pytest.MonkeyPatch) -> None:
    """Defaults (any host, a local database, a localhost frontend) are for development;
    in production a forgotten variable must stop the start, not run wrong (audit S-06)."""
    for name in ("ALLOWED_HOSTS", "DATABASE_URL", "FRONTEND_ORIGIN", "REDIS_URL"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError) as error:
        AppSettings(_env_file=None, app_env="prod", jwt_secret=STRONG, django_secret_key=STRONG)
    message = str(error.value)
    for name in ("ALLOWED_HOSTS", "DATABASE_URL", "FRONTEND_ORIGIN"):
        assert name in message
    # Redis is required only when games live there.
    with pytest.raises(ValidationError, match="REDIS_URL"):
        AppSettings(
            _env_file=None,
            app_env="prod",
            jwt_secret=STRONG,
            django_secret_key=STRONG,
            state_store="redis",
            **PROD_PLACES,
        )


def test_on_render_the_service_address_is_the_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Render sets RENDER_EXTERNAL_HOSTNAME on every web service; the app and the API share
    that one site (D-68), so it is the allowed host and the origin unless they are set."""
    for name in ("ALLOWED_HOSTS", "FRONTEND_ORIGIN"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "quiz-night-ab12.onrender.com")
    common = {
        "_env_file": None,
        "app_env": "prod",
        "jwt_secret": STRONG,
        "django_secret_key": STRONG,
        "database_url": PROD_PLACES["database_url"],
    }
    s = AppSettings(**common)  # type: ignore[arg-type]
    assert s.allowed_host_list == ["quiz-night-ab12.onrender.com"]
    assert s.frontend_origins == ["https://quiz-night-ab12.onrender.com"]
    # Set explicitly (a custom domain), they win.
    s = AppSettings(
        **common,
        allowed_hosts="quiz.example.com",  # type: ignore[arg-type]
        frontend_origin="https://quiz.example.com",
    )
    assert s.allowed_host_list == ["quiz.example.com"]
    assert s.frontend_origins == ["https://quiz.example.com"]
    # Outside Render nothing changes: still required.
    monkeypatch.delenv("RENDER_EXTERNAL_HOSTNAME")
    with pytest.raises(ValidationError, match="ALLOWED_HOSTS"):
        AppSettings(**common)  # type: ignore[arg-type]


def test_prod_settings_pass_djangos_deploy_check() -> None:
    """`manage.py check --deploy` with production settings: no warnings (audit S-04)."""
    import os
    import secrets
    import subprocess
    import sys
    from pathlib import Path

    env = {
        "PATH": os.environ.get("PATH", ""),
        "APP_ENV": "prod",
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "JWT_SECRET": secrets.token_urlsafe(48),
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(48),
        "ALLOWED_HOSTS": "api.example.com",
        # A reachable database: some checks query it. No pool for a one-off command.
        "DATABASE_URL": os.environ.get(
            "DATABASE_URL", "postgresql://quiz:quiz@localhost:5432/quiz"
        ).replace("+asyncpg", ""),
        "DB_POOL_SIZE": "0",
        "FRONTEND_ORIGIN": "https://quiz.example.com",
    }
    result = subprocess.run(
        [sys.executable, "manage.py", "check", "--deploy", "--fail-level", "WARNING"],
        cwd=Path(__file__).resolve().parents[1],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr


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
    assert config["OPTIONS"] == {"sslmode": "require", "connect_timeout": 3}


def test_database_pool_bounds_connections_per_process() -> None:
    url = "postgresql://u:p@h:5432/quiz"
    pooled = database_config(url, pool_size=7)
    assert pooled["OPTIONS"] == {
        "connect_timeout": 3,
        "pool": {"min_size": 1, "max_size": 7, "timeout": 3.0},
    }
    assert pooled["CONN_MAX_AGE"] == 0  # Django refuses persistent connections with a pool
    plain = database_config(url)
    assert plain["OPTIONS"] == {"connect_timeout": 3} and plain["CONN_MAX_AGE"] == 0


def test_database_waits_are_short_so_errors_come_fast() -> None:
    """R-02: with Postgres down a command fails after ~3 s, not 10 (pool) or forever
    (a connection attempt to a host that does not answer)."""
    config = database_config("postgresql://u:p@h/quiz", pool_size=5, timeout=2.5)
    assert config["OPTIONS"] == {
        "connect_timeout": 3,  # libpq takes whole seconds: rounded up
        "pool": {"min_size": 1, "max_size": 5, "timeout": 2.5},
    }
    assert AppSettings().db_timeout_seconds == 3.0
    assert AppSettings().redis_timeout_seconds == 3.0


def test_database_url_must_be_postgres() -> None:
    with pytest.raises(ValueError, match="PostgreSQL"):
        database_config("mysql://u:p@h/db")


def test_origin_lists() -> None:
    s = AppSettings(_env_file=None, frontend_origin=" http://a/ , http://b ", allowed_hosts="x, y")
    assert s.frontend_origins == ["http://a", "http://b"]
    assert s.allowed_host_list == ["x", "y"]


def test_a_settings_error_never_shows_the_values() -> None:
    """Startup errors go to the hosting logs: names and reasons only, no part of a secret."""
    with pytest.raises(ValidationError) as error:
        AppSettings(
            _env_file=None,
            app_env="prod",
            jwt_secret="jwt-secret-AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA",
            django_secret_key="short-django-BBBBBBB",
            database_url="postgresql://u:db-password-CCCCCCCC@h/db",
        )
    text = str(error.value)
    assert "DJANGO_SECRET_KEY must be at least 32" in text
    for fragment in ("AAAA", "BBBB", "CCCC", "db-password", "jwt-secret", "short-django"):
        assert fragment not in text, fragment


def test_every_production_problem_is_reported_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in ("ALLOWED_HOSTS", "DATABASE_URL", "FRONTEND_ORIGIN", "RENDER_EXTERNAL_HOSTNAME"):
        monkeypatch.delenv(name, raising=False)
    with pytest.raises(ValidationError) as error:
        AppSettings(_env_file=None, app_env="prod", jwt_secret="short")
    text = str(error.value)
    for part in ("JWT_SECRET must be at least 32", "DJANGO_SECRET_KEY must be set", "DATABASE_URL"):
        assert part in text, part


def test_a_fresh_env_copied_from_the_example_loads() -> None:
    """setup_local.ps1 copies .env.example to .env: every line of it must be accepted
    (an empty COOKIE_SECURE= stopped Django from starting on a fresh checkout)."""
    from pathlib import Path

    example = Path(__file__).resolve().parents[2] / ".env.example"
    settings = AppSettings(_env_file=example)  # type: ignore[call-arg]
    assert settings.cookie_secure is None


def test_database_url_with_a_unix_socket_host() -> None:
    """Cloud SQL on Cloud Run: the socket directory comes as ?host=/cloudsql/<instance>."""
    url = "postgresql://quiz:p%40ss@/quiz?host=/cloudsql/proj:europe-west1:quiz-db"
    config = database_config(url)
    assert config["HOST"] == "/cloudsql/proj:europe-west1:quiz-db"
    assert (config["NAME"], config["USER"], config["PASSWORD"]) == ("quiz", "quiz", "p@ss")
    assert "host" not in config["OPTIONS"]  # type: ignore[operator]


def test_tests_do_not_depend_on_the_developers_allowed_hosts() -> None:
    """scripts/make_env.py writes ALLOWED_HOSTS=localhost,127.0.0.1 into a developer's
    .env; the suite must still pass there (it calls the app as http://test)."""
    import os
    import subprocess
    import sys
    from urllib.parse import urlsplit, urlunsplit

    from django.conf import settings

    # Its own database: the child pytest creates and drops test_<name>, and must not
    # drop this run's test database.
    url = urlsplit(settings.APP.database_url)
    own_db = urlunsplit(url._replace(path=url.path.rstrip("/") + "_hosts_probe"))
    env = {**os.environ, "ALLOWED_HOSTS": "localhost,127.0.0.1", "DATABASE_URL": own_db}
    probe = "tests/api/test_auth.py::test_register_returns_the_host_and_sets_cookies"
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--no-cov", probe],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout[-2000:]
