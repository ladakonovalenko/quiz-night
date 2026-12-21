"""The engine must stay pure: no web framework, database, Redis, network or real clock.

This test reads the engine's source code and checks every import statement.
If someone adds `import time` or `from sqlalchemy import ...` to app/engine,
the test fails and explains why.
"""

import ast
from pathlib import Path

ENGINE_DIR = Path(__file__).resolve().parents[2] / "app" / "engine"

FORBIDDEN_MODULES = {
    "fastapi",
    "starlette",
    "sqlalchemy",
    "asyncpg",
    "redis",
    "httpx",
    "asyncio",
    "time",
    "socket",
    "random",  # randomness would make the engine non-deterministic
    "os",
}
FORBIDDEN_APP_MODULES = {"app.db", "app.models", "app.api", "app.services", "app.deps"}


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            modules.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            modules.add(node.module)
    return modules


def test_engine_files_exist() -> None:
    assert len(list(ENGINE_DIR.glob("*.py"))) >= 8


def test_engine_imports_nothing_impure() -> None:
    problems = []
    for path in sorted(ENGINE_DIR.glob("*.py")):
        for module in imported_modules(path):
            top = module.split(".")[0]
            if top in FORBIDDEN_MODULES or any(
                module == m or module.startswith(m + ".") for m in FORBIDDEN_APP_MODULES
            ):
                problems.append(f"{path.name}: import {module}")

    assert problems == [], "Engine must stay pure:\n" + "\n".join(problems)


def test_engine_never_reads_the_system_clock_directly() -> None:
    # SystemClock is the single allowed place for datetime.now().
    offenders = []
    for path in sorted(ENGINE_DIR.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        if ".now(" in source and path.name != "clock.py":
            offenders.append(path.name)

    assert offenders == []
