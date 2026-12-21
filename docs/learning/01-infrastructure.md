# Етап 1 — Інфраструктура

## Що ми побудували

Ми звели «будмайданчик», на якому стоятиме весь проєкт. Є бекенд, який уміє одне: відповідати на `GET /health` «я живий». Є фронтенд із трьома окремими зонами (ведучий, команда, екран), і він уже звертається до бекенду. Docker Compose одною командою піднімає API, Postgres і Redis. На кожен push GitHub сам запускає лінтер, тести й збірку. Справжньої логіки ще немає, зате будь-яку нову фічу тепер одразу можна запустити, перевірити тестами й пропустити через CI.

## Діаграма: як усе з'єднано в dev

```mermaid
flowchart LR
    subgraph Browser["Браузер"]
        H["/host — ноутбук"]
        P["/play — телефон"]
        S["/screen — проєктор"]
    end

    subgraph Local["Твій комп'ютер"]
        V["Vite dev server<br/>:5173<br/>(npm run dev)"]
        subgraph Compose["docker compose"]
            A["api (FastAPI)<br/>:8000"]
            PG[("postgres:16<br/>:5432")]
            R[("redis:7<br/>:6379")]
        end
    end

    Browser -- "HTML/JS/CSS" --> V
    Browser -- "fetch /health<br/>(CORS: Origin = :5173)" --> A
    A -. "етап 2" .-> PG
    A -. "етап 6" .-> R
```

І що відбувається при кожному push:

```mermaid
flowchart LR
    Push["git push"] --> GH["GitHub Actions"]
    GH --> B["backend.yml<br/>ruff → pytest<br/>(+ сервіси postgres, redis)"]
    GH --> F["frontend.yml<br/>typecheck → lint → vitest → build"]
    B --> OK{"усе зелене?"}
    F --> OK
    OK -- так --> M["✅ можна мерджити"]
    OK -- ні --> X["❌ видно, що зламалось"]
```

## Карта файлів

| Файл | За що відповідає | Ключове |
|---|---|---|
| `backend/app/config.py` | Налаштування з env-змінних і `.env` | `Settings`, `check_production_secrets`, `get_settings` |
| `backend/app/main.py` | Збирає застосунок: CORS, роутери | `create_app(settings)`, `app` |
| `backend/app/deps.py` | Спільні залежності FastAPI | `get_app_settings`, `SettingsDep` |
| `backend/app/api/health.py` | `GET /health` | `HealthResponse`, `health` |
| `backend/tests/conftest.py` | Фікстури: тестові налаштування, HTTP-клієнт | `settings`, `client` |
| `backend/tests/test_*.py` | Тести health, CORS, конфігу | — |
| `backend/pyproject.toml` | Правила ruff і pytest | `asyncio_mode = "auto"` |
| `backend/requirements*.txt` | Зафіксовані версії залежностей | — |
| `backend/Dockerfile` | Production-образ API | non-root, `$PORT`, `HEALTHCHECK` |
| `docker-compose.yml` | Локальне оточення api + postgres + redis | `healthcheck`, `depends_on` |
| `frontend/vite.config.ts` | Vite, Tailwind, vitest, `envDir` | — |
| `frontend/src/theme/theme.css` | **Усі** кольори, шрифти, радіуси | `@theme` |
| `frontend/src/i18n/uk.ts` | **Усі** тексти UI | `t` |
| `frontend/src/router.tsx` | Маршрути трьох зон | `router` |
| `frontend/src/zones/*/` | Layout і сторінки кожної зони | `HostLayout`, `PlayLayout`, `ScreenLayout` |
| `frontend/src/lib/urls.ts` | Чиста логіка адрес | `normalizeBaseUrl`, `toWebSocketUrl` |
| `frontend/src/lib/config.ts` | Адреси API/WS з env | `API_URL`, `WS_URL` |
| `frontend/src/components/ApiStatus.tsx` | Бейдж «сервер працює» | — |
| `frontend/vercel.json` | Усі шляхи → `index.html` на Vercel | — |
| `.github/workflows/*.yml` | CI | — |
| `.env.example`, `.gitignore`, `.gitattributes`, `.editorconfig` | Гігієна репозиторію | — |

## Розбір ключових фрагментів

### 1. Фабрика застосунку + налаштування в `app.state`

```python
def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(title=settings.app_name, version=__version__)
    app.state.settings = settings
    ...
```

**Чому так.** Будь-який тест може зібрати *свій* застосунок зі *своїми* налаштуваннями, а спільний глобальний стан між тестами не ділиться. Це знадобиться вже на етапі 2: тестова БД, інший секрет.

**Реальна помилка, яку зловив тест.** У першій версії `/health` брав налаштування через `Depends(get_settings)`, тобто з глобального кешу, а не з того застосунку, який створив тест. Тест чекав `env: "test"`, а отримав `"dev"`. Виправлення: залежність читає `request.app.state.settings`:

```python
def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings
```

Мораль: тест на «очевидний» ендпоінт усе одно потрібен.

### 2. Прод не запуститься зі слабким секретом

```python
@model_validator(mode="after")
def check_production_secrets(self) -> Self:
    if self.app_env == "prod":
        if self.jwt_secret == DEFAULT_JWT_SECRET:
            raise ValueError("JWT_SECRET must be set in production")
```

**Чому так.** Принцип *fail fast*: краще, щоб сервер упав при старті з ясним повідомленням, ніж тихо працював із секретом `change-me`, яким будь-хто може підписати собі JWT ведучого.

### 3. CORS: лише одна адреса

```python
app.add_middleware(CORSMiddleware, allow_origins=[settings.frontend_origin], allow_credentials=False, ...)
```

**Чому `allow_credentials=False`.** JWT ми передаватимемо в заголовку `Authorization`, а не в cookie. Credentials потрібні лише для cookie, а без них конфігурація простіша й безпечніша.

### 4. Тема в одному файлі (Tailwind v4)

```css
@theme {
  --color-primary: #ffb020;
  --radius-card: 1rem;
}
```

Tailwind сам створює класи `bg-primary`, `text-primary`, `rounded-card`, і кожен із них посилається на змінну: `background-color: var(--color-primary)`. **Чому так:** коли прийдуть макети з Figma, ти міняєш значення в одному файлі, а компоненти не чіпаєш.

### 5. Тести без справжнього сервера

```python
transport = ASGITransport(app=app)
async with AsyncClient(transport=transport, base_url="http://test") as ac:
    yield ac
```

**Чому так.** `httpx` викликає FastAPI-застосунок прямо в тому ж процесі, без мережі й без портів. Тест іде за мілісекунди, і в CI немає проблем із зайнятими портами.

### 6. `depends_on` + `healthcheck`

```yaml
depends_on:
  postgres:
    condition: service_healthy
```

**Чому так.** Звичайний `depends_on` чекає лише *запуску* контейнера Postgres, а не моменту, коли база готова приймати з'єднання. З `service_healthy` API стартує тільки після того, як `pg_isready` відповів «так».

## Нові поняття (з аналогіями)

```mermaid
flowchart TB
    subgraph Analogy["Кав'ярня як аналогія"]
        C["docker compose = менеджер зміни:<br/>одним рішенням кличе бариста, касира й кухаря"]
        HC["healthcheck = «ти вже готовий?»<br/>перед відкриттям дверей"]
        CI["GitHub Actions = санінспектор,<br/>що перевіряє кухню після кожної зміни меню"]
        CORS["CORS = фейс-контроль, який виконує браузер:<br/>сервер дає список гостей, браузер не пускає чужих"]
    end
```

- **Docker Compose** — це опис кількох контейнерів, які працюють разом. Аналогія: менеджер зміни, який одною командою кличе всіх працівників, і кожен знає свою роль та адресу (`postgres`, `redis` — це імена, за якими сервіси знаходять один одного).
- **Health check** — запитання «ти живий і готовий?». Його ставлять Docker, Render і CI. Аналогія: перш ніж відчинити двері кав'ярні, менеджер перевіряє, чи кавомашина вже нагрілась.
- **CORS** — механізм *браузера*, а не сервера. Сервер лише каже: «відповіді для `localhost:5173` показуй». Запит із чужого сайту сервер усе одно обробить, але браузер не віддасть відповідь JavaScript-у. Аналогія: список гостей на вході. Сервер його складає, а пускає чи не пускає охоронець-браузер. Тому CORS **не замінює автентифікацію**: `curl` про CORS не знає взагалі.
- **CI (Continuous Integration)** — автоматична перевірка кожного push на чистій машині. Ловить «у мене працює»: забутий файл, залежність, яка є лише локально, неправильні кінці рядків.
- **Змінні оточення + `.env`** — конфіг, який живе поза кодом. Той самий образ можна запустити в dev і prod, міняються лише змінні.
- **Фабрика застосунку** (`create_app`) — функція, яка збирає застосунок за переданими налаштуваннями, а не модуль, який створює його «раз і назавжди».

## Підводні камені, які ми обійшли

| Камінь | Що сталося б | Як обійшли |
|---|---|---|
| Windows-кінці рядків `\r\n` | Скрипти в Linux-контейнерах і CI падають із `\r: command not found` | `.gitattributes`: `* text=auto eol=lf` |
| `.env` у git | Секрети в публічному репо назавжди (навіть після видалення — в історії) | `.gitignore` + `.env.example` без секретів |
| Глибоке посилання на Vercel (`/screen/ABC`) | 404, бо такого файлу немає | `vercel.json` з rewrite на `index.html` |
| API стартує раніше за Postgres | Помилка з'єднання при старті | `healthcheck` + `condition: service_healthy` |
| `ws://` на HTTPS-сайті | Браузер блокує «mixed content» | `toWebSocketUrl`: `https → wss` (з тестом) |
| Секрети у фронтенді | Усе з `import.meta.env` потрапляє в бандл | Vite віддає в браузер лише `VITE_*` |
| Контейнер від root | Більша шкода при зламі | `USER appuser` у Dockerfile |
| Глобальні налаштування в тестах | Тести залежать від твого `.env` | `Settings(_env_file=None, ...)` + `app.state` |

## Як це перевірити і як читати тести

**Backend** (`backend/tests/`):
- `test_health.py`: три тести. Структура **Arrange → Act → Assert**: клієнт готує фікстура (arrange), ми робимо запит (act) і перевіряємо статус та тіло (assert). Тести CORS передають заголовок `Origin` так, як це зробив би браузер, і дивляться, чи прийшов `access-control-allow-origin`.
- `test_config.py`: `pytest.raises(ValidationError, match=...)` перевіряє, що помилка *виникла* і що в ній *правильний текст*.
- Чому `async def test_...` працює без декоратора: у `pyproject.toml` стоїть `asyncio_mode = "auto"`.

**Frontend** (`frontend/src/lib/urls.test.ts`):
- `describe` групує тести однієї функції, `it` описує одне правило людською мовою. Назви тестів читаються як специфікація: «maps https to wss (required on a deployed site)».

## Питання на співбесіді

1. **Що таке CORS і хто його застосовує?**
   Це політика браузера, яка дозволяє чи забороняє JS-у читати відповіді з іншого origin. Сервер повідомляє дозволені origin через заголовки, а блокує браузер. CORS не захищає від `curl` і не замінює автентифікацію.
2. **Навіщо `healthcheck`, якщо є `depends_on`?**
   `depends_on` чекає старту контейнера, а не готовності сервісу. `condition: service_healthy` чекає, поки health check пройде.
3. **Навіщо фабрика `create_app()` замість глобального `app`?**
   Тести можуть створювати ізольовані застосунки з різними налаштуваннями (тестова БД, інший секрет), і стан між ними не ділиться.
4. **Як ви тримаєте секрети поза репозиторієм?**
   `.env` у `.gitignore`, `.env.example` як шаблон, у проді змінні задаються в панелі хостингу, а застосунок у режимі prod відмовляється стартувати зі слабким `JWT_SECRET`.
5. **Що робить CI у вашому проєкті?**
   На кожен push і PR: ruff і pytest (з реальними Postgres і Redis як сервісами) для бекенду; typecheck, lint, vitest і build для фронтенду. Зламаний код видно до мерджу.

## Спробуй самостійно

1. **Додай колір.** Створи в `theme.css` змінну `--color-accent: #7c5cff;`, а в `HomePage.tsx` дай заголовку клас `text-accent`. Переконайся, що колір змінився, і подивись у DevTools, що клас посилається на `var(--color-accent)`.
2. **Зламай і полагодь тест.** У `config.py` тимчасово заміни `MIN_PROD_SECRET_LENGTH = 32` на `8` і запусти `pytest`. Подивись, який саме тест упав і що написано у звіті. Поверни значення назад.
