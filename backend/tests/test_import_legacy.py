"""import_legacy copies a FastAPI-era database into the Django schema."""

import json
from collections.abc import Iterator
from io import StringIO
from pathlib import Path

import psycopg
import pytest
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import CommandError

from accounts.models import Host
from common.security import hash_password
from games.models import Answer, Game, Team
from quizzes.models import Question, Quiz

SCHEMA = Path(__file__).parent / "fixtures" / "legacy_schema.sql"
LEGACY_DB = "legacy_import_test"


def _admin_url(database: str) -> str:
    db = settings.DATABASES["default"]
    return f"postgresql://{db['USER']}:{db['PASSWORD']}@{db['HOST']}:{db['PORT']}/{database}"


@pytest.fixture
def legacy_url() -> Iterator[str]:
    """A throw-away database with the old schema and one finished game."""
    with psycopg.connect(_admin_url("postgres"), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {LEGACY_DB}")
        admin.execute(f"CREATE DATABASE {LEGACY_DB}")
    url = _admin_url(LEGACY_DB)
    with psycopg.connect(url) as conn:
        conn.execute(SCHEMA.read_text())
        conn.execute(
            "INSERT INTO hosts (id, email, password_hash, display_name) VALUES (7, %s, %s, %s)",
            ("old@example.com", hash_password("old-password", 4), "Стара ведуча"),
        )
        conn.execute("INSERT INTO quizzes (id, host_id, title) VALUES (3, 7, 'Архів')")
        conn.execute("INSERT INTO rounds (id, quiz_id, position, title) VALUES (4, 3, 1, 'Р')")
        conn.execute(
            "INSERT INTO questions (id, round_id, position, text, correct_answer, "
            "accepted_variants) VALUES (5, 4, 1, '?', 'Франко', '{\"І. Франко\"}')"
        )
        conn.execute(
            "INSERT INTO games (id, quiz_id, host_id, code, screen_token_hash, status, phase, "
            "state_version, leaderboard, last_shown_scores) VALUES "
            "(9, 3, 7, 'K7MP4Q', 'h', 'finished', 'finished', 12, %s, %s)",
            (json.dumps([{"team_id": 11, "score": 1}]), json.dumps({"11": 1})),
        )
        conn.execute(
            "INSERT INTO teams (id, game_id, name, name_key, token_hash) "
            "VALUES (11, 9, 'Котики', 'котики', 't')"
        )
        conn.execute(
            "INSERT INTO answers (id, game_id, question_id, team_id, raw_text, normalized_text, "
            "is_correct, points_awarded) VALUES (13, 9, 5, 11, 'Франко', 'франко', TRUE, 1)"
        )
    yield url
    with psycopg.connect(_admin_url("postgres"), autocommit=True) as admin:
        admin.execute(f"DROP DATABASE IF EXISTS {LEGACY_DB} WITH (FORCE)")


@pytest.mark.django_db(transaction=True)
def test_import_copies_everything_and_keeps_ids_and_passwords(legacy_url: str) -> None:
    out = StringIO()
    call_command("import_legacy", source=legacy_url.replace("postgresql", "postgres"), stdout=out)
    assert "answers         1 rows" in out.getvalue()

    host = Host.objects.get(id=7)
    assert host.check_password("old-password") and host.is_staff and not host.is_superuser
    assert Quiz.objects.get(id=3).title == "Архів"
    assert Question.objects.get(id=5).accepted_variants == ["І. Франко"]
    game = Game.objects.get(id=9)
    assert (game.state_version, game.last_shown_scores) == (12, {"11": 1})
    assert game.leaderboard == [{"team_id": 11, "score": 1}] and game.groups == []
    assert Team.objects.get(id=11).name == "Котики"
    assert Answer.objects.get(id=13).is_correct is True

    # Sequences moved past the imported ids: new rows do not collide.
    new = Host.objects.create_user("new@example.com", "password1", display_name="N")
    assert new.id == 8


@pytest.mark.django_db(transaction=True)
def test_import_refuses_a_database_that_has_hosts(legacy_url: str) -> None:
    Host.objects.create_user("someone@example.com", "password1", display_name="S")
    with pytest.raises(CommandError, match="already has hosts"):
        call_command("import_legacy", source=legacy_url)


@pytest.mark.django_db
def test_connection_error_does_not_print_the_url() -> None:
    secret = "s3cr3t-pass"
    with pytest.raises(CommandError) as error:
        call_command("import_legacy", source=f"postgresql://quiz:{secret}@127.0.0.1:1/x")
    assert secret not in str(error.value)


@pytest.mark.django_db(transaction=True)
def test_dry_run_checks_everything_and_leaves_the_database_empty(legacy_url: str) -> None:
    sequence_before = _host_sequence()
    out = StringIO()
    call_command("import_legacy", source=legacy_url, dry_run=True, stdout=out)
    text = out.getvalue()
    assert "answers         1 rows (source 1)" in text
    assert "Dry run: every table matches the source; nothing was written." in text
    assert not Host.objects.exists() and not Game.objects.exists()
    # Sequences are not transactional in Postgres: a dry run must not move them.
    assert _host_sequence() == sequence_before


def _host_sequence() -> tuple[int, bool]:
    from django.db import connection

    with connection.cursor() as cursor:
        cursor.execute("SELECT pg_get_serial_sequence('hosts', 'id')")
        (name,) = cursor.fetchone()
        cursor.execute(f"SELECT last_value, is_called FROM {name}")  # noqa: S608
        last_value, is_called = cursor.fetchone()
    return int(last_value), bool(is_called)


@pytest.mark.django_db(transaction=True)
def test_the_report_names_unfinished_games_and_unknown_password_hashes(legacy_url: str) -> None:
    with psycopg.connect(legacy_url) as conn:
        conn.execute(
            "UPDATE games SET status = 'in_progress', phase = 'question_active' WHERE id = 9"
        )
        conn.execute("UPDATE hosts SET password_hash = 'plain-text' WHERE id = 7")
    out = StringIO()
    call_command("import_legacy", source=legacy_url, dry_run=True, stdout=out)
    text = out.getvalue()
    assert "Unfinished games: 1 (K7MP4Q)" in text
    assert "Hosts whose password will not work: 1 (old@example.com)" in text


@pytest.mark.django_db(transaction=True)
def test_a_real_import_also_compares_counts(legacy_url: str) -> None:
    out = StringIO()
    call_command("import_legacy", source=legacy_url, stdout=out)
    assert "Import finished: every table matches the source." in out.getvalue()
    assert "Unfinished games: 0" in out.getvalue()
    assert "Hosts whose password will not work: 0" in out.getvalue()


@pytest.mark.django_db(transaction=True)
def test_the_source_can_come_from_the_environment(
    legacy_url: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The URL holds a password: from a variable it is not on the command line."""
    monkeypatch.setenv("LEGACY_DATABASE_URL", legacy_url)
    out = StringIO()
    call_command("import_legacy", dry_run=True, stdout=out)
    assert "Dry run: every table matches the source" in out.getvalue()


@pytest.mark.django_db
def test_without_a_source_it_says_how_to_give_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("LEGACY_DATABASE_URL", raising=False)
    with pytest.raises(CommandError, match="LEGACY_DATABASE_URL"):
        call_command("import_legacy")
