"""Cloud Run files (deploy/cloudrun, the deploy workflow) say what the guide promises:
manual deploys without keys, secrets only from Secret Manager, the app's own variables."""

import re
from pathlib import Path

import pytest
import yaml

from common.env_check import NEEDED, NEEDED_OUTSIDE_WEB, SECRETS, known_variables

ROOT = Path(__file__).resolve().parents[2]
CLOUDRUN = ROOT / "deploy" / "cloudrun"
WORKFLOW = ROOT / ".github" / "workflows" / "deploy-cloudrun.yml"
# Read by the app outside AppSettings (common/observability.release()).
ALSO_READ = {"APP_RELEASE"}


def workflow() -> dict:
    return yaml.safe_load(WORKFLOW.read_text())


def filled(name: str) -> dict:
    """The template with every ${VAR} replaced, as envsubst does in the workflow."""
    text = (CLOUDRUN / name).read_text()
    return yaml.safe_load(re.sub(r"\$\{(\w+)\}", lambda m: f"x-{m.group(1).lower()}", text))


def containers(doc: dict) -> list[dict]:
    spec = doc["spec"]["template"]["spec"]
    return spec.get("containers") or spec["template"]["spec"]["containers"]


def test_every_placeholder_comes_from_the_workflow() -> None:
    env = workflow()["jobs"]["deploy"]["env"]
    for name in ("service.yaml", "migrate-job.yaml"):
        used = set(re.findall(r"\$\{(\w+)\}", (CLOUDRUN / name).read_text()))
        assert used <= set(env) | {"RELEASE"}, (name, used - set(env))


def test_the_workflow_runs_only_by_hand_and_without_keys() -> None:
    flow = workflow()
    triggers = flow[True] if True in flow else flow["on"]  # YAML reads `on:` as True
    assert set(triggers) == {"workflow_dispatch"}
    assert flow["permissions"] == {"contents": "read", "id-token": "write"}
    text = WORKFLOW.read_text()
    assert "credentials_json" not in text and "secrets." not in text
    auth = next(s for s in flow["jobs"]["deploy"]["steps"] if s.get("id") == "auth")
    assert set(auth["with"]) == {"workload_identity_provider", "service_account"}


@pytest.mark.parametrize("name", ["service.yaml", "migrate-job.yaml"])
def test_secrets_come_from_secret_manager_and_names_are_the_apps(name: str) -> None:
    known = known_variables() | ALSO_READ
    (container,) = containers(filled(name))
    env = {e["name"]: e for e in container["env"]}
    for key, entry in env.items():
        assert key in known, f"{name}: {key} is not read by the app"
        if key in SECRETS:
            assert "value" not in entry and "secretKeyRef" in entry["valueFrom"], key
    needed = set(NEEDED) | set(NEEDED_OUTSIDE_WEB) | {"REDIS_URL"}
    assert needed <= set(env), needed - set(env)


def test_the_service_is_set_up_for_websockets_and_background_work() -> None:
    service = filled("service.yaml")
    template = service["spec"]["template"]
    notes = template["metadata"]["annotations"]
    assert template["spec"]["timeoutSeconds"] == 3600
    assert notes["run.googleapis.com/cpu-throttling"] == "false"
    assert notes["run.googleapis.com/sessionAffinity"] == "true"
    (container,) = template["spec"]["containers"]
    env = {e["name"]: e.get("value") for e in container["env"]}
    assert env["STATE_STORE"] == "redis" and env["BACKGROUND_TASKS"] == "inline"
    assert env["RUN_MIGRATIONS"] == "0"  # the migrate job does it
    assert container["startupProbe"]["httpGet"]["path"] == "/ready"
    assert container["livenessProbe"]["httpGet"]["path"] == "/health"


def test_only_main_of_one_repository_may_deploy() -> None:
    setup = (CLOUDRUN / "setup.sh").read_text()
    assert "assertion.repository == '$GITHUB_REPO' && assertion.ref == 'refs/heads/main'" in setup
    assert "roles/owner" not in setup and "roles/editor" not in setup
