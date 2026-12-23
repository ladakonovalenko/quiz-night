"""scripts/rehearse_import.py: the whole switch-over, rehearsed on a copy of the old database.

A real pg_dump of a FastAPI-era database goes in; the script restores it into a throw-away
database, migrates a second empty one, runs import_legacy --dry-run and then the import, and
drops both databases again. Nothing touches the database the tests use.
"""

import importlib.util
import json
import os
import subprocess
from collections.abc import Iterator
from pathlib import Path

import psycopg
import pytest
from django.conf import settings

from common.security import hash_password

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = Path(__file__).parent / "fixtures" / "legacy_schema.sql"
SOURCE_DB = "rehearsal_test_source"

spec = importlib.util.spec_from_file_location(
    "rehearse_import", ROOT / "scripts" / "rehearse_import.py"
)
assert spec and spec.loader
rehearse = importlib.util.module_from_spec(spec)
spec.loader.exec_module(rehearse)


def _url(database: str) -> str:
    db = settings.DATABASES["default"]
    return f"postgresql://{db['USER']}:{db['PASSWORD']}@{db['HOST']}:{db['PORT']}/{database}"


def _databases() -> set[str]:
    with psycopg.connect(_url("postgres")) as conn:
        return {row[0] for row in conn.execute("SELECT datname FROM pg_database")}


@pytest.fixture
def dump(tmp_path: Path) -> Iterator[Path]:
    """A custom-format pg_dump of an old database: 2 hosts, one finished and one open game."""
    with psycopg.connect(_url("postgres"), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {SOURCE_DB}")
        admin.execute(f"CREATE DATABASE {SOURCE_DB}")
    with psycopg.connect(_url(SOURCE_DB)) as conn:
        conn.execute(SCHEMA.read_text())
        for host_id in (1, 2):
            conn.execute(
                "INSERT INTO hosts (id, email, password_hash, display_name) "
                "VALUES (%s, %s, %s, 'H')",
                (host_id, f"h{host_id}@example.com", hash_password("old-password", 4)),
            )
        conn.execute("INSERT INTO quizzes (id, host_id, title) VALUES (1, 1, 'Q')")
        for game_id, code, status in ((1, "AAAAAA", "finished"), (2, "BBBBBB", "lobby")):
            conn.execute(
                "INSERT INTO games (id, quiz_id, host_id, code, screen_token_hash, status, phase, "
                "leaderboard, last_shown_scores) VALUES (%s, 1, 1, %s, 'h', %s, %s, %s, %s)",
                (game_id, code, status, status, json.dumps([]), json.dumps({})),
            )
    path = tmp_path / "old.dump"
    db = settings.DATABASES["default"]
    env: dict[str, str] = {
        "PGHOST": str(db["HOST"]),
        "PGPORT": str(db["PORT"]),
        "PGUSER": str(db["USER"]),
        "PGPASSWORD": str(db["PASSWORD"]),
        "PATH": os.environ["PATH"],
    }
    subprocess.run(
        ["pg_dump", "--format=custom", "--no-owner", "--file", str(path), SOURCE_DB],
        check=True,
        env=env,
    )
    yield path
    with psycopg.connect(_url("postgres"), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {SOURCE_DB} WITH (FORCE)")


def test_rehearsal_restores_migrates_imports_and_cleans_up(
    dump: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    code = rehearse.rehearse(dump, admin_url=_url("postgres"))
    out = capsys.readouterr().out
    assert code == 0, out
    assert "hosts           2 rows (source 2)" in out
    assert "Unfinished games: 1 (BBBBBB)" in out
    assert "Dry run: every table matches the source" in out
    assert "Import finished: every table matches the source." in out
    assert "REHEARSAL OK" in out
    assert not {rehearse.OLD_DB, rehearse.NEW_DB} & _databases()
    assert "quiz:quiz@" not in out  # the admin URL holds a password: never printed


def test_a_broken_dump_fails_and_still_cleans_up(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    broken = tmp_path / "broken.dump"
    broken.write_bytes(b"not a dump")
    assert rehearse.rehearse(broken, admin_url=_url("postgres")) == 1
    assert "REHEARSAL FAILED" in capsys.readouterr().out
    assert not {rehearse.OLD_DB, rehearse.NEW_DB} & _databases()
