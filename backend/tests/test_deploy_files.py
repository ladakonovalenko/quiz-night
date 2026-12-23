"""The production files say what they promise: no open databases, no secrets, non-root.

Docker itself is not run here (CI's ops workflow builds the images and checks nginx);
these tests read the files, so a careless edit is caught at once.
"""

import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = ROOT / "docker-compose.prod.yml"
NGINX = ROOT / "deploy" / "nginx" / "templates" / "quiz.conf.template"
SCRIPTS = sorted((ROOT / "deploy").glob("*.sh"))


def compose() -> dict:
    return yaml.safe_load(COMPOSE.read_text())


def test_only_nginx_is_reachable_from_outside() -> None:
    services = compose()["services"]
    published = {name for name, service in services.items() if service.get("ports")}
    assert published == {"nginx"}
    assert services["nginx"]["ports"] == ["80:80", "443:443"]


def test_no_secret_values_in_the_compose_file() -> None:
    text = COMPOSE.read_text()
    assert "${POSTGRES_PASSWORD:?" in text  # required from .env, no default
    for name in ("JWT_SECRET", "DJANGO_SECRET_KEY", "SENTRY_DSN", "METRICS_TOKEN"):
        assert f"{name}:" not in text, f"{name} must come from .env only"


def test_backend_services_run_production_settings_in_redis_mode() -> None:
    services = compose()["services"]
    for name in ("web", "worker", "beat"):
        env = services[name]["environment"]
        assert env["APP_ENV"] == "prod"
        assert env["STATE_STORE"] == "redis"
        assert env["LOG_FORMAT"] == "json"
        assert env["TRUSTED_PROXY_HOPS"] == "1"  # exactly one proxy: nginx
    assert services["web"]["deploy"]["replicas"] == 2
    assert "replicas" not in services["beat"].get("deploy", {})  # one beat only


def test_logs_are_rotated() -> None:
    for name, service in compose()["services"].items():
        assert service["logging"]["options"]["max-size"], name


def test_backend_image_is_multi_stage_and_not_root() -> None:
    dockerfile = (ROOT / "backend" / "Dockerfile").read_text()
    assert len(re.findall(r"^FROM ", dockerfile, re.MULTILINE)) == 2
    assert re.search(r"^USER app$", dockerfile, re.MULTILINE)
    assert "HEALTHCHECK" in dockerfile
    ignored = (ROOT / "backend" / ".dockerignore").read_text().split()
    assert ".env" in ignored


def test_nginx_template() -> None:
    conf = NGINX.read_text()
    # WebSockets through the proxy.
    assert "proxy_set_header Upgrade $http_upgrade;" in conf
    assert "proxy_set_header Connection $connection_upgrade;" in conf
    # HTTPS: HTTP only answers the ACME challenge and redirects.
    assert "location /.well-known/acme-challenge/" in conf
    assert "return 301 https://$host$request_uri;" in conf
    assert "ssl_protocols TLSv1.2 TLSv1.3;" in conf
    # gzip, security headers, metrics hidden, no version.
    assert "gzip on;" in conf and "server_tokens off;" in conf
    for header in (
        "Strict-Transport-Security",
        "Content-Security-Policy",
        "X-Content-Type-Options",
        "X-Frame-Options",
        "Referrer-Policy",
    ):
        assert header in conf
    assert re.search(r"location = /metrics \{\s*return 404;", conf)
    # Domains come from the environment.
    assert "${APP_DOMAIN}" in conf and "${API_DOMAIN}" in conf


def test_no_real_domains_or_addresses_in_deploy_files() -> None:
    files = [COMPOSE, NGINX, *SCRIPTS, ROOT / ".env.example"]
    # Placeholders and tool vendors only (github.com/<you>/... is a placeholder too).
    allowed = ("example.com", "quiz.test", "docker.com", "github.com")
    ip = re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b")
    for path in files:
        text = path.read_text()
        addresses = set(ip.findall(text)) - {"127.0.0.1", "0.0.0.0"}  # noqa: S104
        assert not addresses, (path, addresses)
        for domain in re.findall(r"https?://([a-z0-9.-]+\.[a-z]{2,})", text):
            assert domain.endswith(allowed) or domain.startswith("localhost"), (path, domain)


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda p: p.name)
def test_deploy_scripts_are_strict_and_parse(script: Path) -> None:
    text = script.read_text()
    assert text.startswith("#!/usr/bin/env bash")
    assert "set -euo pipefail" in text
    subprocess.run(["bash", "-n", str(script)], check=True)
    if shutil.which("shellcheck"):
        subprocess.run(["shellcheck", str(script)], check=True)


def test_server_setup_opens_only_ssh_and_web() -> None:
    text = (ROOT / "deploy" / "setup_server.sh").read_text()
    allowed = re.findall(r"ufw allow (\S+)", text)
    assert sorted(allowed) == ["22/tcp", "443/tcp", "80/tcp"]
    assert "ufw default deny incoming" in text
    assert "PasswordAuthentication no" in text and "PermitRootLogin no" in text
    assert "sshd -t" in text  # never reload a broken SSH config


def test_deploy_migrates_before_starting_and_checks_health() -> None:
    text = (ROOT / "deploy" / "deploy.sh").read_text()
    migrate = text.index("manage.py migrate")
    start = text.index("up -d --remove-orphans")
    ready = text.index("until curl")
    assert migrate < start < ready
    assert "pg_dump" in text  # a backup before migrations


@pytest.mark.parametrize(
    "conf",
    [NGINX, ROOT / "deploy" / "nginx" / "scaling.conf"],
    ids=lambda p: p.name,
)
def test_nginx_never_logs_query_strings(conf: Path) -> None:
    """WebSocket tokens (the host's JWT too) travel in the query string. nginx's default
    log format writes $request, i.e. the whole URL with them (audit S-03)."""
    text = conf.read_text()
    formats = re.findall(r"log_format\s+(\w+)\s+([^;]+);", text)
    assert formats, "a log_format of our own"
    for _name, fmt in formats:
        assert not re.search(r"\$(request|request_uri|args|query_string|arg_\w+)\b", fmt), fmt
    logs = re.findall(r"access_log\s+([^;]+);", text)
    assert logs and all(
        line.strip() == "off" or line.split()[-1] in {n for n, _ in formats} for line in logs
    ), logs


def test_the_container_checks_its_environment_before_migrating() -> None:
    """A bad variable stops the start, by name, before the database is touched."""
    text = (ROOT / "backend" / "start.sh").read_text()
    check = text.find("python -m common.env_check")
    assert check != -1
    assert check < text.find("manage.py migrate") < text.find("exec uvicorn")


def test_vercel_no_longer_deploys_from_git() -> None:
    """The app moved to the Render web service (D-68). The old Vercel project must not
    build the new code: it would break the old site that a rollback returns to."""
    config = json.loads((ROOT / "frontend" / "vercel.json").read_text())
    assert config["git"]["deploymentEnabled"] is False


def test_powershell_scripts_are_utf8_with_bom() -> None:
    """Windows PowerShell 5.1 reads a .ps1 without a BOM as ANSI: the Ukrainian messages
    and the ✅/❌ summary would turn into garbage."""
    scripts = sorted((ROOT / "scripts").glob("*.ps1"))
    assert len(scripts) >= 4
    for script in scripts:
        assert script.read_bytes().startswith(b"\xef\xbb\xbf"), script.name
