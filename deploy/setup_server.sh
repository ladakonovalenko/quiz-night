#!/usr/bin/env bash
# One-time preparation of a fresh Ubuntu server (22.04 / 24.04) for Quiz Night.
#
#   scp deploy/setup_server.sh root@SERVER_IP:/root/
#   ssh root@SERVER_IP 'bash /root/setup_server.sh'
#
# What it does (safe to run again):
#   1. updates the system and turns on automatic security updates;
#   2. creates the user "quiz" (no password, SSH key only) and gives it your SSH key;
#   3. SSH: no root login, no passwords — only after checking that the key is in place;
#   4. firewall (ufw): only 22 (SSH), 80 and 443 open;
#   5. Docker Engine + Compose plugin from Docker's own repository;
#   6. fail2ban against SSH password guessing.
#
# Before running: you can log in as root WITH AN SSH KEY (the key is copied to "quiz").
# Keep this root session open until you have checked "ssh quiz@SERVER_IP" in a new window.

set -euo pipefail

APP_USER="${APP_USER:-quiz}"
APP_DIR="${APP_DIR:-/opt/quiz-night}"

log() { printf '\n==> %s\n' "$*"; }

if [[ "$(id -u)" -ne 0 ]]; then
  echo "Run as root (sudo bash setup_server.sh)." >&2
  exit 1
fi
if ! grep -qi ubuntu /etc/os-release; then
  echo "This script is written for Ubuntu." >&2
  exit 1
fi

log "1/6 System updates"
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get upgrade -y -q
apt-get install -y -q ca-certificates curl gnupg git ufw fail2ban unattended-upgrades
dpkg-reconfigure -f noninteractive unattended-upgrades

log "2/6 User ${APP_USER}"
if ! id "${APP_USER}" >/dev/null 2>&1; then
  adduser --disabled-password --gecos "" "${APP_USER}"
fi
install -d -m 700 -o "${APP_USER}" -g "${APP_USER}" "/home/${APP_USER}/.ssh"
KEYS="/home/${APP_USER}/.ssh/authorized_keys"
if [[ -s /root/.ssh/authorized_keys ]]; then
  # Add root's keys that the user does not have yet.
  touch "${KEYS}"
  while IFS= read -r key; do
    [[ -z "${key}" ]] && continue
    grep -qxF "${key}" "${KEYS}" || printf '%s\n' "${key}" >>"${KEYS}"
  done </root/.ssh/authorized_keys
fi
chown "${APP_USER}:${APP_USER}" "${KEYS}" 2>/dev/null || true
chmod 600 "${KEYS}" 2>/dev/null || true
install -d -o "${APP_USER}" -g "${APP_USER}" "${APP_DIR}"

log "3/6 SSH: keys only, no root login"
if [[ ! -s "${KEYS}" ]]; then
  echo "No SSH key for ${APP_USER} (${KEYS} is empty)." >&2
  echo "Passwords stay ON so you are not locked out. Add a key and run this script again." >&2
else
  cat >/etc/ssh/sshd_config.d/10-quiz-night.conf <<'SSHD'
PermitRootLogin no
PasswordAuthentication no
KbdInteractiveAuthentication no
PubkeyAuthentication yes
SSHD
  sshd -t                                     # refuse to reload a broken config
  systemctl reload ssh 2>/dev/null || systemctl reload sshd
fi

log "4/6 Firewall: 22, 80, 443"
ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp comment "SSH"
ufw allow 80/tcp comment "HTTP (Let's Encrypt, redirect)"
ufw allow 443/tcp comment "HTTPS"
ufw --force enable
# Note: ports published by Docker bypass ufw. docker-compose.prod.yml publishes only
# 80 and 443 (nginx); Postgres and Redis have no published ports on purpose.

log "5/6 Docker Engine + Compose"
if ! command -v docker >/dev/null 2>&1; then
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  # shellcheck disable=SC1091
  codename="$(. /etc/os-release && echo "${VERSION_CODENAME}")"
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu ${codename} stable" \
    >/etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
usermod -aG docker "${APP_USER}"
systemctl enable --now docker

log "6/6 fail2ban for SSH"
cat >/etc/fail2ban/jail.d/sshd.local <<'JAIL'
[sshd]
enabled = true
maxretry = 5
bantime = 1h
JAIL
systemctl enable --now fail2ban
systemctl restart fail2ban

log "Done"
cat <<NEXT
Next steps (in a NEW terminal, keep this one open until the first works):
  ssh ${APP_USER}@<server-ip>
  git clone https://github.com/<you>/quiz-night.git ${APP_DIR}
  cd ${APP_DIR} && cp .env.example .env && nano .env      # domains, passwords, secrets
  bash deploy/init_letsencrypt.sh                          # once: HTTPS certificate
  bash deploy/deploy.sh                                    # every update
NEXT
