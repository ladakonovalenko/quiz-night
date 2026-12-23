"""scripts/restore_dump.py: a dump file becomes a database import_legacy can read.

For the plan where the old free database is deleted before the new one exists: the data
then lives only in the dump, and the import reads it from a local throw-away Postgres.
"""

import importlib.util
import json
import os
import subprocess
from collections.abc import Iterator
from io import StringIO
from pathlib import Path

import psycopg
import pytest
from django.conf import settings
from django.core.management import call_command

from accounts.models import Host
from common.security import hash_password
from games.models import Answer

ROOT = Path(__file__).resolve().parents[2]
SCHEMA = Path(__file__).parent / "fixtures" / "legacy_schema.sql"
SOURCE, TARGET = "restore_test_source", "restore_test_target"

spec = importlib.util.spec_from_file_location("restore_dump", ROOT / "scripts" / "restore_dump.py")
assert spec and spec.loader
restore_dump = importlib.util.module_from_spec(spec)
spec.loader.exec_module(restore_dump)


def _url(database: str) -> str:
    db = settings.DATABASES["default"]
    return f"postgresql://{db['USER']}:{db['PASSWORD']}@{db['HOST']}:{db['PORT']}/{database}"


@pytest.fixture
def dump(tmp_path: Path) -> Iterator[Path]:
    with psycopg.connect(_url("postgres"), autocommit=True) as admin:
        for name in (SOURCE, TARGET):
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        admin.execute(f"CREATE DATABASE {SOURCE}")
    with psycopg.connect(_url(SOURCE)) as conn:
        conn.execute(SCHEMA.read_text())
        conn.execute(
            "INSERT INTO hosts (id, email, password_hash, display_name) VALUES (3, %s, %s, 'H')",
            ("old@example.com", hash_password("old-password", 4)),
        )
        conn.execute("INSERT INTO quizzes (id, host_id, title) VALUES (1, 3, 'Q')")
        conn.execute("INSERT INTO rounds (id, quiz_id, position, title) VALUES (1, 1, 1, 'R')")
        conn.execute(
            "INSERT INTO questions (id, round_id, position, text, correct_answer, "
            "accepted_variants) VALUES (1, 1, 1, '?', 'A', '{}')"
        )
        conn.execute(
            "INSERT INTO games (id, quiz_id, host_id, code, screen_token_hash, status, phase, "
            "leaderboard, last_shown_scores) VALUES (1, 1, 3, 'AAAAAA', 'h', 'finished', "
            "'finished', %s, %s)",
            (json.dumps([]), json.dumps({})),
        )
        conn.execute(
            "INSERT INTO teams (id, game_id, name, name_key, token_hash) "
            "VALUES (1, 1, 'T', 't', 'x')"
        )
        conn.execute(
            "INSERT INTO answers (id, game_id, question_id, team_id, raw_text, normalized_text, "
            "is_correct, points_awarded) VALUES (1, 1, 1, 1, 'A', 'a', TRUE, 1)"
        )
    db = settings.DATABASES["default"]
    env = {
        **os.environ,
        "PGHOST": str(db["HOST"]),
        "PGPORT": str(db["PORT"]),
        "PGUSER": str(db["USER"]),
        "PGPASSWORD": str(db["PASSWORD"]),
    }
    path = tmp_path / "old.dump"
    subprocess.run(
        ["pg_dump", "--format=custom", "--no-owner", "--file", str(path), SOURCE],
        check=True,
        env=env,
    )
    with psycopg.connect(_url("postgres"), autocommit=True) as admin:  # the old base is gone
        admin.execute(f"DROP DATABASE {SOURCE} WITH (FORCE)")
    yield path
    with psycopg.connect(_url("postgres"), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {TARGET} WITH (FORCE)")


@pytest.mark.django_db(transaction=True)
def test_a_dump_restores_and_imports(
    dump: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    url = restore_dump.restore_dump(dump, _url("postgres"), TARGET)
    assert url.endswith(f"/{TARGET}")
    out = capsys.readouterr().out
    assert "7 of 7 tables that import_legacy reads" in out
    assert "quiz:quiz@" not in out  # the URL holds a password: never printed
    monkeypatch.setenv("LEGACY_DATABASE_URL", url)
    out = StringIO()
    call_command("import_legacy", stdout=out)
    assert "answers         1 rows (source 1)" in out.getvalue()
    assert Host.objects.get(id=3).check_password("old-password")
    assert Answer.objects.count() == 1


def test_a_broken_dump_is_refused(tmp_path: Path) -> None:
    broken = tmp_path / "broken.dump"
    broken.write_bytes(b"not a dump")
    with pytest.raises(restore_dump.RestoreFailed):
        restore_dump.restore_dump(broken, _url("postgres"), TARGET)
    with psycopg.connect(_url("postgres")) as admin:
        names = {r[0] for r in admin.execute("SELECT datname FROM pg_database")}
    assert TARGET not in names  # nothing half-restored left behind


def test_a_dump_restores_into_an_existing_empty_database(
    dump: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Rollback of plan A: the dump goes back into a new (empty) Render database, whose
    URL comes from a variable; the database itself is not dropped or created."""
    with psycopg.connect(_url("postgres"), autocommit=True) as admin:
        admin.execute(f"CREATE DATABASE {TARGET}")
    restore_dump.restore_into(dump, _url(TARGET))
    out = capsys.readouterr().out
    assert "7 of 7 tables" in out and "quiz:quiz@" not in out
    with psycopg.connect(_url(TARGET)) as conn:
        assert conn.execute("SELECT count(*) FROM answers").fetchone() == (1,)
    # Not empty any more: a second restore is refused instead of mixing data.
    with pytest.raises(restore_dump.RestoreFailed, match="not empty"):
        restore_dump.restore_into(dump, _url(TARGET))
