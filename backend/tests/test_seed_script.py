"""scripts/seed.py: a real password is never on the command line or in the output."""

import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "seed", Path(__file__).resolve().parents[2] / "scripts" / "seed.py"
)
assert spec and spec.loader
seed = importlib.util.module_from_spec(spec)
spec.loader.exec_module(seed)


def never_ask(prompt: str) -> str:
    raise AssertionError("must not ask")


def test_local_api_uses_the_demo_password() -> None:
    assert seed.choose_password("http://localhost:8000", None, {}, never_ask) == (
        seed.DEMO_PASSWORD,
        True,
    )


def test_a_real_server_takes_the_variable_or_asks() -> None:
    url = "https://quiz-night-ab12.onrender.com"
    assert seed.choose_password(url, None, {"SEED_PASSWORD": "from-env-1"}, never_ask) == (
        "from-env-1",
        False,
    )
    assert seed.choose_password(url, None, {}, lambda prompt: "typed-hidden") == (
        "typed-hidden",
        False,
    )
    # Given explicitly: used, but still not shown afterwards.
    assert seed.choose_password(url, "given", {}, never_ask) == ("given", False)


def test_a_local_api_takes_the_password_from_seed_password_first() -> None:
    """bootstrap_windows.ps1 asks the host's password hidden and passes it in
    SEED_PASSWORD: a local seed must use it, not the demo password."""
    env = {"SEED_PASSWORD": "typed-in-bootstrap"}
    assert seed.choose_password("http://localhost:8000", None, env, never_ask) == (
        "typed-in-bootstrap",
        False,
    )


def test_output_survives_a_windows_codepage() -> None:
    """On Windows a captured stdout is cp1252: printing «Демо-квіз» crashed seed.py after
    it had already created the quiz (bootstrap_windows.ps1 then reported a failure)."""
    import os
    import subprocess
    import sys
    from pathlib import Path

    scripts = Path(__file__).resolve().parents[2] / "scripts"
    code = "import seed; seed.utf8_output(); print(f'Created «{seed.QUIZ_TITLE}»')"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=scripts,
        env={**os.environ, "PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"},
        capture_output=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr.decode("utf-8", "replace")
    assert "Демо-квіз" in result.stdout.decode("utf-8")
