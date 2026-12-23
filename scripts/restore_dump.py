"""Restores a dump of the old database into a local throw-away database for the import.

    python scripts/restore_dump.py backups/quiz-20261223-120000.dump

For the plan where the old (free) database is deleted before the new one is created:
the data then lives only in the dump. This restores it into `qn_dump_source` on a
PostgreSQL you control (REDUMP_ADMIN_URL, by default the container predeploy.ps1 starts
on port 55433), checks that the tables import_legacy reads are there, and prints the
database's name. predeploy.ps1 -Import -Dump does all of it and builds the
local LEGACY_DATABASE_URL itself (a throw-away password, never the production one).

    python scripts/restore_dump.py <dump> --into-env RESTORE_TARGET_URL

restores into an existing, empty database instead (the rollback of plan A in
docs/DEPLOY_CHECKLIST.md; predeploy.ps1 -Restore asks for the URL, hidden).
"""

import argparse
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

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


def restore_into(dump: Path, url: str) -> None:
    """Restores `dump` into the existing, empty database at `url` (rollback of plan A:
    a new Render database for the old service). Refuses a database with tables."""
    database = urlsplit(url).path.lstrip("/")
    try:
        with psycopg.connect(url) as conn:
            row = conn.execute(
                "SELECT count(*) FROM information_schema.tables WHERE table_schema = 'public'"
            ).fetchone()
        if row and row[0]:
            raise RestoreFailed("the database is not empty; restore only into a new one")
        restore(dump, url, database)
        with psycopg.connect(url) as conn:
            rows = conn.execute(
                "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
            ).fetchall()
    except (StepFailed, psycopg.Error) as error:
        message = str(error) if isinstance(error, StepFailed) else type(error).__name__
        raise RestoreFailed(message.replace(url, "<database url>")) from None
    missing = [name for name in NEEDED if name not in {n for (n,) in rows}]
    if missing:
        raise RestoreFailed(f"after the restore these tables are missing: {', '.join(missing)}")
    print(f"Restored {dump.name}: {len(NEEDED)} of {len(NEEDED)} tables that import_legacy reads.")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("dump", type=Path)
    parser.add_argument(
        "--into-env",
        metavar="NAME",
        help="restore into the existing empty database whose URL is in this variable",
    )
    args = parser.parse_args()
    if not args.dump.is_file():
        print(f"No such file: {args.dump}")
        return 1
    if args.into_env:
        target = os.environ.get(args.into_env, "")
        if not target:
            print(f"{args.into_env} is empty.")
            return 1
        try:
            restore_into(args.dump, target)
        except RestoreFailed as error:
            print(f"RESTORE FAILED: {error}")
            return 1
        print("RESTORE OK")
        return 0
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
