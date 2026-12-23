"""Copies all data from the FastAPI-era database into this (Django) database.

    python manage.py import_legacy --source "postgresql://user:pass@host:5432/old_db"

The table and column names are the same in both schemas, so rows are copied as they
are, ids included (links between tables stay valid). Hosts keep their bcrypt password
hashes and can log in with their old passwords. Afterwards the id sequences are moved
past the highest imported id.

Safe by default: refuses to import into a database that already has hosts, and runs in
one transaction (all or nothing). The source database is only read.
"""

import json
from typing import Any

import psycopg
from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction

from accounts.models import Host

# Parents before children (foreign keys). Columns present in both schemas.
TABLES: list[tuple[str, list[str]]] = [
    ("hosts", ["id", "email", "password_hash", "display_name", "created_at"]),
    (
        "quizzes",
        [
            "id",
            "host_id",
            "title",
            "description",
            "default_answer_time_sec",
            "similarity_threshold",
            "created_at",
            "updated_at",
        ],
    ),
    ("rounds", ["id", "quiz_id", "position", "title"]),
    (
        "questions",
        [
            "id",
            "round_id",
            "position",
            "text",
            "correct_answer",
            "accepted_variants",
            "answer_time_sec",
            "points",
            "explanation",
        ],
    ),
    (
        "games",
        [
            "id",
            "quiz_id",
            "host_id",
            "code",
            "screen_token_hash",
            "status",
            "venue_name",
            "created_at",
            "started_at",
            "finished_at",
            "state_version",
            "phase",
            "question_index",
            "question_started_at",
            "question_ends_at",
            "quiz_snapshot",
            "groups",
            "leaderboard",
            "last_shown_scores",
        ],
    ),
    ("teams", ["id", "game_id", "name", "name_key", "token_hash", "joined_at"]),
    (
        "answers",
        [
            "id",
            "game_id",
            "question_id",
            "team_id",
            "raw_text",
            "normalized_text",
            "submitted_at",
            "is_correct",
            "points_awarded",
            "judged_at",
        ],
    ),
]
JSON_COLUMNS = {"quiz_snapshot", "groups", "leaderboard", "last_shown_scores"}
BATCH = 500


class Command(BaseCommand):
    help = "Import all data from the FastAPI-era database (read-only on the source)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--source", required=True, help="PostgreSQL URL of the old database")

    def handle(self, *args: Any, **options: Any) -> None:
        if Host.objects.exists():
            raise CommandError("This database already has hosts: import only into an empty one.")
        source_url = options["source"].replace("postgresql+asyncpg://", "postgresql://")
        try:
            source = psycopg.connect(source_url)
        except psycopg.Error as error:
            # The URL holds a password: never print it.
            raise CommandError(
                f"Cannot connect to the source database: {type(error).__name__}"
            ) from None
        counts: dict[str, int] = {}
        with source, transaction.atomic():
            source.read_only = True
            for table, columns in TABLES:
                counts[table] = self._copy(source, table, columns)
            self._move_sequences()
        for table, count in counts.items():
            self.stdout.write(f"{table:10} {count:6} rows")
        self.stdout.write(self.style.SUCCESS("Import finished."))

    def _copy(self, source: psycopg.Connection[Any], table: str, columns: list[str]) -> int:
        column_list = ", ".join(columns)
        placeholders = ", ".join(
            "%s::jsonb" if column in JSON_COLUMNS else "%s" for column in columns
        )
        extra_columns, extra_values = "", ""
        if table == "hosts":  # Django user flags; old hosts are plain hosts
            extra_columns = ", is_active, is_staff, is_superuser"
            extra_values = ", TRUE, TRUE, FALSE"
        insert = (
            f"INSERT INTO {table} ({column_list}{extra_columns}) "
            f"VALUES ({placeholders}{extra_values})"
        )
        total = 0
        with source.cursor() as reader, connection.cursor() as writer:
            reader.execute(f"SELECT {column_list} FROM {table} ORDER BY id")
            while rows := reader.fetchmany(BATCH):
                writer.executemany(insert, [self._jsonify(columns, row) for row in rows])
                total += len(rows)
        return total

    @staticmethod
    def _jsonify(columns: list[str], row: tuple[Any, ...]) -> tuple[Any, ...]:
        return tuple(
            json.dumps(value) if column in JSON_COLUMNS and value is not None else value
            for column, value in zip(columns, row, strict=True)
        )

    @staticmethod
    def _move_sequences() -> None:
        with connection.cursor() as cursor:
            for table, _ in TABLES:
                cursor.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "
                    f"COALESCE((SELECT MAX(id) FROM {table}), 0) + 1, false)"
                )
