"""Fills an EMPTY database with realistic data for EXPLAIN (docs/SQL_GUIDE.md).

    DATABASE_URL=postgresql://…/quiz_bench python manage.py migrate
    DATABASE_URL=postgresql://…/quiz_bench python manage.py bench_seed

Deterministic (the same rows every time), so plans and timings can be repeated:
150 hosts, 450 quizzes × 3 rounds × 10 questions, 1 200 games (one busy host has 300,
like a bar that runs a quiz every week for years; 1 180 finished, 12 in progress,
8 in the lobby), 20 teams per game, 30 answers per team: 715 200 answers (lobbies
have none).
Generated in SQL (generate_series), about a minute. Never run it on production:
it refuses a database that already has hosts.
"""

from typing import Any

from django.core.management.base import BaseCommand, CommandError, CommandParser
from django.db import connection, transaction

from accounts.models import Host

SQL = """
SELECT setseed(0.42);

INSERT INTO hosts (id, email, password_hash, display_name, created_at,
                   is_active, is_staff, is_superuser)
SELECT h, 'host' || h || '@example.com', '!', 'Host ' || h,
       now() - interval '3 years', true, false, false
FROM generate_series(1, %(hosts)s) h;

INSERT INTO quizzes (id, host_id, title, default_answer_time_sec, similarity_threshold,
                     created_at, updated_at)
SELECT q, 1 + (q - 1) %% %(hosts)s, 'Quiz ' || q, 30, 85,
       now() - interval '3 years', now() - interval '3 years'
FROM generate_series(1, %(quizzes)s) q;

INSERT INTO rounds (id, quiz_id, position, title)
SELECT r, 1 + (r - 1) / 3, 1 + (r - 1) %% 3, 'Round'
FROM generate_series(1, %(quizzes)s * 3) r;

INSERT INTO questions (id, round_id, position, text, correct_answer, accepted_variants, points)
SELECT q, 1 + (q - 1) / 10, 1 + (q - 1) %% 10, 'Question ' || q, 'answer ' || (q %% 7),
       '{}', 1
FROM generate_series(1, %(quizzes)s * 30) q;

-- Games: the first %(busy)s belong to host 1 (its quizzes are 1, 151, 301);
-- the rest are spread over all hosts. Newest ids are the youngest games.
INSERT INTO games (id, quiz_id, host_id, code, screen_token_hash, status, phase,
                   created_at, started_at, finished_at, state_version, question_index,
                   groups, leaderboard, last_shown_scores)
SELECT g,
       CASE WHEN g <= %(busy)s THEN 1 + ((g - 1) %% 3) * %(hosts)s
            ELSE 1 + (g - 1) %% %(quizzes)s END,
       CASE WHEN g <= %(busy)s THEN 1 ELSE 1 + (g - 1) %% %(hosts)s END,
       upper(substr(md5(g::text), 1, 6)), 'h',
       CASE WHEN g > %(games)s - 8 THEN 'lobby'
            WHEN g > %(games)s - 20 THEN 'in_progress' ELSE 'finished' END,
       CASE WHEN g > %(games)s - 8 THEN 'lobby'
            WHEN g > %(games)s - 20 THEN 'question_active' ELSE 'finished' END,
       now() - (%(games)s - g) * interval '18 hours',
       now() - (%(games)s - g) * interval '18 hours' + interval '5 minutes',
       CASE WHEN g > %(games)s - 20 THEN NULL
            ELSE now() - (%(games)s - g) * interval '18 hours' + interval '2 hours' END,
       30, 29, '[]', '[]', '{}'
FROM generate_series(1, %(games)s) g;

INSERT INTO teams (id, game_id, name, name_key, token_hash, joined_at)
SELECT t, 1 + (t - 1) / 20, 'Team ' || t, 'team ' || t, md5('team' || t),
       now() - (%(games)s - (1 + (t - 1) / 20)) * interval '18 hours'
FROM generate_series(1, %(games)s * 20) t;

-- 30 answers per team (one per question of its game's quiz); lobby games have none.
INSERT INTO answers (id, game_id, question_id, team_id, raw_text, normalized_text,
                     submitted_at, is_correct, points_awarded)
SELECT row_number() OVER (), g.id, (g.quiz_id - 1) * 30 + n, t.id,
       'answer ' || ((t.id + n) %% 9), 'answer ' || ((t.id + n) %% 9),
       g.started_at + n * interval '1 minute', random() < 0.5,
       (random() < 0.5)::int
FROM games g
JOIN teams t ON t.game_id = g.id
CROSS JOIN generate_series(1, 30) n
WHERE g.status <> 'lobby';
"""

SEQUENCES = ["hosts", "quizzes", "rounds", "questions", "games", "teams", "answers"]


class Command(BaseCommand):
    help = "Fill an empty database with deterministic benchmark data (for EXPLAIN)."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--games", type=int, default=1200)
        parser.add_argument("--hosts", type=int, default=150)

    def handle(self, *args: Any, **options: Any) -> None:
        if Host.objects.exists():
            raise CommandError("The database already has hosts: bench_seed fills only empty ones.")
        params = {
            "games": options["games"],
            "hosts": options["hosts"],
            "quizzes": options["hosts"] * 3,
            "busy": options["games"] // 4,
        }
        with transaction.atomic(), connection.cursor() as cursor:
            cursor.execute(SQL, params)
            for table in SEQUENCES:
                cursor.execute(
                    f"SELECT setval(pg_get_serial_sequence('{table}', 'id'), "  # noqa: S608
                    f"(SELECT max(id) FROM {table}))"
                )
        with connection.cursor() as cursor:
            cursor.execute("VACUUM ANALYZE")
            counts = []
            for table in SEQUENCES:
                cursor.execute(f"SELECT count(*) FROM {table}")  # noqa: S608
                row = cursor.fetchone()
                counts.append(f"{table} {row[0] if row else 0}")
        self.stdout.write(self.style.SUCCESS("Seeded: " + ", ".join(counts)))
