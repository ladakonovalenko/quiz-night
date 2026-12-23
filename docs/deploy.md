# Деплой Quiz Night

> Варіант із власним сервером (nginx, HTTPS, два інстанси, Celery) — у [`DEPLOY_VPS.md`](DEPLOY_VPS.md). Тут — найпростіший шлях: Render і Vercel.

Схема: **backend** (Django + Channels + WebSocket) на **Render** — це постійний процес, бо Vercel не тримає WebSocket-з'єднання. Поруч на Render живуть **Postgres** і **Key Value** (Redis-сумісне сховище). **Frontend** (статичний Vite-білд) розміщується на **Vercel**.

```mermaid
flowchart LR
    U["Телефони · ноутбук · проєктор"] -- HTTPS --> V["Vercel<br/>frontend (static)"]
    U -- "HTTPS + WSS" --> W["Render Web Service<br/>backend (Docker)"]
    W -- "internal URL" --> PG[("Render Postgres")]
    W -- "internal URL" --> KV[("Render Key Value<br/>(Valkey/Redis)")]
```

> Інструкцію перевірено з документацією Render станом на грудень 2026 року. Назви кнопок у панелях хостингів інколи змінюються, але кроки лишаються тими самими.

## 0. Перед початком

- Репозиторій на GitHub з цим проєктом.
- Акаунти на [render.com](https://render.com) і [vercel.com](https://vercel.com) (вхід через GitHub).
- Згенеруй **два** секрети (для JWT і для Django) і збережи їх у менеджері паролів:
  ```powershell
  python -c "import secrets; print(secrets.token_urlsafe(48))"
  ```

### Безкоштовний тариф: що треба знати

| Обмеження Render Free | Що це означає для квізу |
|---|---|
| Веб-сервіс засинає після **15 хв** без HTTP-запитів і WebSocket-повідомлень; прокидається **приблизно хвилину** | Під час гри клієнти пінгують кожні 15 с, тож сервер не засне. **За 5 хвилин до гри відкрий `https://<api>/health`**, щоб його розбудити. |
| Free Postgres: 1 ГБ і **строк дії 30 днів** | Для демо й портфоліо — норм. Для регулярних ігор потрібен платний план. |
| Free Key Value і free web service Render може будь-коли перезапустити (дані Key Value при цьому зникають) | Гра продовжиться: сервер відтворить її з Postgres (фаза, питання, таймер, відповіді, табло) на наступній дії будь-кого з гравців. Підключені телефони нічого не помітять, крім можливої паузи на кілька секунд під час перезапуску. |
| Pre-deploy command лише на платних сервісах | На free міграції запускаються при старті контейнера: `RUN_MIGRATIONS=1` (див. `backend/start.sh`). |

Для справжнього вечора в барі краще взяти платні інстанси: вони не засинають і не перезапускаються випадково.

## 1. Postgres на Render

1. **New → Postgres**.
2. Name: `quiz-night-db`, Region: найближчий (наприклад, Frankfurt). **Усі сервіси мають бути в одному регіоні**, інакше внутрішні адреси не працюватимуть.
3. Plan: Free (для демо) → **Create Database**.
4. Коли статус стане *Available*, скопіюй **Internal Database URL** (`postgresql://…`).
   Її можна вставити як є: застосунок приймає `postgres://` і `postgresql://` (`backend/common/app_settings.py`).

## 2. Key Value (Redis) на Render

1. **New → Key Value**.
2. Name: `quiz-night-kv`, **той самий регіон**, Plan: Free → **Create**.
3. Скопіюй **Internal Key Value URL** (`redis://red-…:6379`).

## 3. Backend: Web Service

1. **New → Web Service** → підключи GitHub-репозиторій.
2. Налаштування:

   | Поле | Значення |
   |---|---|
   | Language / Runtime | **Docker** |
   | Root Directory | `backend` |
   | Dockerfile Path | `./Dockerfile` (відносно `backend`) |
   | Region | той самий, що в Postgres і Key Value |
   | Instance Type | Free (демо) або Starter |
   | Health Check Path | `/ready` (перевіряє ще й Postgres і Redis) |

3. **Environment Variables**:

   | Змінна | Значення | Навіщо |
   |---|---|---|
   | `APP_ENV` | `prod` | Сервер не стартує зі слабкими секретами |
   | `JWT_SECRET` | перший секрет (≥ 32 символи) | Підпис токенів ведучих. **Не міняй після запуску**: усі ведучі вийдуть із системи |
   | `DJANGO_SECRET_KEY` | другий секрет | Підпис сесій адмінки `/admin/` |
   | `ALLOWED_HOSTS` | `<твій-сервіс>.onrender.com` | Django відповідає лише на свої адреси. **Обов'язково**: з `APP_ENV=prod` сервер без неї не стартує |
   | `DATABASE_URL` | Internal Database URL з кроку 1 | |
   | `REDIS_URL` | Internal Key Value URL з кроку 2 | |
   | `STATE_STORE` | `redis` | Гра переживає перезапуск сервера |
   | `ADMIN_URL` | наприклад `editor-7f3k/` | Шлях адмінки (типово `admin/`). Вхід туди обмежений так само, як `/auth/login` |
   | `LOG_FORMAT` | `json` | Рядки логу з `request_id` і `game_code` (`docs/OBSERVABILITY.md`) |
   | `DB_POOL_SIZE` | `5` | Free Postgres дає мало з'єднань |
   | `RUN_MIGRATIONS` | `1` | Міграції при старті (для Free). На платному плані краще поставити `0` і задати **Pre-Deploy Command** `python manage.py migrate --noinput` |
   | `FRONTEND_ORIGIN` | поки `http://localhost:5173`; після кроку 4 — адреса Vercel | CORS і перевірка Origin у WebSocket (сокет з іншого сайту закривається з 4403) |
   | `TRUSTED_PROXY_HOPS` | `1` | Render дописує справжній IP клієнта в кінець `X-Forwarded-For`; без цього ліміти частоти можна обійти підробленим заголовком (`docs/AUDIT.md`, A-01) |

   `PORT` задавати не треба: Render передає його сам, а `start.sh` його читає.

4. **Create Web Service**. У логах деплою мають бути рядки:
   ```
   Applying database migrations...
     Applying accounts.0001_initial... OK      (і далі решта міграцій)
   {"time": "…", "level": "INFO", "logger": "uvicorn.error", "message": "Uvicorn running on http://0.0.0.0:10000 …"}
   ```
5. Перевір: `https://<твій-сервіс>.onrender.com/health` → `{"status":"ok",…,"env":"prod"}`.

## 4. Frontend на Vercel

1. **Add New → Project** → імпортуй той самий репозиторій.
2. Налаштування:

   | Поле | Значення |
   |---|---|
   | Root Directory | `frontend` |
   | Framework Preset | Vite (визначиться сам) |
   | Build Command | `npm run build` |
   | Output Directory | `dist` |
   | Environment Variable | `VITE_API_URL` = `https://<твій-сервіс>.onrender.com` (**https**, без `/` у кінці) |

3. **Deploy**. Отримаєш адресу на кшталт `https://quiz-night.vercel.app`.
4. `vercel.json` уже налаштовує rewrite на `index.html`, тому прямі посилання (`/screen/K7MP4Q`, `/play/K7MP4Q`) не дають 404.

> `VITE_API_URL` вбудовується в білд. Якщо ти змінила цю змінну, зроби **Redeploy**, інакше сайт і далі ходитиме на стару адресу.

## 5. З'єднати frontend і backend

1. На Render → Web Service → Environment → `FRONTEND_ORIGIN` = `https://quiz-night.vercel.app` → Save (сервіс перезапуститься).
   Кілька адрес можна передати через кому: `https://quiz-night.vercel.app,https://quiz.мій-домен.com`.
2. Відкрий сайт Vercel. Бейдж на головній має показати «Сервер працює».

## 6. Демо-дані

Зі свого комп'ютера (потрібен `httpx`, він є в `backend/requirements-dev.txt`):

```powershell
python scripts/seed.py --api https://<твій-сервіс>.onrender.com --email твоя@пошта --password "надійний-пароль"
```

## 7. Чекліст після деплою

1. `https://<api>/health` → `env: prod`.
2. Зареєструйся на `/host/register`, відкрий демо-квіз, натисни «Нова гра».
3. Скануй QR телефоном **через мобільний інтернет** (не через Wi-Fi ноутбука), щоб перевірити справжню мережу.
4. «Відкрити екран» на ноутбуці → F11.
5. Почни гру: таймер на телефоні й екрані має збігатися, відповідь має з'являтися в лічильнику.
6. Перевір у DevTools → Network → WS, що з'єднання йде на `wss://` (не `ws://`).
7. Render → Logs: токени показуються як `token=***`.

## Типові проблеми

| Симптом | Причина | Що зробити |
|---|---|---|
| У консолі браузера `blocked by CORS policy` | `FRONTEND_ORIGIN` не збігається з адресою сайту (зайвий `/`, `http` замість `https`) | Скопіюй адресу з рядка браузера без `/` у кінці |
| `Mixed Content` / WebSocket не підключається | `VITE_API_URL` починається з `http://` | Постав `https://…` і зроби Redeploy на Vercel; клієнт сам перетворить її на `wss://` |
| Перший запит висить ~1 хв | Free-сервіс спав | Розбуди `/health` заздалегідь або візьми платний інстанс |
| Ведучих «викидає» після деплою (4401) | Змінився `JWT_SECRET` | Не змінюй секрет; ведучим треба увійти знову |
| Команди отримують «Забагато спроб» (429) при вході | Усі телефони бару за одним IP роутера | Підніми `REST_JOIN_PER_MINUTE` (за замовчуванням 60) |
| Телефон довго «перепідключається», у логах `4409` | У команди вже 2 відкриті з'єднання (друга вкладка або старе з'єднання ще не закрилось) | Зачекай ~30 с, клієнт сам підключиться; або закрий зайву вкладку. Ліміт — `WS_MAX_CONNECTIONS_PER_TEAM` |
| Після збою Wi-Fi частина команд довго не підключається, у логах `4429` | Усі телефони бару за одним IP, ліміт нових WebSocket-з'єднань вичерпано | Підніми `WS_HANDSHAKES_PER_MINUTE` (за замовчуванням 120) |
| Сервер не стартує: `Redis is not reachable` | Неправильний `REDIS_URL` або інший регіон | Візьми **Internal** URL з того самого регіону |
| «Гру перервано» (4410) | Гра почалась **до** оновлення з курсором гри (міграція `live game cursor`) і її живий стан втрачено | Почни нову гру; ігри, розпочаті після оновлення, відновлюються з Postgres |
| Сервер не стартує: помилка про `JWT_SECRET` чи `DJANGO_SECRET_KEY` | `APP_ENV=prod` без сильного секрету | Додай обидва секрети (≥ 32 символи) |
| `400 Bad Request` на кожен запит | `ALLOWED_HOSTS` не містить адреси сервісу | Впиши `<твій-сервіс>.onrender.com` |
| Сервер не стартує: `set ALLOWED_HOSTS, DATABASE_URL, FRONTEND_ORIGIN … in production` | У проді ці змінні (і `REDIS_URL` у режимі Redis) обов'язкові, щоб не працювати з налаштуваннями розробки | Задай названі змінні |
| Health check Render не проходить (400), хоча сайт відкривається | Перевірка Render може надсилати інший `Host`, ніж адреса сервісу (у цьому середовищі не перевірено) | Додай у `ALLOWED_HOSTS` той хост, що в логах відмови (`DisallowedHost`) |
| Запит по `http://` повертає 301 | У проді Django перенаправляє на HTTPS (`SSL_REDIRECT=true`), `/health`, `/ready`, `/metrics` — ні | Так і має бути; Render передає `X-Forwarded-Proto: https` |
| Звіт CSV завантажується, але очищення старих ігор не працює | На Free немає фонових воркерів Celery | Звіт будується в запиті й без воркера. Для очищення потрібен Background Worker (платно) або VPS |
| IP у лімітах завжди однаковий (усі отримують 429 разом) | Не задано `TRUSTED_PROXY_HOPS` — сервер бачить лише IP проксі Render | `TRUSTED_PROXY_HOPS=1` на Render. Більше за кількість реальних проксі не став: тоді IP знову можна підробити |
| Телефони не підключаються, у логах `WebSocket refused: Origin … is not in FRONTEND_ORIGIN` | `FRONTEND_ORIGIN` не збігається з адресою фронтенду (інший домен Vercel, http замість https) | Впиши точну адресу з браузера, кілька — через кому |
| Перший гравець бачить сторінку завантаження Render, головна пише «Сервер прокидається» | Безкоштовний сервіс заснув після 15 хв без трафіку | За 3–5 хв до гри: `python scripts/wake.py --api https://<сервіс>.onrender.com` |

## Альтернативи Render

Підійде будь-яка платформа, що тримає **постійний процес** із WebSocket і дає змінні оточення: Railway, Fly.io, власний VPS. Що потрібно скрізь:
- зібрати `backend/Dockerfile`;
- передати ті самі змінні оточення;
- запускати `python manage.py migrate --noinput` перед стартом (у Railway для цього є pre-deploy command, або постав `RUN_MIGRATIONS=1`);
- мати health check на `/ready`;
- для фонових задач — окремий процес `celery -A config worker -Q quiz` і один `celery -A config beat`.

## Локально: гра з телефонів у тій самій Wi-Fi мережі

Корисно, щоб перевірити все на реальних телефонах до деплою.

1. Дізнайся IP ноутбука: `ipconfig` → «IPv4-адреса», наприклад `192.168.1.20`.
2. У корені `.env`:
   ```
   VITE_API_URL=http://192.168.1.20:8000
   FRONTEND_ORIGIN=http://localhost:5173,http://192.168.1.20:5173
   ```
3. `docker compose up` (API слухає `0.0.0.0:8000`), потім `cd frontend; npm run dev:lan`.
4. Якщо Windows спитає про брандмауер, дозволь доступ у **приватних** мережах.
5. На телефоні відкрий `http://192.168.1.20:5173/play`.

## Перед кожним вечором і щотижня

| Коли | Що | Команда |
|---|---|---|
| За 3–5 хв до гри | Розбудити безкоштовний сервер (засинає після 15 хв тиші, прокидається ~1 хв) | `python scripts/wake.py --api https://<сервіс>.onrender.com` |
| Щотижня і перед кожним деплоєм | Резервна копія бази: безкоштовний Postgres Render копій не робить і стає недоступним через 30 днів | `python scripts/backup.py --keep 8` (URL — External Database URL з Render, скрипт питає його приховано) |
| Раз на місяць | Тренування відновлення з копії | `docs/AUDIT.md`, розділ 7.8 |

Для 2–5 ігор одночасно безкоштовного інстансу (0.1 CPU) не вистачає: у тесті з обмеженням 0.1 CPU прийнято 22 зі 100 відповідей на останній секунді, на 0.5 CPU — 100 % (`docs/AUDIT.md`, A-03). Для кількох ігор одночасно — інстанс Starter або вище.

