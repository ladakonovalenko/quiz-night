# PR 09 · Спостережуваність і підготовка до продакшну

**Гілка:** `feat/09-ops` → `main`

## Що зроблено
- **JSON-логи** (`LOG_FORMAT=json`): `request_id` (від nginx або `X-Request-ID`, повертається у відповіді), `game_code` (REST і WebSocket), instance. Токени маскуються. Власний рядок доступу замість uvicorn (D-50).
- **Sentry** лише з `SENTRY_DSN`, без персональних даних, токени маскуються (D-51).
- **`/metrics`** (Prometheus): сокети за ролями, кімнати, ігри, відповіді, час WS-команд і HTTP-запитів, довжина черги Celery. Необов'язковий `METRICS_TOKEN`.
- **`/ready`**: Postgres і Redis, 503 якщо ні (D-52).
- **Продакшн** (D-53): multi-stage Dockerfile від не-root, `docker-compose.prod.yml` (2 web, worker, beat, nginx, certbot, Postgres, Redis без відкритих портів), nginx (WS, статика, gzip, заголовки безпеки, HTTPS), `deploy/setup_server.sh`, `deploy/init_letsencrypt.sh`, `deploy/deploy.sh` (бекап → міграції → старт → `/ready` → відкат при невдачі).
- CI `ops.yml`: shellcheck, `docker compose config`, збирання образів, `nginx -t` в образі.
- Документація: `docs/DEPLOY_VPS.md`, `docs/OBSERVABILITY.md`, нові змінні в `.env.example`.
- `start.sh`: `--no-server-header`; healthcheck перевіряє `/health`.

## Як перевірено
- Нові тести: логи, request id, Sentry, `/ready`, `/metrics` (зокрема WS-лічильники через справжні сокети), продакшн-файли (порти, секрети, не-root, заголовки nginx, скрипти).
- Шаблон nginx запущено на локальному nginx перед справжнім Django з prod-налаштуваннями: усі заголовки, SPA, gzip, кеш, `/metrics` 404, WSS, відмова чужому Origin (4403), відмова TLS 1.1.
- shellcheck чистий.

## Ризики
- Docker тут недоступний: збирання образів і `nginx -t` у nginx 1.27 перевіряє лише CI `ops.yml`, який іще ніде не запускався.
- Справжній деплой (VPS, DNS, Let's Encrypt) не виконувався — твоя частина.
- `deploy.sh` не відкочує базу. Міграції мають бути сумісні з попередньою версією; бекап є в `backups/`.

## Чекліст
- [x] Тести зелені, ruff і mypy чисті
- [x] Жодних справжніх доменів, IP, ключів чи паролів
- [x] Нічого не задеплоєно
