"""Rehearses the switch-over on a copy of the old database before doing it for real.

    python scripts/rehearse_import.py backups/quiz-20261223-120000.dump

Steps, all on a PostgreSQL server you control (never the production one):

1. restore the dump (made by scripts/backup.py) into a throw-away database `qn_rehearsal_old`;
2. create an empty `qn_rehearsal_new` and run the Django migrations on it;
3. `import_legacy --dry-run`: the full import, checked and rolled back;
4. the real `import_legacy` into `qn_rehearsal_new`, then `migrate --check`;
5. drop both databases, whatever happened.

The server is given by REHEARSAL_ADMIN_URL (a user that may create databases), by default
the throw-away container that scripts/predeploy.ps1 starts on port 55432. pg_restore runs
locally if installed, otherwise in Docker (see backup.py: PG_IMAGE). The URL is never printed.
Prints "REHEARSAL OK" and exits 0 only when every step passed.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

import psycopg

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
from backup import libpq_env, tool  # noqa: E402

OLD_DB = "qn_rehearsal_old"
NEW_DB = "qn_rehearsal_new"
DEFAULT_ADMIN_URL = "postgresql://postgres:rehearsal@localhost:55432/postgres"


class StepFailed(Exception):
    pass


def with_database(url: str, database: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"/{database}"))


def recreate(admin_url: str, *names: str) -> None:
    with psycopg.connect(admin_url, autocommit=True) as admin:
        for name in names:
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        for name in names:
            admin.execute(f"CREATE DATABASE {name}")


def drop(admin_url: str, *names: str) -> None:
    with psycopg.connect(admin_url, autocommit=True) as admin:
        for name in names:
            admin.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


def restore(dump: Path, admin_url: str, database: str = OLD_DB) -> None:
    pg_env = libpq_env(with_database(admin_url, database))
    command = tool("pg_restore", dump.parent.resolve(), pg_env)
    path_arg = f"/backups/{dump.name}" if command[0] == "docker" else str(dump)
    if command[0] == "docker" and pg_env["PGHOST"] in {"localhost", "127.0.0.1"}:
        # Inside a container "localhost" is the container itself.
        pg_env["PGHOST"] = "host.docker.internal"
    result = subprocess.run(
        [*command, "--no-owner", "--no-acl", "--exit-on-error", "--dbname", database, path_arg],
        check=False,
        env={**os.environ, **pg_env},
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise StepFailed(f"pg_restore failed:\n{result.stderr.strip()[-2000:]}")


def manage(*args: str, database_url: str) -> str:
    result = subprocess.run(
        [sys.executable, "manage.py", *args],
        cwd=ROOT / "backend",
        check=False,
        env={
            **os.environ,
            "DATABASE_URL": database_url,
            "DJANGO_SETTINGS_MODULE": "config.settings.dev",
        },
        capture_output=True,
        text=True,
    )
    output = (result.stdout + result.stderr).strip()
    if result.returncode != 0:
        raise StepFailed(f"manage.py {args[0]} failed:\n{output[-2000:]}")
    return output


def rehearse(dump: Path, admin_url: str) -> int:
    old_url, new_url = with_database(admin_url, OLD_DB), with_database(admin_url, NEW_DB)
    steps = [
        ("restore the dump into a copy", lambda: restore(dump, admin_url)),
        ("migrate an empty database", lambda: manage("migrate", "--noinput", database_url=new_url)),
        (
            "import_legacy --dry-run",
            lambda: manage("import_legacy", "--source", old_url, "--dry-run", database_url=new_url),
        ),
        (
            "import_legacy",
            lambda: manage("import_legacy", "--source", old_url, database_url=new_url),
        ),
        ("no pending migrations", lambda: manage("migrate", "--check", database_url=new_url)),
    ]
    try:
        recreate(admin_url, OLD_DB, NEW_DB)
        for number, (title, step) in enumerate(steps, start=1):
            print(f"[{number}/{len(steps)}] {title}")
            output = step()
            if output and title.startswith("import_legacy"):
                print("    " + output.replace("\n", "\n    "))
    except (StepFailed, psycopg.Error) as error:
        message = str(error) if isinstance(error, StepFailed) else type(error).__name__
        print(f"REHEARSAL FAILED: {message.replace(admin_url, '<admin url>')}")
        return 1
    finally:
        try:
            drop(admin_url, OLD_DB, NEW_DB)
        except psycopg.Error as error:
            print(f"Could not drop the rehearsal databases: {type(error).__name__}")
    print("REHEARSAL OK: the dump restores, migrates and imports; both copies were dropped.")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("dump", type=Path, help="a custom-format dump made by scripts/backup.py")
    args = parser.parse_args()
    if not args.dump.is_file():
        print(f"No such file: {args.dump}")
        return 1
    return rehearse(args.dump, os.environ.get("REHEARSAL_ADMIN_URL") or DEFAULT_ADMIN_URL)


if __name__ == "__main__":
    sys.exit(main())
