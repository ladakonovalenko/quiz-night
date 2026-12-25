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

Сервер вмикається лише з `SENTRY_DSN`, браузер лише з `SENTRY_FRONTEND_DSN` (окремий
проєкт у Sentry). Без DSN нічого не відправляється, і це перевіряє тест
(`tests/test_sentry.py`: подій у транспорті нуль).

**Сервер** (`common/observability.py`): Django, Celery (з моніторами beat-задач) і помилки
логів рівня ERROR; помилки WebSocket-консюмера Channels потрапляють туди через
`logger.exception`. Release: `APP_RELEASE`, інакше `quiz-night@<коміт Render>`, інакше версія.
Перед відправкою (`before_send`, `before_breadcrumb`):
- прибираються тіло запиту, cookies, змінні оточення і `user`;
- із заголовків лишаються тільки безпечні (`User-Agent`, `Accept`…), тобто без
  `Authorization`, `Cookie`, `X-CSRF-Token`;
- `token`, `team_token`, `screen_token`, `ticket` в URL, повідомленнях і breadcrumbs стають `***`;
- **локальні змінні кадрів не відправляються** (`include_local_variables=False`). Тест знайшов,
  що стандартний фільтр Sentry ховає змінні лише за іменем, і рядок `query` з `ticket=...`
  проходив у звіт.

Тест ловить справжній конверт події через підмінений транспорт і шукає в ньому кожен
секрет (JWT, токен команди, квиток, пароль, CSRF).

**Браузер** (`frontend/src/lib/sentry.ts`): сервер вписує в `index.html`
`<meta name="quiz-sentry" content='{"dsn","release","environment"}'>` і додає хост DSN до
CSP `connect-src`. Без мета-тега `@sentry/react` навіть не завантажується: це окремий
чанк, що підтягується через `import()`. Звіти фільтруються так само: без cookies,
заголовків (крім `User-Agent`), `user`, токенів у URL і фрагмента `#t=` проєктора.
Ловляться неперехоплені й відновлювані помилки React (`onUncaughtError`, `onRecoverableError`).
DSN браузера публічний за задумом Sentry: він дозволяє лише надсилати події.

`SENTRY_TRACES_SAMPLE_RATE` (типово 0) вмикає трейси на сервері; у браузері трейсів немає.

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
| `quiz_ready{check}` | gauge | 1/0 для кожної перевірки `/ready` (database, redis): на ній алерт «інстанс не готовий» без окремого blackbox-експортера |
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

## Prometheus і Grafana: профіль `observability`

```bash
docker compose --profile observability up --build          # API + Prometheus + Grafana
docker compose --profile scaling --profile observability up --build   # те саме з web1 і web2
```

Windows: `.\scripts\observability_demo.ps1 -Load` (піднімає профіль, чекає готовності,
дає навантаження Locust і пише, які скріншоти зробити).

| Що | Де | Файл |
|---|---|---|
| Prometheus | http://localhost:9090 (лише 127.0.0.1) | `deploy/observability/prometheus/prometheus.yml` |
| Правила й алерти | Prometheus → Alerts | `deploy/observability/prometheus/rules/quiz.rules.yml` |
| Тести правил | `promtool test rules` (CI: ops) | `rules/quiz.rules.test.yml` |
| Grafana | http://localhost:3000/d/quiz-night | `deploy/observability/grafana/` |

Prometheus знаходить інстанси через DNS мережі compose (`api`, `web1`, `web2`): ім'я, якого
немає, просто не дає цілей, а `--scale api=3` дає три. `METRICS_TOKEN` з `.env` контейнер
записує у файл при старті; в репозиторії токена немає.

Дашборд «Quiz Night»: готові інстанси, активні кімнати, сокети за ролями, відповіді за
хвилину (і відхилені за причиною), latency HTTP і WebSocket p50/p95, очікування замка,
помилки 5xx і їхня частка, запити за маршрутами, черга Celery, цілі скрейпу. Datasource і
дашборд підтягуються автоматично (provisioning), редагування в UI вимкнене.

Алерти:

| Алерт | Умова | Скільки триває |
|---|---|---|
| `QuizInstanceDown` | `up == 0` | 2 хв |
| `QuizNotReady` | будь-яка `quiz_ready == 0` на інстансі | 2 хв |
| `QuizErrorSpike` | частка 5xx > 5 % і > 0.2 запиту/с | 5 хв |
| `QuizSlowRequests` | HTTP p95 > 0.5 с | 10 хв |
| `QuizCeleryBacklog` | у черзі > 50 задач | 10 хв |

Пороги стартові: їх варто підкрутити після кількох справжніх вечорів. Alertmanager
(куди слати сповіщення) не входить: Prometheus показує алерти у себе.

### Перевірено тут (25.12.2026)

Grafana і образи з Docker Hub у цьому середовищі недоступні, тож перевірено так:
справжній Prometheus 3.17.0, два інстанси в prod-режимі за nginx
(`loadtest/serve_local.sh`), Locust. Усі 19 запитів дашборду повернули живі дані через
API Prometheus. `promtool test rules`: 7 сценаріїв зелені.

Два прогони Locust: 100 команд × 8 питань і 150 команд × 12 питань із перепідключенням
усіх на 6-му. Прийнято 800/800 і 1 800/1 800 відповідей.

![Сокети, відповіді за хвилину, HTTP p95](img/prometheus-load-1.png)
![WS p95, черга Celery, готові інстанси](img/prometheus-load-2.png)
![Алерти під час другого прогону](img/prometheus-alerts.png)

Що показали графіки:
- **Черга Celery** росла (2, потім 5 звітів про ігри), поки воркер не працював, і впала до 0
  за ~25 с після його запуску. Це ситуація, яку ловить `QuizCeleryBacklog`.
- **HTTP p95 ≈ 1.7 с** у другому прогоні. За маршрутами видно, що це `join`: 150 приєднань
  із темпом 50/с, ~17 % із них тривали 1–2.5 с (гістограма), решта маршрутів < 0.06 с.
  `QuizSlowRequests` перейшов у Pending, але не спрацював: сплеск коротший за 10 хв.
  Клієнтська метрика Locust «join → lobby snapshot» цього не бачила, бо відлік у ній
  починається після REST-запиту.
- **`submit_answer` p95 ≈ 3.2 с** (оцінка за бакетами; у клієнта максимум 2.8 с) у мить,
  коли 50 команд однієї гри відповідають разом; очікування замка гри p95 ≈ 2.3 с. Усі
  відповіді прийняті, бо команди слали їх за 2 с до дедлайну, а дедлайн рахується за
  часом приходу (D-66).

Скріншоти Grafana робить `scripts/observability_demo.ps1` (див. вище): вони будуть
`docs/img/grafana-dashboard.png` і `docs/img/grafana-latency.png`.

## Перевірки стану

| Шлях | Каже | Хто питає |
|---|---|---|
| `/health` | процес живий (без запитів до бази) | Docker `HEALTHCHECK`, Render |
| `/ready` | можна слати трафік: Postgres і (у режимі Redis) Redis відповідають; інакше 503 | `deploy/deploy.sh`, healthcheck сервісу `web` |
