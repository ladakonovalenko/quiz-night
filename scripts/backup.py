"""Backs up the PostgreSQL database to backups/ and checks the copy (audit A-02).

Render's free Postgres has no backups and becomes inaccessible after 30 days, so keep
your own copies. The database URL is read from the BACKUP_DATABASE_URL environment
variable or asked for without echo; it is never printed or saved.

    python scripts/backup.py                          # asks for the URL (Render: External URL)
    python scripts/backup.py --keep 8                 # keep the 8 newest copies, delete older ones
    python scripts/backup.py --url-env DATABASE_URL   # take the URL from another variable

Uses the local `pg_dump` if it is installed, otherwise Docker (`postgres:18-alpine`, or the
image in PG_IMAGE). pg_dump cannot dump a server newer than itself (Render creates
PostgreSQL 18 by default), so when the local one is too old the script retries in Docker.
The copy is in pg_dump's custom format: restore it with pg_restore
(see docs/AUDIT.md, section 7.8). After writing, the script lists the copy's contents with
pg_restore --list and fails if the copy is empty or unreadable.
"""

import argparse
import getpass
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path
from urllib.parse import parse_qsl, unquote, urlsplit

ROOT = Path(__file__).resolve().parents[1]


def libpq_env(url: str) -> dict[str, str]:
    """Database URL -> libpq environment variables (PGHOST, PGPASSWORD…).

    pg_dump reads these itself, so the password never appears on a command line,
    where other users of the machine could see it in the process list.
    Accepts postgres://, postgresql:// and postgresql+asyncpg:// (SQLAlchemy) URLs.
    """
    parts = urlsplit(re.sub(r"^postgres(ql)?(\+\w+)?://", "postgresql://", url.strip()))
    if parts.scheme != "postgresql" or not parts.hostname or not parts.path.strip("/"):
        raise SystemExit(
            "This does not look like a PostgreSQL URL (postgresql://user:password@host/db)."
        )
    env = {
        "PGHOST": parts.hostname,
        "PGPORT": str(parts.port or 5432),
        "PGDATABASE": unquote(parts.path.lstrip("/")),
    }
    if parts.username:
        env["PGUSER"] = unquote(parts.username)
    if parts.password:
        env["PGPASSWORD"] = unquote(parts.password)
    query = dict(parse_qsl(parts.query))
    sslmode = query.get("sslmode") or query.get("ssl")
    if sslmode:
        env["PGSSLMODE"] = sslmode
    return env


DEFAULT_IMAGE = "postgres:18-alpine"


def tool(
    name: str, backups: Path, pg_env: dict[str, str], *, docker_only: bool = False
) -> list[str]:
    """The local tool if installed, else the same tool inside a postgres image."""
    if shutil.which(name) and not docker_only:
        return [name]
    if shutil.which("docker"):
        env_flags = [flag for key in pg_env for flag in ("-e", key)]  # values come from our env
        return [
            "docker",
            "run",
            "--rm",
            *env_flags,
            "-v",
            f"{backups}:/backups",
            os.environ.get("PG_IMAGE") or DEFAULT_IMAGE,
            name,
        ]
    raise SystemExit(
        f"Neither {name} nor docker was found. Install Docker Desktop (see docs/AUDIT.md, 7.0)."
    )


def run_backup(url: str, backups: Path, keep: int, now: datetime | None = None) -> Path:
    backups.mkdir(parents=True, exist_ok=True)
    pg_env = libpq_env(url)
    env = {**os.environ, **pg_env}
    name = f"quiz-{(now or datetime.now()).strftime('%Y%m%d-%H%M%S')}.dump"
    target = backups / name

    dump = tool("pg_dump", backups, pg_env)
    result = _dump(dump, target, env)
    if result.returncode != 0 and "version mismatch" in result.stderr and dump[0] != "docker":
        print("The local pg_dump is older than the server; trying again in Docker.")
        dump = tool("pg_dump", backups, pg_env, docker_only=True)
        result = _dump(dump, target, env)
    path_arg = f"/backups/{name}" if dump[0] == "docker" else str(target)
    if result.returncode != 0:
        target.unlink(missing_ok=True)
        raise SystemExit(f"pg_dump failed:\n{result.stderr.strip()}")

    restore = tool("pg_restore", backups, {})
    listing = subprocess.run(
        [*restore, "--list", path_arg], check=False, capture_output=True, text=True
    )
    tables = [line for line in listing.stdout.splitlines() if " TABLE DATA " in line]
    if listing.returncode != 0 or not tables:
        raise SystemExit(
            f"The copy {target} is not readable or has no table data. Do not rely on it."
        )

    removed = rotate(backups, keep)
    print(f"OK: {target} ({target.stat().st_size / 1024:.0f} KB, {len(tables)} tables with data)")
    for old in removed:
        print(f"  removed old copy {old.name}")
    return target


def _dump(dump: list[str], target: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    path_arg = f"/backups/{target.name}" if dump[0] == "docker" else str(target)
    return subprocess.run(
        [*dump, "--format=custom", "--no-owner", "--file", path_arg],
        check=False,
        env=env,
        capture_output=True,
        text=True,
    )


def rotate(backups: Path, keep: int) -> list[Path]:
    """Keeps the `keep` newest copies (0 = keep all)."""
    copies = sorted(backups.glob("quiz-*.dump"))
    old = copies[:-keep] if keep > 0 else []
    for path in old:
        path.unlink()
    return old


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--url-env",
        default="BACKUP_DATABASE_URL",
        help="environment variable with the database URL",
    )
    parser.add_argument("--dir", default=str(ROOT / "backups"), help="where to put the copies")
    parser.add_argument(
        "--keep",
        type=int,
        default=0,
        help="keep only the N newest copies (0 = keep all)",
    )
    args = parser.parse_args()

    url = os.environ.get(args.url_env) or getpass.getpass("Database URL (input is hidden): ")
    if not url.strip():
        print("No database URL given.")
        return 1
    run_backup(url, Path(args.dir).resolve(), args.keep)
    return 0


if __name__ == "__main__":
    sys.exit(main())
