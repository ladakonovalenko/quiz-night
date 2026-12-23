"""Restores a dump of the old database into a local throw-away database for the import.

    python scripts/restore_dump.py backups/quiz-20261223-120000.dump

For the plan where the old (free) database is deleted before the new one is created:
the data then lives only in the dump. This restores it into `qn_dump_source` on a
PostgreSQL you control (REDUMP_ADMIN_URL, by default the container predeploy.ps1 starts
on port 55433), checks that the tables import_legacy reads are there, and prints the
database's name. predeploy.ps1 -Import -Dump does all of it and builds the
local LEGACY_DATABASE_URL itself (a throw-away password, never the production one).
"""

import argparse
import os
import sys
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from rehearse_import import StepFailed, drop, recreate, restore, with_database  # noqa: E402

DATABASE = "qn_dump_source"
DEFAULT_ADMIN_URL = "postgresql://postgres:restore@localhost:55433/postgres"
NEEDED = ["hosts", "quizzes", "rounds", "questions", "games", "teams", "answers"]


class RestoreFailed(Exception):
    pass


def restore_dump(dump: Path, admin_url: str, database: str = DATABASE) -> str:
    """Restores `dump` into `database` (created anew); returns its URL."""
    recreate(admin_url, database)
    try:
        restore(dump, admin_url, database)
        url = with_database(admin_url, database)
        with psycopg.connect(url) as conn:
            rows = conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            ).fetchall()
        found = {name for (name,) in rows}
        missing = [name for name in NEEDED if name not in found]
        if missing:
            raise RestoreFailed(f"the dump has no table(s): {', '.join(missing)}")
    except (StepFailed, RestoreFailed, psycopg.Error) as error:
        drop(admin_url, database)  # nothing half-restored left behind
        message = str(error).replace(admin_url, "<admin url>")
        raise RestoreFailed(message) from None
    print(f"Restored {dump.name}: {len(NEEDED)} of {len(NEEDED)} tables that import_legacy reads.")
    return url


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("dump", type=Path)
    args = parser.parse_args()
    if not args.dump.is_file():
        print(f"No such file: {args.dump}")
        return 1
    admin_url = os.environ.get("REDUMP_ADMIN_URL") or DEFAULT_ADMIN_URL
    try:
        restore_dump(args.dump, admin_url)
    except RestoreFailed as error:
        print(f"RESTORE FAILED: {error}")
        return 1
    print(f"RESTORE OK: database {DATABASE}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
