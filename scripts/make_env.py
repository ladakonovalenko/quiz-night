"""Creates or completes the local .env from .env.example, with fresh secrets.

    python scripts/make_env.py                        # first run: .env for this computer
    python scripts/make_env.py --lan-ip 192.168.1.23  # also let phones on the Wi-Fi in
    python scripts/make_env.py --postgres-port 5433   # when 5432 is taken on this computer

First run (no .env yet):
    - JWT_SECRET, DJANGO_SECRET_KEY, POSTGRES_PASSWORD: random, 64 characters
      (METRICS_TOKEN stays empty: locally /metrics is open to this computer only);
    - DATABASE_URL uses that password (for the backend run outside Docker);
    - ALLOWED_HOSTS=localhost,127.0.0.1, FRONTEND_ORIGIN=http://localhost:5173,
      COOKIE_SECURE=false (plain http on this computer).
Later runs keep every value already in .env. They only replace the example's
placeholder secrets and add keys that are new in .env.example. POSTGRES_PASSWORD is
never changed in an existing .env: the database volume was created with it.

No secret is ever printed. Standard library only, so it runs before any install.
"""

import argparse
import ipaddress
import re
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LINE = re.compile(r"^(?P<key>[A-Z][A-Z0-9_]*)=(?P<value>[^#]*?)(?P<rest>\s+#.*)?$")

# Placeholders in .env.example that must not stay in a real .env.
PLACEHOLDERS = {
    "JWT_SECRET": "change-me-in-production",
    "DJANGO_SECRET_KEY": "dev-only-django-secret-key-change-me",
}
FRONTEND_PORT = 5173


def new_secret() -> str:
    """URL- and .env-safe: letters, digits, - and _ only."""
    return secrets.token_urlsafe(48)


def parse(text: str) -> dict[str, str]:
    found = {}
    for line in text.splitlines():
        match = LINE.match(line.strip())
        if match:
            found[match["key"]] = match["value"].strip()
    return found


def set_value(lines: list[str], key: str, value: str) -> None:
    """Replaces the value of KEY in place, keeping a trailing # comment."""
    for index, line in enumerate(lines):
        match = LINE.match(line.strip())
        if match and match["key"] == key:
            lines[index] = f"{key}={value}{match['rest'] or ''}"
            return
    lines.append(f"{key}={value}")


def add_to_list(current: str, item: str) -> str:
    parts = [part.strip() for part in current.split(",") if part.strip()]
    return ",".join(parts if item in parts else [*parts, item])


def lan_ip(value: str) -> str:
    try:
        address = ipaddress.IPv4Address(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not an IPv4 address: {value!r}") from None
    return str(address)


def user_port(value: str) -> int:
    if not value.isdigit() or not 1024 <= int(value) <= 65535:
        raise argparse.ArgumentTypeError(f"not a port between 1024 and 65535: {value!r}")
    return int(value)


def with_port(url: str, port: int) -> str:
    """postgresql://user:pass@localhost:5432/quiz -> ...@localhost:<port>/quiz"""
    return re.sub(r"@([^/:@]+)(:\d+)?/", lambda m: f"@{m[1]}:{port}/", url, count=1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--root", type=Path, default=ROOT, help="folder with .env.example")
    parser.add_argument("--lan-ip", type=lan_ip, help="this computer's Wi-Fi address")
    parser.add_argument(
        "--postgres-port", type=user_port, help="host port of the Postgres container"
    )
    args = parser.parse_args(argv)

    example_path = args.root / ".env.example"
    env_path = args.root / ".env"
    example_text = example_path.read_text(encoding="utf-8")
    created = not env_path.exists()
    lines = (example_text if created else env_path.read_text(encoding="utf-8")).splitlines()
    current = parse("\n".join(lines))
    changed: list[str] = []

    def put(key: str, value: str) -> None:
        if current.get(key) != value:
            set_value(lines, key, value)
            current[key] = value
            changed.append(key)

    # Keys added to .env.example since this .env was made.
    for line in example_text.splitlines():
        match = LINE.match(line.strip())
        if match and match["key"] not in current:
            lines.append(line)
            current[match["key"]] = match["value"].strip()
            changed.append(match["key"])

    for key, placeholder in PLACEHOLDERS.items():
        if current.get(key, "") == placeholder:
            put(key, new_secret())

    if created:
        password = new_secret()
        user, database = (
            current.get("POSTGRES_USER") or "quiz",
            current.get("POSTGRES_DB") or "quiz",
        )
        put("POSTGRES_PASSWORD", password)
        put("DATABASE_URL", f"postgresql://{user}:{password}@localhost:5432/{database}")
        put("ALLOWED_HOSTS", "localhost,127.0.0.1")
        put("FRONTEND_ORIGIN", f"http://localhost:{FRONTEND_PORT}")
        put("COOKIE_SECURE", "false")

    if args.postgres_port:
        put("POSTGRES_PORT", str(args.postgres_port))
        put("DATABASE_URL", with_port(current.get("DATABASE_URL", ""), args.postgres_port))

    if args.lan_ip:
        put("ALLOWED_HOSTS", add_to_list(current.get("ALLOWED_HOSTS", ""), args.lan_ip))
        origin = f"http://{args.lan_ip}:{FRONTEND_PORT}"
        put("FRONTEND_ORIGIN", add_to_list(current.get("FRONTEND_ORIGIN", ""), origin))

    if created or changed:
        env_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if created:
        print(f".env created with new secrets ({len(changed)} values set).")
    elif changed:
        print(".env updated: " + ", ".join(sorted(set(changed))))
    else:
        print(".env is already complete: nothing changed.")


if __name__ == "__main__":
    try:
        main()
    except FileNotFoundError as error:
        print(f"Not found: {error.filename}. Run this from the repository.", file=sys.stderr)
        sys.exit(1)
