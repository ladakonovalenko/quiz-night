"""Production settings, checked before they hurt (prints names, never values).

Two checks:

- check_blueprint(render.yaml): the web service and the worker declare every variable
  production needs, nothing the app does not read (a typo would be silently ignored),
  and no secret as a literal value; the web service checks readiness and migrates;
  Key Value never evicts live games.
- check_environment(): the variables of this process are valid for production
  (AppSettings' own rules plus a few that only matter on a real host).

    python -m common.env_check            # in the container, before the server starts
    python scripts/check_env.py --blueprint render.yaml

Django is not imported, so this runs even when Django's settings would fail to load.
"""

import os
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from common.app_settings import AppSettings

# Read by start.sh, the platform, Django or the import command, not by AppSettings.
EXTRA_VARIABLES = {
    "RUN_MIGRATIONS",
    "PORT",
    "DJANGO_SETTINGS_MODULE",
    "LEGACY_DATABASE_URL",
    "RENDER_EXTERNAL_HOSTNAME",
}
# Never a literal value in a file that lives in Git.
SECRETS = {
    "JWT_SECRET",
    "DJANGO_SECRET_KEY",
    "METRICS_TOKEN",
    "SENTRY_DSN",
    "DATABASE_URL",
    "REDIS_URL",
    "CELERY_BROKER_URL",
    "LEGACY_DATABASE_URL",
}
NEEDED = ["APP_ENV", "JWT_SECRET", "DJANGO_SECRET_KEY", "DATABASE_URL", "STATE_STORE"]
# The web service may leave these out: Render's own hostname is used (app_settings).
NEEDED_OUTSIDE_WEB = ["ALLOWED_HOSTS", "FRONTEND_ORIGIN"]


def known_variables() -> set[str]:
    return {name.upper() for name in AppSettings.model_fields} | EXTRA_VARIABLES


@dataclass
class BlueprintReport:
    problems: list[str] = field(default_factory=list)
    to_fill: list[str] = field(default_factory=list)  # sync: false, asked for at creation


def check_blueprint(data: dict[str, Any], root: Path) -> BlueprintReport:
    report = BlueprintReport()
    known = known_variables()
    services = data.get("services") or []
    app_services = [s for s in services if s.get("type") in {"web", "worker"}]
    if not any(s.get("type") == "web" for s in app_services):
        report.problems.append("no web service")
    for svc in app_services:
        name = svc.get("name", "?")
        entries = {e["key"]: e for e in svc.get("envVars") or [] if "key" in e}
        for key, entry in sorted(entries.items()):
            if key not in known:
                report.problems.append(f"{name}: {key} is not read by the app (a typo?)")
            if key in SECRETS and "value" in entry:
                report.problems.append(
                    f"{name}: {key} is a literal value; use generateValue, fromService, "
                    "fromDatabase or sync: false"
                )
            if entry.get("sync") is False:
                report.to_fill.append(f"{name}: {key}")
        needed = NEEDED + ([] if svc["type"] == "web" else NEEDED_OUTSIDE_WEB)
        if (entries.get("STATE_STORE") or {}).get("value") == "redis":
            needed = [*needed, "REDIS_URL"]
        for key in needed:
            if key not in entries:
                report.problems.append(f"{name}: {key} is not declared")
        if (entries.get("APP_ENV") or {}).get("value") != "prod":
            report.problems.append(f"{name}: APP_ENV must be prod")
        dockerfile = root / (svc.get("dockerContext") or ".") / (svc.get("dockerfilePath") or "")
        if svc.get("runtime") == "docker" and not dockerfile.is_file():
            report.problems.append(f"{name}: dockerfilePath does not exist")
        if svc["type"] == "web":
            if svc.get("healthCheckPath") != "/ready":
                report.problems.append(
                    f"{name}: healthCheckPath must be /ready (it checks Postgres and Redis)"
                )
            migrates = (entries.get("RUN_MIGRATIONS") or {}).get("value") == "1"
            if not migrates and "migrate" not in (svc.get("preDeployCommand") or ""):
                report.problems.append(
                    f"{name}: nothing runs the migrations (RUN_MIGRATIONS=1 or a preDeployCommand)"
                )
    has_worker = any(s.get("type") == "worker" for s in services)
    for svc in app_services:
        if svc.get("type") != "web":
            continue
        entries = {e["key"]: e for e in svc.get("envVars") or [] if "key" in e}
        mode = (entries.get("BACKGROUND_TASKS") or {}).get("value", "celery")
        if mode != "inline" and not has_worker:
            report.problems.append(
                f"{svc.get('name', '?')}: BACKGROUND_TASKS is {mode} but there is no worker "
                "(set it to inline, or turn the worker on)"
            )
    for svc in services:
        if svc.get("type") in {"keyvalue", "redis"} and svc.get("maxmemoryPolicy") != "noeviction":
            report.problems.append(
                f"{svc.get('name', '?')}: maxmemoryPolicy must be noeviction "
                "(live games must never be evicted)"
            )
    return report


def check_environment() -> list[str]:
    """Problems with this process's environment for production ([] = fine)."""
    if os.environ.get("APP_ENV", "dev").lower() != "prod":
        return []
    problems: list[str] = []
    try:
        AppSettings(_env_file=None)
    except ValidationError as error:
        # hide_input_in_errors keeps the values out; take the messages only.
        for item in error.errors():
            if item["loc"]:
                problems.append(f"{str(item['loc'][0]).upper()}: {item['msg']}")
            else:  # the production rules: several problems joined by "; "
                problems.extend(str(item["msg"]).removeprefix("Value error, ").split("; "))
    # Read directly, so they are reported even when the settings above failed: one
    # deploy shows every problem, not one at a time.
    env = {key.upper(): value.strip() for key, value in os.environ.items()}
    render_host = env.get("RENDER_EXTERNAL_HOSTNAME", "")
    if env.get("STATE_STORE", "memory").lower() != "redis":
        problems.append(
            "STATE_STORE must be redis in production (games survive restarts and deploys)"
        )
    origins = env.get("FRONTEND_ORIGIN") or (f"https://{render_host}" if render_host else "")
    if any(o.strip() and not o.strip().startswith("https://") for o in origins.split(",")):
        problems.append("FRONTEND_ORIGIN must use https:// in production")
    if render_host and env.get("TRUSTED_PROXY_HOPS", "0") != "1":
        problems.append(
            "TRUSTED_PROXY_HOPS must be 1 on Render (one proxy adds the client address)"
        )
    if env.get("COOKIE_SECURE", "").lower() in {"0", "false", "no", "off"}:
        problems.append("COOKIE_SECURE=false sends sign-in cookies over plain HTTP")
    return problems


def main() -> int:
    problems = check_environment()
    if not problems:
        print("Environment: OK")
        return 0
    print("Environment is not ready for production:")
    for problem in problems:
        print(f"  - {problem}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
