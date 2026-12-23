# Спостережуваність: логи, помилки, метрики, перевірки

## Логи

`LOG_FORMAT=json` (у продакшні) — один JSON-обʼєкт на рядок:

```json
{"time": "2026-12-23T12:23:29.109+00:00", "level": "INFO", "logger": "quiz.access",
 "message": "POST /join/SHRU6B 201 13.5ms", "request_id": "17d3386254cc6c8a5b3615ceda26ff57",
 "game_code": "SHRU6B", "instance": "web1"}
```

- **`request_id`** — у кожного HTTP-запиту свій. Приходить від nginx (`$request_id`) або з заголовка `X-Request-ID`, повертається у відповіді. Скарга «мені вилетіла помилка» з цим id знаходиться одним `grep`.
- **`game_code`** — для `/join/{code}` і для всіх рядків WebSocket-зʼєднання гри (consumer ставить його на початку `connect`).
- Токени в шляхах і повідомленнях маскуються (`token=***`, `ticket=***` — одноразовий квиток ведучої теж), зокрема в рядках uvicorn.
- Власний рядок доступу `quiz.access` замінює рядок uvicorn: той пишеться поза запитом і не знає `request_id`.
- nginx пише свій access log без query string (формат `quiz_safe`), бо там їдуть токени WebSocket, включно з JWT ведучого (аудит S-03).

Як шукати в продакшні:

```bash
docker compose -f docker-compose.prod.yml logs web | grep '"game_code": "K7MP4Q"'
docker compose -f docker-compose.prod.yml logs web | grep '"level": "ERROR"'
```

## Помилки: Sentry (необовʼязково)

Вмикається лише з `SENTRY_DSN`. Без нього пакет навіть не імпортується. Налаштування:
- `send_default_pii=False`: жодних IP, cookies і даних користувачів;
- токени в URL і query string маскуються перед відправкою (`before_send`);
- `SENTRY_TRACES_SAMPLE_RATE` (типово 0) вмикає трейси продуктивності.

## Метрики: `GET /metrics` (Prometheus)

| Метрика | Тип | Навіщо |
|---|---|---|
| `quiz_ws_connections{role}` | gauge | відкриті сокети host / team / screen на інстансі |
| `quiz_rooms` | gauge | ігри з хоча б одним сокетом на інстансі |
| `quiz_games{status}` | gauge | незавершені ігри в базі (lobby / in_progress) |
| `quiz_answers_total{result}` | counter | прийняті / відхилені відповіді |
| `quiz_ws_command_seconds{type}` | histogram | час обробки WS-команди: замок, рушій, Redis, Postgres, розсилка |
| `quiz_http_request_seconds{view,method,status}` | histogram | час HTTP-запитів; мітка — назва маршруту, а не шлях, щоб не плодити мітки |
| `quiz_celery_queue_length{queue}` | gauge | задачі, що чекають у черзі Celery |
| `quiz_answer_rejections_total{reason,arrived}` | counter | відхилені відповіді за причиною (`time_is_up`, `question_closed`…) і за тим, чи прийшли вони до дедлайну (`before_deadline` / `after_deadline` / `unknown`). `arrived="before_deadline"` з `time_is_up` після D-66 має бути 0 |
| `quiz_game_lock_wait_seconds` | histogram | скільки команда чекала на замок своєї гри: головна ознака перевантаження одного інстансу |

Кожен інстанс має свої числа, а Prometheus складає їх: `sum(quiz_ws_connections)`.

Хто може читати `/metrics`:
- **без `METRICS_TOKEN`** — лише запит, що прийшов **напряму** з localhost чи приватної мережі (10.x, 172.16–31.x, 192.168.x, IPv6 ULA). Prometheus у тій самій мережі Docker ходить на `web:8000/metrics`. Через проксі (є `X-Forwarded-For`) чи з публічної адреси — 404. Так `/metrics` закритий і там, де немає нашого nginx, наприклад на Render (аудит S-05);
- **з `METRICS_TOKEN`** — будь-хто з заголовком `Authorization: Bearer <token>`;
- у VPS-варіанті nginx додатково віддає на `/metrics` 404 назовні.

Корисні запити:

```promql
histogram_quantile(0.95, sum by (le) (rate(quiz_ws_command_seconds_bucket{type="submit_answer"}[5m])))
sum(rate(quiz_answers_total{result="rejected"}[5m])) / sum(rate(quiz_answers_total[5m]))
max(quiz_celery_queue_length) > 100
histogram_quantile(0.95, sum by (le) (rate(quiz_game_lock_wait_seconds_bucket[5m]))) > 1   # час додати інстанс
sum(rate(quiz_answer_rejections_total{arrived="before_deadline"}[5m])) > 0                         # вчасні відповіді відхиляються: регрес
```

На Render `METRICS_TOKEN` генерує Blueprint (`render.yaml`, `generateValue`): значення видно в Environment сервісу.

## Перевірки стану

| Шлях | Каже | Хто питає |
|---|---|---|
| `/health` | процес живий (без запитів до бази) | Docker `HEALTHCHECK`, Render |
| `/ready` | можна слати трафік: Postgres і (у режимі Redis) Redis відповідають; інакше 503 | `deploy/deploy.sh`, healthcheck сервісу `web` |
