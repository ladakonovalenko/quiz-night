# Хмара: Cloud Run, порівняння платформ, IAM і секрети

Тут пояснено, як Quiz Night запускається в Google Cloud Run, скільки це коштує, чим
Cloud Run відрізняється від Render, AWS і власного сервера, і що зробити тобі, щоб
задеплоїти одним запуском workflow. У цьому середовищі нічого не розгорталося: файли
перевірено тестами (`backend/tests/test_cloud_files.py`), `actionlint` і `shellcheck`.

Ціни й обмеження взято зі сторінок постачальників станом на грудень 2026 (посилання в
кінці). Вони змінюються: перед запуском перевір калькулятор Google.

## 1. Що в репозиторії

| Файл | Що робить |
|---|---|
| `deploy/cloudrun/service.yaml` | сервіс Cloud Run: образ, змінні, секрети, проби, масштабування |
| `deploy/cloudrun/migrate-job.yaml` | Cloud Run job: `manage.py migrate` новим образом **до** перемикання трафіку |
| `deploy/cloudrun/setup.sh` | одноразове налаштування проєкту (запускаєш ти, не CI) |
| `.github/workflows/deploy-cloudrun.yml` | деплой **лише вручну**: збірка → Artifact Registry → міграції → сервіс → smoke |

Образ той самий, що й для Render (кореневий `Dockerfile`: API + зібраний фронтенд на
одному сайті, D-68).

## 2. Як Quiz Night влаштований на Cloud Run

```mermaid
flowchart LR
  P[Телефони, ведуча, проєктор] -->|HTTPS + WebSocket| GFE[Google Front End]
  GFE --> R1[Cloud Run інстанс 1]
  GFE --> R2[Cloud Run інстанс 2..3]
  R1 & R2 -->|Unix-сокет /cloudsql| SQL[(Cloud SQL Postgres)]
  R1 & R2 -->|стан гри, замки, pub/sub| RD[(Redis)]
  SM[Secret Manager] -.секрети при старті.-> R1 & R2
  GH[GitHub Actions] -->|OIDC → WIF, без ключів| AR[Artifact Registry]
  AR --> R1
```

Ключові рішення в `service.yaml`:

| Налаштування | Значення | Чому |
|---|---|---|
| `timeoutSeconds` | 3600 | WebSocket для Cloud Run — один довгий HTTP-запит, і він закривається на таймауті; максимум 60 хв. Телефон сам перепідключається (перевірено e2e і Locust-штормом перепідключень) |
| `sessionAffinity` | true | перепідключення по змозі йде на той самий інстанс. Це «best effort», тому коректність від нього не залежить: стан гри і розсилка в Redis |
| `cpu-throttling` | false | білінг за інстанс: CPU не відбирається між запитами. Потрібно, бо таймери питань і `BACKGROUND_TASKS=inline` (звіт після гри) працюють поза HTTP-запитом |
| `minScale` / `maxScale` | 0 / 3 | між вечорами нуль інстансів і нуль оплати за CPU; 3 обмежує рахунок і кількість з'єднань з базою (3 × `DB_POOL_SIZE` 5 = 15) |
| `containerConcurrency` | 250 | кожен відкритий сокет — «запит»; 250 на інстанс × 3 = 750 сокетів |
| `startupProbe` | `/ready` | ревізія, що не бачить Postgres або Redis, не отримує трафік; стара працює далі |
| `livenessProbe` | `/health` | процес завис — Cloud Run його перезапускає |
| Секрети | `secretKeyRef` | значення лише в Secret Manager; у YAML — тільки назви |

**Проби за IP.** Платформи (Cloud Run, kubelet) шлють проби прямо на контейнер, і в
заголовку `Host` стоїть IP, а не домен. Django відповідав би 400, і платформа
перезапускала б здоровий інстанс. Тому `common/probes.py` для `GET /health` і `/ready`
без `X-Forwarded-For` (тобто не через проксі) підставляє дозволений хост. Решта шляхів
перевіряє Host як раніше. Тести спершу впали, потім пройшли (`tests/test_probes.py`).

**База через сокет.** Cloud Run підключає Cloud SQL як Unix-сокет у `/cloudsql/...`.
`DATABASE_URL` має вигляд `postgresql://quiz:<пароль>@/quiz?host=/cloudsql/<проєкт>:<регіон>:<інстанс>`;
`database_config` тепер бере `host` із query (тест `test_database_url_with_a_unix_socket_host`).

**Redis.** Потрібен обовʼязково (кілька інстансів, таймери, pub/sub). Два варіанти:
- **Memorystore** (Google): приватна IP у VPC, тому сервісу треба Direct VPC egress
  (анотація `run.googleapis.com/network-interfaces`). Basic M1 тарифікується за
  провізовані GiB: 1 GiB × $0.049/год ≈ **$35.8/міс**.
- **Зовнішній керований Redis** з TLS (`rediss://...`): без VPC, ціна — за тарифом
  постачальника. Для невеликого квізу це зазвичай дешевше; затримка між хмарами
  додає кілька мілісекунд до кожної команди.

## 3. Скільки це коштує (оцінка)

Одиничні ціни Cloud Run (us-central1, рівень 1; Європа може бути дорожчою), білінг за
інстанс: CPU $0.000018 за vCPU-секунду, памʼять $0.000002 за GiB-секунду; безкоштовно
щомісяця 240 000 vCPU-секунд і 450 000 GiB-секунд на платіжний акаунт.

| Сценарій | Cloud Run | Cloud SQL | Redis | Разом |
|---|---|---|---|---|
| **A.** 4 вечори × 4 год, `minScale 0`, 1 vCPU / 512 MiB | 57 600 vCPU-с і 28 800 GiB-с — у межах безкоштовного: **$0** | db-f1-micro, 10 GB: ~**$9.4** (приклад Google) | зовнішній: за тарифом; Memorystore: ~$35.8 | **~$9–45** |
| **B.** Завжди 1 інстанс (`minScale 1`) | 2 592 000 vCPU-с: **≈ $44** після безкоштовного | ~$9.4 | як вище | **~$53–90** |

Розрахунок B: (2 592 000 − 240 000) × 0.000018 = $42.34 за CPU і
(1 296 000 − 450 000) × 0.000002 = $1.69 за памʼять. Сюди не входять трафік назовні,
зберігання образів і бекапи бази: на малих обсягах це центи, але бюджет з
алертом обовʼязковий (§6).

Висновок: для квізу раз на тиждень Cloud Run з `minScale 0` дешевий, а основна сума —
база і Redis, які працюють цілодобово.

## 4. Порівняння платформ

| | **Render** (зараз) | **Cloud Run** | **AWS App Runner** | **AWS ECS Fargate + ALB** | **VPS** (свій сервер) |
|---|---|---|---|---|---|
| WebSocket | так | так, до 60 хв на з'єднання | **ні** (обмеження сервісу) | так, через ALB | так |
| Масштабування | вручну / план | авто, до нуля | авто | авто (налаштовуєш сам) | вручну |
| Холодний старт | free: засинає через 15 хв, прокидається ~1 хв | секунди при `minScale 0` | — | немає (задачі працюють) | немає |
| Postgres / Redis | керовані в тому ж кабінеті | Cloud SQL / Memorystore або зовнішні | RDS / ElastiCache | RDS / ElastiCache | сам: Docker, бекапи, оновлення |
| Секрети | змінні сервісу, `generateValue` | Secret Manager + IAM | Secrets Manager | Secrets Manager + IAM-ролі задач | `.env` на диску |
| Деплой без ключів | Blueprint з GitHub | WIF (OIDC) | — | OIDC-роль | SSH-ключ |
| Хто відповідає за ОС | платформа | платформа | платформа | платформа | **ти** (оновлення, firewall) |
| Для Quiz Night | найпростіше | гнучко, платиш за використання | не підходить | надлишково для одного сервісу | дешево за фіксовану ціну, але вся робота на тобі |

App Runner, крім відсутності WebSocket, з 30 квітня 2026 закритий для нових клієнтів,
тому його варто розглядати лише як історичну альтернативу.

## 5. IAM, сервісні акаунти, найменші права

Аналогія: **сервісний акаунт** — це бейдж співробітника. Не дають усім бейдж
директора («Owner»), а кожному — доступ лише до своїх дверей.

| Хто | Акаунт | Ролі | Чому саме ці |
|---|---|---|---|
| Застосунок | `quiz-night-run` | `roles/cloudsql.client`; `secretmanager.secretAccessor` **на кожен секрет окремо** | підключитися до бази і прочитати свої 5 секретів; нічого не створює і не видаляє |
| GitHub Actions | `quiz-night-deploy` | `roles/run.developer`; `artifactregistry.writer` **на один репозиторій**; `iam.serviceAccountUser` **лише на** `quiz-night-run` | зібрати образ, оновити сервіс і job; запустити їх від імені runtime-акаунта, але не від будь-якого |
| Ти | свій Google-акаунт | Owner | одноразове налаштування і публічний доступ |

**Workload Identity Federation замість ключів.** GitHub видає workflow короткий OIDC-токен
(«я — workflow репозиторію X, гілка main»). Google перевіряє підпис і умову провайдера
`assertion.repository == '<твій репо>' && assertion.ref == 'refs/heads/main'` і видає
токен на години, а не назавжди. JSON-ключа немає, тож немає чого вкрасти з
GitHub Secrets. Тест перевіряє, що у workflow немає `credentials_json` і `secrets.`.

```mermaid
sequenceDiagram
  participant W as GitHub workflow
  participant GH as GitHub OIDC
  participant STS as Google STS (WIF)
  participant IAM as IAM Credentials
  participant CR as Cloud Run
  W->>GH: дай токен (permissions: id-token: write)
  GH-->>W: JWT: repo, ref, sha
  W->>STS: обміняй JWT (provider перевіряє repo і main)
  STS-->>W: федеративний токен
  W->>IAM: дай токен акаунта quiz-night-deploy
  IAM-->>W: короткий access token
  W->>CR: run jobs execute / services replace
```

**Захист середовища.** Workflow використовує GitHub Environment `cloudrun`: додай у ньому
обовʼязкового рецензента, і кожен деплой чекатиме твого підтвердження.

## 6. Мережа, сховище, VPC

- **VPC** — приватна мережа проєкту. Cloud SQL тут доступний через вбудований
  конектор (сокет), тож VPC не потрібен. Memorystore має лише приватну IP: тоді
  сервісу треба Direct VPC egress у ту ж мережу, і трафік до Redis не виходить в інтернет.
- **Ingress.** Сервіс публічний (телефони гравців), тому після першого деплою один раз:
  `gcloud run services add-iam-policy-binding quiz-night --region <регіон> --member=allUsers --role=roles/run.invoker`.
  Якщо організаційна політика забороняє `allUsers`, це роблять через адміністратора.
- **Cloud Storage / S3** — сховище файлів (обʼєктів). Quiz Night зараз файлів не зберігає:
  CSV з результатами будується на льоту. Якби зʼявилися завантаження (картинки до
  питань), їх клали б у бакет з доступом лише для `quiz-night-run`, а браузеру давали б
  підписані посилання на кілька хвилин. Локальний диск контейнера Cloud Run тимчасовий.
- **Бюджет.** Billing → Budgets & alerts: бюджет, наприклад, $20 з листами на 50/90/100 %.
  Бюджет **не зупиняє** витрати сам, лише попереджає.

## 7. Твоя частина (один раз)

1. Створи проєкт у Google Cloud і привʼяжи платіжний акаунт. Одразу додай бюджет з
   алертами (§6).
2. Відкрий Cloud Shell і запусти:
   ```bash
   git clone <твій репо> && cd quiz-night
   PROJECT_ID=<id> REGION=europe-west1 GITHUB_REPO=<owner>/quiz-night sh deploy/cloudrun/setup.sh
   ```
   Скрипт попросить пароль бази і `REDIS_URL` у прихованому полі. Секрети JWT, Django і
   метрик він згенерує сам і покладе в Secret Manager.
3. Додай у GitHub **змінні** (не секрети), які скрипт надрукує наприкінці:
   Settings → Secrets and variables → Actions → Variables.
4. Settings → Environments → `cloudrun` → Required reviewers: ти.
5. Actions → **Deploy to Cloud Run** → Run workflow. Перший запуск зупиниться на smoke-кроці
   з 403 і підказкою: виконай команду з §6 (публічний доступ) і запусти workflow ще раз.
6. Відкрий `https://<APP_HOST>`: має бути стартова сторінка; зіграй тестову гру
   (`scripts/smoke_game.py` з `docs/DEPLOY_CHECKLIST.md`).

Перед вечором квізу: `minScale 1` на час гри (`gcloud run services update quiz-night
--min-instances 1`) або просто розбуди сайт за кілька хвилин до старту.

## Джерела

- Cloud Run: [WebSockets](https://docs.cloud.google.com/run/docs/triggering/websockets),
  [session affinity](https://docs.cloud.google.com/run/docs/configuring/session-affinity),
  [health checks](https://docs.cloud.google.com/run/docs/configuring/healthchecks),
  [ціни](https://cloud.google.com/run/pricing?hl=bg)
- [Cloud SQL: приклади цін](https://cloud.google.com/sql/docs/postgres/pricing-examples?hl=en)
- [Memorystore for Redis: ціни](https://cloud.google.com/memorystore/redis/pricing)
- [google-github-actions/auth](https://github.com/google-github-actions/auth),
  [GitHub: OIDC у Google Cloud](https://docs.github.com/en/actions/how-tos/secure-your-work/security-harden-deployments/oidc-in-google-cloud-platform)
- [App Runner release notes](https://docs.aws.amazon.com/apprunner/latest/relnotes/relnotes.html),
  [App Runner і WebSocket](https://discuss.streamlit.io/t/deploying-on-aws-app-runner/85000/5)
- [Render: free web services](https://render.com/docs/free)
