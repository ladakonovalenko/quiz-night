"""docs/FEATURE_INVENTORY.md: every test named in the parity column exists.

The inventory is the contract of the FastAPI → Django move. If a test is renamed or
deleted, the link in the inventory would silently point at nothing; this test fails
instead.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
INVENTORY = ROOT / "docs" / "FEATURE_INVENTORY.md"


def references() -> tuple[set[tuple[str, str]], set[str]]:
    text = INVENTORY.read_text(encoding="utf-8")
    tests = set(re.findall(r"`(backend/tests/[\w/]+\.py)::(\w+)`", text))
    files = set(re.findall(r"`(frontend/(?:src|e2e)/[\w/.-]+\.(?:ts|tsx))`", text))
    return tests, files


def test_every_backend_test_in_the_inventory_exists() -> None:
    tests, _ = references()
    assert len(tests) > 100
    missing = []
    for path, name in sorted(tests):
        source = ROOT / path
        if not source.exists() or not re.search(
            rf"^(?:async )?def {name}\(", source.read_text(encoding="utf-8"), re.MULTILINE
        ):
            missing.append(f"{path}::{name}")
    assert missing == []


def test_every_frontend_test_file_in_the_inventory_exists() -> None:
    _, files = references()
    assert len(files) > 15
    assert [f for f in sorted(files) if not (ROOT / f).exists()] == []


def test_every_feature_has_a_status_and_a_note() -> None:
    rows = [
        line
        for line in INVENTORY.read_text(encoding="utf-8").splitlines()
        if re.match(r"^\| [ARWGUIX]-\d\d \|", line)
    ]
    assert len(rows) == 83 + 8  # the original list + what the audit found
    for row in rows:
        parity = row.rstrip().rstrip("|").rsplit(" | ", 1)[1].strip()
        assert parity[:1] in {"✅", "⚠", "❌"}, row[:40]
        assert len(parity) > 3, row[:40]
    lost = [row.split(" | ")[0] for row in rows if "| ❌" in row]
    assert lost == [], f"features lost in the migration: {lost}"
