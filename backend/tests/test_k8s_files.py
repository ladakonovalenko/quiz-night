"""k8s/ manifests keep their promises: 2 web replicas with /ready and /health probes, one
worker with one beat, migrations as a Job, no secrets in the repository, non-root pods,
and only variables the app reads. CI applies them to kind (.github/workflows/k8s.yml)."""

import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from common.env_check import SECRETS, known_variables

ROOT = Path(__file__).resolve().parents[2]
K8S = ROOT / "k8s"


def load(path: Path) -> list[dict]:
    return [doc for doc in yaml.safe_load_all(path.read_text()) if doc]


def base() -> dict[tuple[str, str], dict]:
    names = yaml.safe_load((K8S / "base" / "kustomization.yaml").read_text())["resources"]
    docs = [doc for name in names for doc in load(K8S / "base" / name)]
    return {(doc["kind"], doc["metadata"]["name"]): doc for doc in docs}


def pod(doc: dict) -> dict:
    return doc["spec"]["template"]["spec"]


def test_web_has_two_replicas_probes_and_never_drops_below_two() -> None:
    web = base()[("Deployment", "quiz-night-web")]
    assert web["spec"]["replicas"] == 2
    assert web["spec"]["strategy"]["rollingUpdate"]["maxUnavailable"] == 0
    (container,) = pod(web)["containers"]
    assert container["readinessProbe"]["httpGet"]["path"] == "/ready"
    assert container["livenessProbe"]["httpGet"]["path"] == "/health"


def test_one_worker_and_one_beat() -> None:
    worker = base()[("Deployment", "quiz-night-worker")]
    assert worker["spec"]["replicas"] == 1
    assert worker["spec"]["strategy"]["type"] == "Recreate"
    assert "-B" in pod(worker)["containers"][0]["command"]


def test_migrations_run_as_a_job_not_at_start() -> None:
    (job,) = load(K8S / "jobs" / "migrate.yaml")
    assert job["kind"] == "Job" and job["spec"]["backoffLimit"] == 0
    assert pod(job)["containers"][0]["command"][-2:] == ["migrate", "--noinput"]
    assert base()[("ConfigMap", "quiz-night-config")]["data"]["RUN_MIGRATIONS"] == "0"


def test_ingress_keeps_websockets_open_and_points_at_the_service() -> None:
    ingress = base()[("Ingress", "quiz-night")]
    notes = ingress["metadata"]["annotations"]
    assert notes["nginx.ingress.kubernetes.io/proxy-read-timeout"] == "3600"
    backend = ingress["spec"]["rules"][0]["http"]["paths"][0]["backend"]["service"]
    assert backend["name"] == "quiz-night-web"
    assert ("Service", "quiz-night-web") in base()


def test_no_secret_in_the_kustomization_and_the_example_is_placeholders() -> None:
    assert all(kind != "Secret" for kind, _ in base())
    (example,) = load(K8S / "secret.example.yaml")
    for key, value in example["stringData"].items():
        assert key in SECRETS and "<" in value, key


def test_settings_are_the_apps_own_variables() -> None:
    data = base()[("ConfigMap", "quiz-night-config")]["data"]
    assert set(data) <= known_variables()
    assert not set(data) & SECRETS


@pytest.mark.parametrize("name", ["quiz-night-web", "quiz-night-worker"])
def test_pods_are_non_root_and_restricted(name: str) -> None:
    spec = pod(base()[("Deployment", name)])
    assert spec["securityContext"]["runAsNonRoot"] is True
    for container in spec["containers"]:
        assert container["securityContext"]["allowPrivilegeEscalation"] is False
        assert container["securityContext"]["capabilities"]["drop"] == ["ALL"]
        assert "limits" in container["resources"]


@pytest.mark.skipif(not shutil.which("kubeconform"), reason="kubeconform not installed")
def test_manifests_validate_against_the_kubernetes_schemas() -> None:
    files = [*sorted((K8S / "base").glob("*.yaml")), K8S / "jobs" / "migrate.yaml"]
    files = [f for f in files if f.name != "kustomization.yaml"]
    result = subprocess.run(
        ["kubeconform", "-strict", "-summary", *map(str, files)],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
