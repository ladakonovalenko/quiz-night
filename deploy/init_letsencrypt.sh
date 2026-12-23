#!/usr/bin/env bash
# Gets the first Let's Encrypt certificate for APP_DOMAIN and API_DOMAIN (run once).
#
#   cd /opt/quiz-night && bash deploy/init_letsencrypt.sh            # real certificate
#   STAGING=1 bash deploy/init_letsencrypt.sh                        # test run first
#
# nginx cannot start without a certificate, and Let's Encrypt cannot check the domain
# without nginx. So: a throw-away self-signed certificate → start nginx → ask Let's
# Encrypt through nginx (webroot) → replace the throw-away one → reload nginx.
# Renewal later is automatic (the certbot service in docker-compose.prod.yml).
#
# Before: both domains point to this server (DNS A records), ports 80/443 are open.

set -euo pipefail
cd "$(dirname "$0")/.."

COMPOSE=(docker compose -f docker-compose.prod.yml)
NAME="quiz-night"
LIVE="/etc/letsencrypt/live/${NAME}"

env_value() { grep -E "^$1=" .env | tail -n1 | cut -d= -f2- | sed 's/[[:space:]]*#.*$//'; }

[[ -f .env ]] || { echo "No .env: cp .env.example .env and fill it in." >&2; exit 1; }
APP_DOMAIN="$(env_value APP_DOMAIN)"
API_DOMAIN="$(env_value API_DOMAIN)"
EMAIL="$(env_value LETSENCRYPT_EMAIL)"
for value in "${APP_DOMAIN}" "${API_DOMAIN}" "${EMAIL}"; do
  if [[ -z "${value}" || "${value}" == *example.com* ]]; then
    echo "Set APP_DOMAIN, API_DOMAIN and LETSENCRYPT_EMAIL in .env (not example.com)." >&2
    exit 1
  fi
done

echo "==> Throw-away certificate so that nginx can start"
"${COMPOSE[@]}" run --rm --entrypoint sh certbot -c "
  mkdir -p ${LIVE} &&
  openssl req -x509 -nodes -newkey rsa:2048 -days 1 \
    -keyout ${LIVE}/privkey.pem -out ${LIVE}/fullchain.pem -subj /CN=localhost"

echo "==> Starting nginx (and what it needs)"
"${COMPOSE[@]}" up -d --build nginx

echo "==> Asking Let's Encrypt for ${APP_DOMAIN} and ${API_DOMAIN}"
"${COMPOSE[@]}" run --rm --entrypoint sh certbot -c "
  rm -rf /etc/letsencrypt/live/${NAME} /etc/letsencrypt/archive/${NAME} \
         /etc/letsencrypt/renewal/${NAME}.conf"
staging=()
[[ "${STAGING:-0}" == "1" ]] && staging=(--staging)
"${COMPOSE[@]}" run --rm --entrypoint certbot certbot certonly --webroot -w /var/www/certbot \
  "${staging[@]}" --cert-name "${NAME}" -d "${APP_DOMAIN}" -d "${API_DOMAIN}" \
  --email "${EMAIL}" --agree-tos --no-eff-email --non-interactive

echo "==> Reloading nginx with the real certificate"
"${COMPOSE[@]}" exec nginx nginx -s reload
echo "Done. Now: bash deploy/deploy.sh"
