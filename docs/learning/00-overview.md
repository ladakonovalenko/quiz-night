# Quiz Night — загальний огляд

> **Історичний документ.** Ці записи описують версію на FastAPI (тег `fastapi-final`). Бекенд відтоді перейшов на Django + DRF + Channels + Celery. Актуальний посібник — [`docs/LEARNING_GUIDE.md`](../LEARNING_GUIDE.md). Рушій гри, протокол і фронтенд не змінились, тож розділи про них лишаються корисними; шляхи `backend/app/...` тепер `backend/games/engine/...`, `backend/realtime/...`, `backend/common/...`.

Цей документ — вхідна точка. Він показує проєкт цілком: з яких частин він складається, як одне повідомлення проходить від телефона команди до проєктора, які терміни варто знати і що ти тепер вмієш. Деталі кожної частини — у документах етапів.

| № | Документ | Про що |
|---|---|---|
| 01 | [Інфраструктура](01-infrastructure.md) | Монорепо, Docker Compose, CI, CORS, тема й тексти |
| 02 | [Дані та REST API](02-data-and-rest-api.md) | Моделі, Alembic, bcrypt і JWT, «чужий квіз = 404», коди кімнат, гонки |
| 03 | [Ігровий рушій](03-game-engine.md) | Машина станів, годинник як залежність, дедлайн, бали, фільтрація за ролями, групування |
| 04 | [WebSocket-шар](04-websocket-layer.md) | Протокол, автентифікація, хаб, таймер, ліміти, коди закриття |
| 05 | [Frontend](05-frontend.md) | React-зони, reducer, перепідключення, синхронізація часу, FLIP |
| 06 | [Redis і надійність](06-redis-and-reliability.md) | Стан у Redis, розподілений замок, pub/sub, перезапуск, навантаження |
| 07 | [Деплой і упаковка](07-deploy-and-packaging.md) | Render + Vercel, `start.sh`, змінні оточення |
| 08 | [Виправлення після аудиту (A–E)](08-post-audit-fixes.md) | Курсор гри в Postgres, fencing і watchdog, ліміти з'єднань, тести-сторожі, UI-тести, як покриття «бреше» |
| 09 | [«Hardening» після повторного аудиту](09-hardening.md) | Назви-двійники й невидимі символи, індекс коду гри, єдиний формат 422, таймер без «загублених» питань, відновлення після збою Redis, mypy |
| 10 | [Дизайн «Неон і лев»](10-redesign.md) | Токени й тест контрасту, клавіатура ведучого, черга офлайн-відповідей, формати екрана, звуки на Web Audio, дві мови |

## Карта проєкту

```mermaid
flowchart TB
    subgraph FE["frontend/ — React + Vite + TS"]
        Z["zones/<br/>host · play · screen"]
        G["game/<br/>gameReducer · GameProvider · useCountdown"]
        RT["realtime/<br/>GameSocket · timeSync · reconnect"]
        API["api/<br/>REST-клієнт з типами"]
        Z --> G --> RT
        Z --> API
    end

    subgraph BE["backend/ — FastAPI"]
        subgraph Shell["Оболонка (I/O)"]
            REST["api/<br/>auth · quizzes · games · ws"]
            SV["services/<br/>auth · quiz · game"]
            HUB["realtime/<br/>hub · connections · ws_auth · protocol<br/>persistence · redis_store · broadcast"]
        end
        subgraph Core["Ядро (чистий Python)"]
            ENG["engine/<br/>engine · transitions · snapshot · scoring<br/>normalize · grouping · clock"]
        end
        M["models/ + alembic/"]
        REST --> SV --> M
        REST --> HUB --> ENG
        HUB --> M
    end

    RT <-->|WSS| REST
    API -->|HTTPS| REST
    M --> PG[("PostgreSQL")]
    HUB <--> RD[("Redis")]
```

**Головна архітектурна ідея — «функціональне ядро, імперативна оболонка».** Усі правила гри зібрані в `engine/`: це чисті функції, які легко й швидко тестувати. Усе, що торкається світу (мережа, база, Redis, годинник), живе в тонкій оболонці навколо ядра.

## Шлях одного повідомлення: від телефона до проєктора

Команда «Котики» вводить «Франко» й натискає «Надіслати», а на проєкторі змінюється «Відповіли 5 з 12».

```mermaid
sequenceDiagram
    autonumber
    participant UI as 📱 AnswerForm (React)
    participant GS as GameSocket
    participant WS as api/ws.py
    participant HUB as GameHub
    participant ENG as engine.apply
    participant PG as PostgreSQL
    participant RD as Redis
    participant CM as ConnectionManager
    participant SCR as 📽 Проєктор (React)

    UI->>GS: send('submit_answer', {question_id, text})
    GS->>GS: черга ≤ 4/с
    GS->>WS: {"type":"submit_answer","payload":{…}}
    WS->>WS: ≤ 8 КБ? rate limit 5/с? JSON? Pydantic?
    WS->>HUB: handle(game, Actor.team(101), SubmitAnswer)
    HUB->>RD: замок гри (SET NX PX)
    HUB->>RD: стан гри (версія 12)
    HUB->>ENG: apply(state, cmd, actor, now)
    ENG->>ENG: роль ✓ фаза ✓ now < ends_at ✓ текст ✓ нормалізація
    ENG-->>HUB: стан v13 + [answer_accepted → команда 101,<br/>answers_count → ведучий і екран]
    HUB->>PG: INSERT … ON CONFLICT DO UPDATE + COMMIT
    HUB->>RD: зберегти v13 (лише якщо новіша)
    HUB->>RD: PUBLISH game:7:events
    RD-->>CM: (на кожному сервері) пакет v13
    CM-->>GS: answer_accepted (лише «Котикам»)
    CM-->>SCR: answers_count {5/12}
    GS-->>UI: dispatch → reducer → «Відповідь прийнята ✓»
    SCR->>SCR: reducer → «Відповіли 5 з 12»
```

Що варто помітити:
1. **Клієнт лише надсилає намір.** Рішення «прийнято чи ні» ухвалює сервер, і час він бере зі **свого** годинника.
2. **Спершу Postgres, потім стан, потім розсилка.** «Прийнято» отримують тільки ті відповіді, що вже записані в базу.
3. **Кожне повідомлення має адресата.** Текст відповіді «Котиків» не потрапляє ні на проєктор, ні до інших команд.

## Ключові рішення одним списком

| Рішення | Навіщо | Де |
|---|---|---|
| Сервер — єдине джерело правди | Ні підробити бали, ні «встигнути» після дедлайну | `engine/`, `realtime/hub.py` |
| Чистий рушій + `Clock` як залежність | Швидкі детерміновані тести, зокрема межі ±1 мс | `engine/clock.py`, `tests/engine` |
| Одна функція фільтрації за ролями | Правильна відповідь не витікає до reveal | `engine/snapshot.py` |
| Snapshot при кожному підключенні | Перепідключення — норма, а не аварія | `hub.connect`, `gameReducer` |
| Замок на гру + версія стану | Одночасні відповіді не губляться | `redis_store.py` |
| Redis pub/sub | Кілька серверів на одну гру | `broadcast.py` |
| Дедлайн `ends_at` + зсув годинника | Однаковий таймер на всіх пристроях | `timeSync.ts` |
| Групування з основами слів | «Франко»/«Франка» в одній групі | `engine/grouping.py` |
| Токени — випадкові 32 байти, у БД лише хеш | Витік бази не дає доступу до ігор | `security.py` |
| Курсор гри в Postgres (етап D) | Гра переживає втрату Redis, рестарт, деплой | `persistence.py`, `state_loader.py` |
| Fencing + watchdog замка (етап D) | Два сервери не запишуть одну версію двічі | `persistence.save_cursor`, `redis_store.py` |
| Ліміт з'єднань на актора й нових з'єднань з IP (етап C) | Ліміт повідомлень не обійти вкладками | `connections.py`, `api/ws.py` |
| Тести-сторожі (етап A) | Правила проєкту не тримаються на пам'яті | `test_code_rules.py`, `noHardcodedText.test.ts` |
| Відновлення після fencing (етап H) | Застаріла копія в Redis не блокує гру | `hub.handle`, `StaleGameState` |
| «Скелет» назви команди (етап H) | «Team» = «Теаm», невидимі назви неможливі | `normalize.team_name_key` |

## Глосарій

| Термін | Простими словами |
|---|---|
| **ASGI** | Стандарт, за яким Python-сервер (uvicorn) розмовляє з асинхронним застосунком (FastAPI) |
| **async / await** | Поки один запит чекає на базу, сервер обслуговує інші. Один офіціант на багато столиків |
| **WebSocket** | Постійне двостороннє з'єднання: сервер може написати першим |
| **Snapshot** | Повний стан гри для конкретної ролі, надсилається при підключенні |
| **Подія (event)** | Невелике оновлення після snapshot: «питання закрито», «+1 відповідь» |
| **Машина станів** | Гра завжди в одній фазі, переходи дозволені лише за таблицею |
| **Чиста функція** | Результат залежить тільки від аргументів, побічних ефектів немає |
| **Ін'єкція залежностей** | Функція отримує ресурс (годинник, сховище) ззовні, тому його можна підмінити в тестах |
| **ORM** | Таблиці БД як класи Python (SQLAlchemy) |
| **Міграція** | Пронумерований крок зміни схеми БД (Alembic), з кроками вперед і назад |
| **JWT** | Підписаний «бейдж» ведучого: сервер перевіряє підпис, нічого не зберігаючи |
| **bcrypt, сіль** | Повільний хеш паролів з випадковою добавкою: перебір займає роки |
| **CORS** | Правило браузера, з яких сайтів JS може читати відповіді API |
| **Race condition** | Дві дії, кожна правильна окремо, разом дають помилку |
| **Замок (lock)** | Черга до ресурсу: «зараз обробляю я, інші чекають» |
| **Розподілений замок** | Той самий замок, але спільний для всіх серверів (Redis `SET NX PX`) |
| **Оптимістичне блокування** | «Зберегти, якщо версія досі та сама», інакше відмова |
| **Pub/sub** | Гучномовець: публікуєш у канал, чують усі підписані |
| **Ідемпотентність** | Повтор дії нічого не змінює (другий `Timeout`, другий `TeamJoined`) |
| **Exponential backoff + jitter** | Повторні спроби з паузами, що подвоюються, плюс випадковий розкид |
| **Clock offset** | Наскільки годинник пристрою відрізняється від серверного |
| **FLIP** | Анімація перестановок: First, Last, Invert, Play |
| **Token bucket** | Відро з жетонами: ліміт швидкості з дозволеними короткими сплесками |
| **p50 / p95** | Медіана і «95 % швидші за це»: показує хвіст повільних запитів |
| **Мутаційне тестування** | Навмисно зламати код і перевірити, що тести помітять |
| **Health check** | `GET /health` → 200: «я живий», для Docker і хостингу |
| **Горизонтальне масштабування** | Більше однакових серверів замість одного потужнішого |

## Що я тепер вмію (для резюме)

**Українською:**
- Проєктувати real-time застосунок на WebSocket: протокол повідомлень, snapshot + події, перепідключення з exponential backoff, синхронізація часу між пристроями.
- Виносити бізнес-логіку в чисте ядро (машина станів) і тестувати час-залежну поведінку з підміненим годинником; 500+ детермінованих тестів, що проходять менше ніж за секунду.
- Будувати безпечний REST API на FastAPI: JWT, bcrypt, ізоляція даних власника (404 замість 403), ліміти запитів, валідація Pydantic.
- Працювати з PostgreSQL через async SQLAlchemy 2.0 і Alembic: часткові й функціональні індекси, `SELECT … FOR UPDATE`, upsert, тест «моделі ≡ міграції».
- Масштабувати горизонтально з Redis: розподілений замок, оптимістичне блокування на Lua, pub/sub між екземплярами, відновлення після перезапуску.
- Проводити навантажувальне тестування (asyncio + websockets) й чесно інтерпретувати p50/p95.
- Писати React + TypeScript з `useReducer`/Context, тестувати клієнт з фальшивими WebSocket і таймерами (vitest), робити анімації без бібліотек (FLIP).
- Налаштовувати CI (GitHub Actions з Postgres і Redis) і готувати деплой (Docker, Render, Vercel).
- Застосовувати мутаційне й наскрізне тестування, щоб знаходити баги, які пропускають юніт-тести.
- Проводити й опрацьовувати технічний аудит: пріоритезувати P0/P1/P2, закривати знахідки малими етапами з тестами.
- Робити систему стійкою до втрати кешу: стан, який можна відтворити з БД, fencing замість сліпої довіри до розподіленого замка.
- Перевіряти самі тести: мутаційна перевірка, тести-сторожі для правил проєкту, чесне вимірювання покриття (greenlet, незавантажені файли).
- Тестувати React-інтерфейс з Testing Library: справжні роутер і стан, фейкова лише мережа.
- Вести дизайн від напрямів до концепцій і записувати кожне рішення з причинами й альтернативами; перевіряти доступність (WCAG 2.2 AA) тестами, а не на око.

**English (CV bullets):**
- Built **Quiz Night**, a real-time pub-quiz platform (FastAPI, WebSocket, React + TypeScript, PostgreSQL, Redis) where teams answer from phones and a projector shows a synchronised timer and a live leaderboard.
- Designed a pure, I/O-free game engine (state machine with role-based permissions and an injectable clock) covered by 530+ deterministic tests running in under a second, including ±1 ms deadline boundaries.
- Implemented fuzzy grouping of free-text Ukrainian answers (normalization + rapidfuzz + stem matching), letting hosts judge a whole group of spellings with one click.
- Scaled the WebSocket layer horizontally with Redis: distributed per-game locks with a watchdog, optimistic versioned state (Lua), pub/sub fan-out; load-tested 50 simultaneous last-second answers across two instances with 100 % acceptance (p95 ack 275 ms).
- Made games survive cache loss: a per-game cursor committed with every answer lets PostgreSQL rebuild any running game; a test checks after every command that the rebuilt state equals the live one, and version fencing stops a second writer.
- Wrote 990+ backend and frontend tests (pytest, WebSocket integration on two storage backends, vitest and Testing Library with a fake WebSocket) at ~98 % backend coverage (CI fails below 95 %); checked them with manual mutation testing and headless-browser runs.
- Ran a technical audit of the project and fixed its findings in small, tested stages (connection limits, cache-loss recovery, CI that fails instead of silently skipping).
- Redesigned all three interfaces without touching the backend: keyboard-driven answer review, an offline answer queue for venue Wi-Fi drops, projector formats, Web Audio sounds, Ukrainian and English with compile-time key parity, and WCAG 2.2 AA contrast enforced by a test.

## Куди рухатись далі

- ~~«Hardening»~~ — зроблено, див. [09](09-hardening.md).
- ~~Дизайн~~ — зроблено, див. [10](10-redesign.md) (гілка `design/neon`).
- **Живий прогін вечора** на справжніх телефонах і проєкторі.
- **Roadmap з README:** фото й аудіо питання, сезони й рейтинги, джокери.
- **Технічні вдосконалення:**
  - короткоживучий ws-ticket замість токена в URL;
  - окремі черги доставки на гру в `RedisBroadcaster`, щоб повільна гра не затримувала інші;
  - метрики (Prometheus) для p95 у production.
