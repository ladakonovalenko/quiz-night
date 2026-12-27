"""scripts/make_env.py: a local .env with fresh secrets, safe to run again."""

import importlib.util
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("make_env", ROOT / "scripts" / "make_env.py")
assert spec and spec.loader
make_env = importlib.util.module_from_spec(spec)
spec.loader.exec_module(make_env)

EXAMPLE = (ROOT / ".env.example").read_text(encoding="utf-8")


def values(text: str) -> dict[str, str]:
    return make_env.parse(text)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    (tmp_path / ".env.example").write_text(EXAMPLE, encoding="utf-8")
    return tmp_path


def test_a_new_env_has_random_secrets_and_local_settings(
    repo: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    make_env.main(["--root", str(repo)])
    env = values((repo / ".env").read_text(encoding="utf-8"))
    example = values(EXAMPLE)
    for key in ("JWT_SECRET", "DJANGO_SECRET_KEY", "POSTGRES_PASSWORD"):
        assert env[key] != example.get(key) and len(env[key]) >= 32, key
        assert env[key] not in capsys.readouterr().out  # never printed
    assert (
        env["DATABASE_URL"] == f"postgresql://quiz:{env['POSTGRES_PASSWORD']}@localhost:5432/quiz"
    )
    assert env["ALLOWED_HOSTS"] == "localhost,127.0.0.1"
    assert env["FRONTEND_ORIGIN"] == "http://localhost:5173"
    assert env["COOKIE_SECURE"] == "false"
    assert env["APP_ENV"] == "dev"
    assert env["METRICS_TOKEN"] == ""  # locally /metrics is open to this computer only
    # Everything else as in the example, comments included.
    assert set(env) == set(example)
    assert "# per WebSocket connection" in (repo / ".env").read_text(encoding="utf-8")


def test_two_runs_give_different_secrets(
    repo: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    other = tmp_path_factory.mktemp("other")
    (other / ".env.example").write_text(EXAMPLE, encoding="utf-8")
    make_env.main(["--root", str(repo)])
    make_env.main(["--root", str(other)])
    first = values((repo / ".env").read_text(encoding="utf-8"))
    second = values((other / ".env").read_text(encoding="utf-8"))
    assert first["JWT_SECRET"] != second["JWT_SECRET"]


def test_running_again_keeps_every_value(repo: Path) -> None:
    make_env.main(["--root", str(repo)])
    before = (repo / ".env").read_text(encoding="utf-8")
    make_env.main(["--root", str(repo)])
    assert (repo / ".env").read_text(encoding="utf-8") == before


def test_an_old_env_gets_new_secrets_only_where_it_had_the_placeholders(repo: Path) -> None:
    old = EXAMPLE.replace("POSTGRES_PASSWORD=quiz", "POSTGRES_PASSWORD=my-own-db-pass")
    (repo / ".env").write_text(old, encoding="utf-8")
    make_env.main(["--root", str(repo)])
    env = values((repo / ".env").read_text(encoding="utf-8"))
    assert env["JWT_SECRET"] != "change-me-in-production"
    assert env["DJANGO_SECRET_KEY"] != "dev-only-django-secret-key-change-me"
    # The database password belongs to an existing database volume: never changed.
    assert env["POSTGRES_PASSWORD"] == "my-own-db-pass"
    assert env["ALLOWED_HOSTS"] == "*"  # a choice already made is kept


def test_missing_keys_are_added_from_the_example(repo: Path) -> None:
    (repo / ".env").write_text(
        "APP_ENV=dev\nJWT_SECRET=kept-secret-value-1234567890abcdef\n", encoding="utf-8"
    )
    make_env.main(["--root", str(repo)])
    env = values((repo / ".env").read_text(encoding="utf-8"))
    assert env["JWT_SECRET"] == "kept-secret-value-1234567890abcdef"
    assert set(values(EXAMPLE)) <= set(env)


def test_lan_ip_lets_phones_in_and_is_idempotent(repo: Path) -> None:
    make_env.main(["--root", str(repo), "--lan-ip", "192.168.1.23"])
    make_env.main(["--root", str(repo), "--lan-ip", "192.168.1.23"])
    env = values((repo / ".env").read_text(encoding="utf-8"))
    assert env["ALLOWED_HOSTS"] == "localhost,127.0.0.1,192.168.1.23"
    assert env["FRONTEND_ORIGIN"] == "http://localhost:5173,http://192.168.1.23:5173"


@pytest.mark.parametrize("bad", ["192.168.1", "evil.example", "300.1.1.1", "1.2.3.4,5.6.7.8"])
def test_lan_ip_must_be_an_ipv4_address(repo: Path, bad: str) -> None:
    with pytest.raises(SystemExit):
        make_env.main(["--root", str(repo), "--lan-ip", bad])
    assert not (repo / ".env").exists()


def test_secrets_are_safe_in_urls_and_compose_files() -> None:
    secret = make_env.new_secret()
    assert re.fullmatch(r"[A-Za-z0-9_-]{40,}", secret)


def test_postgres_port_moves_the_container_port_and_the_url_together(repo: Path) -> None:
    make_env.main(["--root", str(repo)])
    make_env.main(["--root", str(repo), "--postgres-port", "5433"])
    env = values((repo / ".env").read_text(encoding="utf-8"))
    assert env["POSTGRES_PORT"] == "5433"
    assert env["DATABASE_URL"].endswith("@localhost:5433/quiz")
    assert f":{env['POSTGRES_PASSWORD']}@" in env["DATABASE_URL"]  # password kept


@pytest.mark.parametrize("bad", ["0", "80", "70000", "abc"])
def test_postgres_port_must_be_a_user_port(repo: Path, bad: str) -> None:
    with pytest.raises(SystemExit):
        make_env.main(["--root", str(repo), "--postgres-port", bad])
