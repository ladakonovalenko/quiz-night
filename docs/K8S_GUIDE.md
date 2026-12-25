# Kubernetes на прикладі Quiz Night

Kubernetes (k8s) — це «диспетчер» для контейнерів. Ти описуєш у YAML, **що** має
працювати («два вебпроцеси, один воркер, ось їхні налаштування»), а Kubernetes сам
стежить, щоб так і було: перезапускає впалі, розносить трафік, оновлює без простою.

Маніфести лежать у `k8s/`. У CI вони щоразу розгортаються в одноразовий кластер kind
і грають повну гру (`.github/workflows/k8s.yml`). У цьому середовищі kind не запускався:
Docker-образи завантажити неможливо (Docker Hub закритий). Тут маніфести перевірено
`kustomize build` і `kubeconform -strict` (19 обʼєктів валідні) і тестами
`backend/tests/test_k8s_files.py`.

## 1. Словник через аналогію з квіз-вечором

| Обʼєкт | Аналогія | У Quiz Night |
|---|---|---|
| **Pod** | один офіціант на зміні | один процес uvicorn (або Celery) у контейнері |
| **Deployment** | менеджер, який тримає «на зміні завжди двоє офіціантів» | `quiz-night-web` (2 поди), `quiz-night-worker` (1 под) |
| **Service** | номер телефону закладу, а не конкретного офіціанта | `quiz-night-web`: одна адреса для обох подів |
| **Ingress** | вхідні двері з вивіскою і охоронцем | HTTPS-вхід `quiz.example.com` → Service |
| **ConfigMap** | дошка з правилами вечора | `APP_ENV`, `ALLOWED_HOSTS`, `STATE_STORE`… |
| **Secret** | сейф з ключами | `JWT_SECRET`, `DATABASE_URL`… (у репозиторії лише шаблон) |
| **Job** | разове завдання перед відкриттям | `quiz-night-migrate`: міграції бази |
| **Probe** | менеджер питає «ти в нормі?» | readiness `/ready`, liveness `/health` |
| **Namespace** | окрема зала | `quiz-night` з політикою «restricted» |

## 2. Як усе зʼєднано

```mermaid
flowchart TB
  U[Телефони, ведуча, проєктор] -->|HTTPS, WebSocket| I[Ingress quiz.example.com]
  I --> S[Service quiz-night-web :80]
  S --> W1[Pod web #1]
  S --> W2[Pod web #2]
  W1 & W2 --> R[(Redis: стан гри, замки, pub/sub, черга Celery)]
  W1 & W2 --> P[(Postgres)]
  K[Pod worker: Celery + beat] --> R
  K --> P
  CM[ConfigMap] -.env.-> W1 & W2 & K
  SE[Secret] -.env.-> W1 & W2 & K
  J[Job migrate] -->|до оновлення| P
```

Чому два вебподи працюють як один сервер: стан живих ігор, замки і розсилка подій
лежать у Redis (`docs/SCALING.md`). Телефон може підʼєднатися до будь-якого пода, а
подія з іншого пода дійде через Redis pub/sub.

## 3. Файли

| Файл | Що всередині |
|---|---|
| `base/namespace.yaml` | простір `quiz-night` з Pod Security «restricted»: не root, без підвищення прав |
| `base/configmap.yaml` | не секретні налаштування; `RUN_MIGRATIONS=0`, `BACKGROUND_TASKS=celery` |
| `base/web.yaml` | Deployment (2 репліки, `maxUnavailable: 0`) + Service |
| `base/worker.yaml` | Celery з beat (`-B`), **одна** репліка, стратегія `Recreate` |
| `base/ingress.yaml` | HTTPS-вхід, таймаути 3600 с для WebSocket |
| `gateway/httproute.yaml` | той самий вхід через Gateway API |
| `jobs/migrate.yaml` | Job з `manage.py migrate` |
| `secret.example.yaml` | **шаблон** Secret і команда, як створити справжній |
| `kind/` | overlay для kind: Postgres і Redis у кластері, `smoke.sh` |

## 4. Проби: «чи готовий» і «чи живий»

```mermaid
sequenceDiagram
  participant K as kubelet
  participant P as Pod web
  participant DB as Postgres/Redis
  K->>P: GET /ready (кожні 5 с)
  P->>DB: SELECT 1, PING
  DB-->>P: ok
  P-->>K: 200 → под у Service, отримує трафік
  K->>P: GET /health (кожні 20 с)
  P-->>K: 200 → живий, не чіпаємо
  Note over K,P: База впала: /ready = 503 → под виключено з Service,<br/>але /health = 200 → НЕ перезапускаємо
```

Різниця важлива. Якщо liveness перевіряла б базу, падіння Postgres перезапускало б усі
поди по колу, і це не допомогло б. Тому `/health` базу не чіпає.

**Проби йдуть на IP пода**, тож заголовок `Host` — це IP. Django за замовчуванням
відповів би 400, і под вважався б хворим. `common/probes.py` пропускає `GET /health` і
`/ready`, що прийшли не через проксі (без `X-Forwarded-For`). Тести:
`tests/test_probes.py`.

## 5. Оновлення без простою

1. `kubectl delete job quiz-night-migrate --ignore-not-found`, потім застосувати
   `jobs/migrate.yaml` з новим образом і чекати `condition=complete`. Міграція впала —
   далі не йдемо, старі поди працюють.
2. `kubectl apply -k k8s/base` з новим тегом образу.
3. Rolling update: спершу піднімається **третій** под (`maxSurge: 1`), чекає `/ready`,
   лише тоді гасне старий (`maxUnavailable: 0`). Телефони старого пода втрачають
   сокет і перепідключаються самі (`terminationGracePeriodSeconds: 30`).
4. Worker оновлюється через `Recreate`: старий зупиняється до старту нового, щоб ніколи
   не було двох beat (інакше періодичні задачі ставилися б двічі).

## 6. Секрети

У репозиторії немає жодного значення: `secret.example.yaml` містить лише `<...>`, а тест
це перевіряє. Справжній Secret створюється командою з терміналу (є в шаблоні), у CI —
випадковими значеннями на кожен запуск. Звичайний Secret — це лише base64: хто може
читати Secrets у namespace, той бачить значення. У справжньому кластері варто
підключити зовнішнє сховище (External Secrets Operator з Google Secret Manager) і RBAC.

## 7. Ingress, WebSocket і ingress-nginx

Ingress сам по собі — лише правило; працює він через контролер. WebSocket проходить
через Ingress без окремих правил, але контролер обриває «тихе» з'єднання за таймаутом,
тому `proxy-read-timeout` і `proxy-send-timeout` = 3600 с (телефони ще й пінгують кожні 15 с).

Анотації в `ingress.yaml` — для ingress-nginx. Цей контролер Kubernetes **вивів з
підтримки в березні 2026**: нових випусків і виправлень безпеки більше немає. Для
нового кластера краще інший контролер або Gateway API (`gateway/httproute.yaml`). Сам
обʼєкт Ingress від контролера не залежить.

## 8. kind у CI

```mermaid
flowchart LR
  A[docker build] --> B[kind load]
  B --> C[Postgres + Redis у quiz-deps]
  C --> D[Namespace, ConfigMap, Secret з випадкових значень]
  D --> E[Job migrate → complete]
  E --> F[web ×2 + worker → rollout status]
  F --> G[port-forward :8080]
  G --> H[scripts/smoke_game.py → SMOKE OK]
```

Локально, якщо є Docker, kind і kubectl: `sh k8s/kind/smoke.sh` (з `KEEP=1` кластер і
port-forward лишаються, щоб подивитися на `http://localhost:8080`).

Postgres і Redis для kind живуть в окремому namespace `quiz-deps`, бо офіційні образи
стартують як root, а `quiz-night` це забороняє. Дані в `emptyDir` зникають разом з подом:
це навмисно, бо це стенд для перевірки, а не продакшн.

## 9. Коли Kubernetes, а коли ні

Для одного квізу на тиждень Kubernetes — надмірний: Render або Cloud Run дають те саме
без кластера, який треба оновлювати й оплачувати (`docs/CLOUD_GUIDE.md`). Він має сенс,
коли сервісів багато, команда вже має кластер, або потрібен однаковий спосіб деплою в
будь-яку хмару. Тут маніфести — навчальний і портфоліо-крок, перевірений у CI.

## Джерела

- [Ingress NGINX Retirement: What You Need to Know](https://kubernetes.io/blog/2025/11/11/ingress-nginx-retirement/)
- [Statement from the Kubernetes Steering and Security Response Committees](https://www.kubernetes.io/blog/2026/01/29/ingress-nginx-statement/)
