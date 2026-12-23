"""scripts/wake.py and scripts/backup.py (audit A-02, A-06)."""

import importlib.util
from pathlib import Path
from types import ModuleType

import httpx
import pytest

SCRIPTS = Path(__file__).resolve().parents[2] / "scripts"


def load(name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, SCRIPTS / f"{name}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


wake = load("wake")
backup = load("backup")


# ---------- wake.py ----------


def client_answering(*responses: object) -> httpx.Client:
    """A client whose GET /health returns the given responses in turn (an exception = raise)."""
    queue = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        item = queue.pop(0) if len(queue) > 1 else queue[0]
        if isinstance(item, Exception):
            raise item
        return item  # type: ignore[return-value]

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_wake_waits_through_a_sleeping_service() -> None:
    client = client_answering(
        httpx.ConnectError("asleep"),
        httpx.Response(503, text="Service waking up"),
        httpx.Response(200, json={"status": "ok", "version": "0.1.0"}),
    )
    sleeps: list[float] = []

    took = wake.wake(client, "https://api", timeout=60, interval=5, sleep=sleeps.append)

    assert took is not None
    assert sleeps == [5, 5]  # two failed attempts, then healthy


def test_wake_gives_up_after_the_timeout() -> None:
    client = client_answering(httpx.Response(503))
    sleeps: list[float] = []

    took = wake.wake(client, "https://api", timeout=0.5, interval=1, sleep=sleeps.append)

    assert took is None
    assert sleeps == []  # the next attempt would already be past the timeout


def test_wake_ignores_a_render_loading_page_with_status_200() -> None:
    client = client_answering(
        httpx.Response(200, text="<html>Loading…</html>"),
        httpx.Response(200, json={"status": "ok"}),
    )
    assert (
        wake.wake(client, "https://api", timeout=60, interval=1, sleep=lambda _: None) is not None
    )


# ---------- backup.py ----------


@pytest.mark.parametrize(
    "url",
    [
        "postgres://u:p%40ss@db.example.com:5433/quiz",
        "postgresql://u:p%40ss@db.example.com:5433/quiz",
        "postgresql+asyncpg://u:p%40ss@db.example.com:5433/quiz",
    ],
)
def test_libpq_env_accepts_every_url_form(url: str) -> None:
    env = backup.libpq_env(url)
    assert env == {
        "PGHOST": "db.example.com",
        "PGPORT": "5433",
        "PGDATABASE": "quiz",
        "PGUSER": "u",
        "PGPASSWORD": "p@ss",  # decoded, never on a command line
    }


def test_libpq_env_keeps_tls_mode_from_either_spelling() -> None:
    assert backup.libpq_env("postgresql://u:p@h/db?sslmode=require")["PGSSLMODE"] == "require"
    assert backup.libpq_env("postgresql+asyncpg://u:p@h/db?ssl=require")["PGSSLMODE"] == "require"
    assert backup.libpq_env("postgresql://u:p@h/db")["PGPORT"] == "5432"


@pytest.mark.parametrize("url", ["mysql://u:p@h/db", "postgresql://h", "not a url"])
def test_libpq_env_rejects_what_is_not_postgres(url: str) -> None:
    with pytest.raises(SystemExit):
        backup.libpq_env(url)


def test_rotate_keeps_the_newest_copies(tmp_path: Path) -> None:
    for stamp in ["20261201-100000", "20261208-100000", "20261215-100000"]:
        (tmp_path / f"quiz-{stamp}.dump").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("not a copy")

    removed = backup.rotate(tmp_path, keep=2)

    assert [p.name for p in removed] == ["quiz-20261201-100000.dump"]
    assert sorted(p.name for p in tmp_path.iterdir()) == [
        "notes.txt",
        "quiz-20261208-100000.dump",
        "quiz-20261215-100000.dump",
    ]
    assert backup.rotate(tmp_path, keep=0) == []  # 0 = keep everything
