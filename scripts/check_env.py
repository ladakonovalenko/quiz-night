"""Checks production settings without showing any secret.

    python scripts/check_env.py --blueprint render.yaml   # the Blueprint, before pushing
    python scripts/check_env.py                           # this shell's environment

The Blueprint check needs no secrets and runs in CI on every pull request: every variable
production needs is declared for the web service and the worker, none is misspelt, no
secret is a literal value, /ready is the health check, migrations run, Key Value never
evicts live games. It also lists the variables Render will ask for when the Blueprint is
created (sync: false).

The environment check is the same one the container runs before it starts
(backend/start.sh -> python -m common.env_check): in the Render logs a bad variable shows
up by name, the deploy fails and the running version stays.
"""

import argparse
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from common import env_check  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--blueprint", type=Path, help="check a render.yaml instead")
    args = parser.parse_args()
    if args.blueprint is None:
        return env_check.main()

    path = args.blueprint if args.blueprint.is_absolute() else Path.cwd() / args.blueprint
    report = env_check.check_blueprint(yaml.safe_load(path.read_text()), path.parent)
    if report.problems:
        print(f"{args.blueprint}: NOT READY")
        for problem in report.problems:
            print(f"  - {problem}")
        return 1
    print(f"{args.blueprint}: OK")
    if report.to_fill:
        print("Render will ask for these when you create the Blueprint:")
        for item in report.to_fill:
            print(f"  - {item}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
