"""The "observability" compose profile: Prometheus + Grafana files agree with the app.

Docker is not run here. promtool checks the rules in CI (ops workflow); these tests
read the files so that a renamed metric or a typo in a datasource is caught at once.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

from common.metrics import REGISTRY

ROOT = Path(__file__).resolve().parents[2]
OBS = ROOT / "deploy" / "observability"
DASHBOARD = OBS / "grafana" / "dashboards" / "quiz-night.json"
RULES = OBS / "prometheus" / "rules" / "quiz.rules.yml"


def dev_compose() -> dict:
    return yaml.safe_load((ROOT / "docker-compose.yml").read_text())


def exported_names() -> set[str]:
    """Every series name /metrics can produce, plus the recording rules."""
    names = {"up"}
    for family in REGISTRY.collect():
        for sample in family.samples:
            names.add(sample.name)
        if family.type == "histogram":
            names |= {f"{family.name}_bucket", f"{family.name}_count", f"{family.name}_sum"}
        if family.type == "counter":
            names.add(f"{family.name}_total")
    # Gauges built at scrape time (they need a hub, a DB or Redis).
    names |= {"quiz_ws_connections", "quiz_rooms", "quiz_games", "quiz_celery_queue_length"}
    names |= {"quiz_ready"}
    rules = yaml.safe_load(RULES.read_text())
    names |= {
        rule["record"] for group in rules["groups"] for rule in group["rules"] if "record" in rule
    }
    return names


def used_names(expr: str) -> set[str]:
    without_strings = re.sub(r'"[^"]*"', "", expr)
    without_ranges = re.sub(r"\[[^\]]*\]", "", without_strings)
    words = set(re.findall(r"[a-zA-Z_:][a-zA-Z0-9_:]*", without_ranges))
    return {word for word in words if word.startswith(("quiz_", "quiz:")) or word == "up"}


def test_profile_is_off_by_default_and_local_only() -> None:
    services = dev_compose()["services"]
    for name in ("prometheus", "grafana"):
        assert services[name]["profiles"] == ["observability"]
        (port,) = services[name]["ports"]
        assert port.startswith("127.0.0.1:"), "not reachable from the LAN"
    assert all(
        "observability" not in s.get("profiles", [])
        for n, s in services.items()
        if n not in {"prometheus", "grafana"}
    )


def test_no_token_or_password_in_the_files() -> None:
    text = (ROOT / "docker-compose.yml").read_text()
    assert "METRICS_TOKEN: ${METRICS_TOKEN:-}" in text
    assert "GF_SECURITY_ADMIN_PASSWORD: ${GRAFANA_ADMIN_PASSWORD:-admin}" in text
    config = (OBS / "prometheus" / "prometheus.yml").read_text()
    assert "credentials_file: /tmp/metrics_token" in config
    assert "credentials:" not in config


def test_prometheus_finds_every_instance() -> None:
    config = yaml.safe_load((OBS / "prometheus" / "prometheus.yml").read_text())
    (job,) = config["scrape_configs"]
    (sd,) = job["dns_sd_configs"]
    services = dev_compose()["services"]
    assert set(sd["names"]) == {"api", "web1", "web2"} <= set(services)
    assert sd["port"] == 8000


def test_the_dashboard_uses_the_provisioned_datasource() -> None:
    datasources = yaml.safe_load(
        (OBS / "grafana" / "provisioning" / "datasources" / "prometheus.yml").read_text()
    )
    (source,) = datasources["datasources"]
    dashboard = json.loads(DASHBOARD.read_text())
    assert dashboard["uid"] == "quiz-night"
    for panel in dashboard["panels"]:
        assert panel["datasource"]["uid"] == source["uid"], panel["title"]


def test_dashboard_has_the_promised_panels() -> None:
    titles = {panel["title"] for panel in json.loads(DASHBOARD.read_text())["panels"]}
    for title in (
        "Active rooms",
        "WebSocket connections by role",
        "Answers per minute",
        "HTTP latency",
        "Errors",
        "Celery queue length",
    ):
        assert title in titles


def test_every_query_names_a_real_metric() -> None:
    known = exported_names()
    exprs = [
        target["expr"]
        for panel in json.loads(DASHBOARD.read_text())["panels"]
        for target in panel["targets"]
    ]
    rules = yaml.safe_load(RULES.read_text())
    exprs += [rule["expr"] for group in rules["groups"] for rule in group["rules"]]
    for expr in exprs:
        unknown = used_names(expr) - known
        assert not unknown, f"{expr!r} uses {unknown}"


@pytest.mark.skipif(not shutil.which("promtool"), reason="promtool not installed")
def test_alert_rules_pass_their_unit_tests() -> None:
    result = subprocess.run(
        ["promtool", "test", "rules", "quiz.rules.test.yml"],
        cwd=RULES.parent,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout + result.stderr
