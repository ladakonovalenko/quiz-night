"""Project-wide code rules, checked by reading the source.

Rule: no `assert` in the application code. `python -O` removes asserts, so a check
written as an assert silently disappears in an optimized run. Use require() /
expect_type() from games.engine.errors instead: they always run and raise InvariantError.
"""

import ast
from pathlib import Path

import pytest

from games.engine.errors import InvariantError, expect_type, require

BACKEND_DIR = Path(__file__).resolve().parents[1]
APPS = ["accounts", "common", "config", "games", "quizzes", "realtime"]


def app_files() -> list[Path]:
    return sorted(
        path
        for app in APPS
        for path in (BACKEND_DIR / app).rglob("*.py")
        if "migrations" not in path.parts
    )


def assert_statements(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [node.lineno for node in ast.walk(tree) if isinstance(node, ast.Assert)]


def test_app_has_no_assert_statements() -> None:
    found = {
        str(path.relative_to(BACKEND_DIR)): lines
        for path in app_files()
        if (lines := assert_statements(path))
    }
    assert found == {}, f"Use require()/expect_type() instead of assert: {found}"


def test_require_returns_the_value() -> None:
    assert require(0, "zero") == 0  # falsy but not None: still a value
    assert require("x", "letter") == "x"


def test_require_raises_on_none_with_a_readable_message() -> None:
    with pytest.raises(InvariantError, match="current question is missing"):
        require(None, "current question")


def test_expect_type_returns_the_value() -> None:
    assert expect_type(5, int) == 5


def test_expect_type_raises_on_wrong_type() -> None:
    with pytest.raises(InvariantError, match="expected int, got str"):
        expect_type("5", int)


def test_invariant_error_is_not_an_engine_error() -> None:
    # A bug must not be reported to the client as an ordinary "you can't do that".
    from games.engine.errors import EngineError

    assert not issubclass(InvariantError, EngineError)


def test_error_codes_in_the_readme_exist_in_the_code() -> None:
    """The README's error table once listed codes that did not exist (written from memory).
    Every `code` in the protocol tables must appear as a string in the application code."""
    import re

    readme = (BACKEND_DIR.parent / "README.md").read_text(encoding="utf-8")
    section = readme[readme.index("## Real-time protocol") : readme.index("**Security notes:**")]
    documented = set(re.findall(r"`([a-z]+(?:_[a-z]+)+)`", section))
    source = "\n".join(path.read_text(encoding="utf-8") for path in app_files())
    missing = sorted(code for code in documented if f'"{code}"' not in source)
    assert documented, "the protocol section has no codes: did the README change?"
    assert missing == [], f"README mentions codes that are not in the code: {missing}"
