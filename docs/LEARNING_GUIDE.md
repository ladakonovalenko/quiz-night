# Quiz Night: посібник після переходу на Django

Цей посібник пояснює, як влаштований проєкт після переходу з FastAPI на Django і чому він зроблений саме так. Він не замінює код: читай розділ, потім відкривай файли, на які він посилається.

**Як читати.** Розділи 1–2 — загальна картина. 3–9 — по одній технології. 10–12 — як ми знаємо, що все працює, і як воно потрапляє на сервер. 13 — що лишилось зробити тобі. 14 — підготовка до співбесіди.

---

## 1. Велика картина

Quiz Night — це паб-квіз у реальному часі. Три ролі, три екрани:

| Роль | Пристрій | Що робить |
|---|---|---|
| Ведучий | ноутбук, `/host` | створює квіз, запускає гру, перевіряє відповіді |
| Команда | телефон капітана, `/play` | приєднується за кодом, відповідає |
| Екран | проєктор, `/screen` | показує питання, таймер, табло |

**Аналогія: ресторан.**
- Телефони й проєктор — це **зала**: гості бачать лише те, що їм принесли.
- Сервер — **кухня**: він один вирішує, що готово, а що ні.
- Postgres — **книга замовлень**: усе, що сталося, записано назавжди.
- Redis — **дошка на кухні**: на ній поточний стан, і її бачать усі кухарі (інстанси).
- Celery — **посудомийник у підсобці**: робить довгу роботу, не заважаючи кухарям.

```mermaid
flowchart LR
    subgraph Зала["Браузери (React)"]
        H[Ведучий]
        P[Телефони]
        S[Проєктор]
    end
    N[nginx<br/>двері ресторану]
    subgraph Кухня["Django × 2"]
        REST[DRF<br/>звичайні запити]
        WS[Channels<br/>живі з'єднання]
        HUB[GameHub]
        ENG[Рушій гри<br/>правила]
    end
    PG[(Postgres<br/>книга замовлень)]
    R[(Redis<br/>дошка на кухні)]
    C[Celery<br/>підсобка]
    H & P & S --> N --> REST & WS
    WS --> HUB --> ENG
    HUB --> PG & R
    REST --> PG
    R --> C --> PG
```

### Шлях однієї відповіді

Капітан натискає «Надіслати». Що відбувається:

```mermaid
sequenceDiagram
    participant T as Телефон
    participant C as Consumer (Channels)
    participant H as GameHub
    participant E as Рушій
    participant PG as Postgres
    participant R as Redis
    participant All as Інші сокети гри
    T->>C: {"type":"submit_answer", ...}
    C->>C: розмір ≤ 8 КБ, ≤ 5/с, валідний JSON
    C->>H: handle(game, team, SubmitAnswer)
    H->>R: замок гри (одна команда за раз)
    H->>E: apply(state, команда, хто, now)
    E-->>H: новий стан + повідомлення
    H->>PG: INSERT/UPDATE відповідь + курсор гри
    H->>R: зберегти стан, розіслати в групу
    R-->>All: answers_count (ведучому, екрану)
    C-->>T: answer_accepted (лише цій команді)
```

Головне правило: **сервер — єдине джерело правди**. Телефон лише просить («я хочу відповісти»). Сервер перевіряє фазу, роль і дедлайн і тоді вирішує.

---

## 2. FastAPI проти Django: що змінилось

| | FastAPI (тег `fastapi-final`) | Django (зараз) |
|---|---|---|
| Філософія | «конструктор»: береш потрібні деталі сам | «усе включено»: ORM, адмінка, міграції, авторизація з коробки |
| ORM і міграції | SQLAlchemy async + Alembic | Django ORM + `makemigrations` |
| REST | функції з Pydantic-схемами | DRF: views + serializers |
| WebSocket | вбудовано у FastAPI | Django Channels (consumer, групи) |
| Між інстансами | власний pub/sub у Redis | channel layer Channels (`RedisPubSubChannelLayer`) |
| Фонові задачі | немає | Celery + beat |
| Адмінка | немає | Django Admin як редактор квізів |
| Асинхронність | асинхронне все | ORM синхронний, виклики йдуть у потоки (`sync_to_async`) |

**Що не змінилось — і це найважливіше:**
- рушій гри (`backend/games/engine/`) перенесено файл у файл;
- протокол WebSocket і формати REST ті самі, тож фронтенд майже не мінявся;
- таблиці в базі ті самі, старі JWT-токени й посилання працюють.

**Як ми це гарантували.** Перед переходом склали «контракт» `docs/FEATURE_INVENTORY.md`: 83 пункти поведінки старої версії. Наприкінці кожен пункт отримав посилання на тест, що доводить таку саму поведінку в Django. Тест `test_inventory.py` падає, якщо згаданого тесту немає.

**Аналогія.** Переїзд у нову квартиру. Спершу складаєш опис усіх речей (інвентар), потім перевозиш, а в новій квартирі звіряєш кожен пункт: «чайник — на місці, перевірено».

---

## 3. Django

Django складається з **застосунків** (apps) — тематичних тек, кожна зі своїми моделями, views і адмінкою.

```mermaid
flowchart TB
    config["config/<br/>settings · urls · asgi · celery"]
    accounts["accounts/<br/>ведучий (Host), JWT"]
    quizzes["quizzes/<br/>квізи, раунди, питання"]
    games["games/<br/>ігри, команди, відповіді, звіти<br/>+ engine/ (рушій)"]
    realtime["realtime/<br/>WebSocket, GameHub, Redis"]
    common["common/<br/>налаштування, помилки, ліміти, логи, метрики"]
    config --> accounts & quizzes & games & realtime
    games --> quizzes --> accounts
    realtime --> games
    accounts & quizzes & games & realtime --> common
```

**Налаштування розбиті на файли** (`config/settings/`):
- `base.py` — спільне для всіх;
- `dev.py` — `DEBUG=True` для роботи на своєму комп'ютері;
- `test.py` — швидкий bcrypt, задачі Celery виконуються одразу;
- `prod.py` — безпечні cookies; не стартує зі слабкими секретами.

Який файл увімкнено, визначає змінна `DJANGO_SETTINGS_MODULE`.

**Модель → міграція → таблиця.**
1. Ти пишеш клас у `models.py`.
2. `makemigrations` записує зміну у файл міграції.
3. `migrate` застосовує її до бази.

Ми зберегли **ті самі назви таблиць**, що були в Alembic (`db_table = "games"`): Django-версія працює з базою FastAPI-версії без перенесення.

**Ведучий як користувач Django.** `accounts.Host` — власна модель користувача (`AbstractBaseUser`). Пароль лежить у тій самій колонці `password_hash`, у тому ж форматі bcrypt, тому старі паролі підходять.

**Адмінка — редактор квізів** (`quizzes/admin.py`):
- раунди й питання редагуються прямо на сторінці квізу (inline);
- є пошук, фільтри й впорядкування;
- ведучий бачить **лише свої** квізи: «чуже — 404» діє і в адмінці.

**ASGI.** Django вміє працювати синхронно (WSGI) і асинхронно (ASGI). Нам потрібен ASGI, бо WebSocket — це довге з'єднання. `config/asgi.py` створює застосунок, який сам розподіляє запити:

```mermaid
flowchart LR
    U[uvicorn] --> Q{тип з'єднання}
    Q -- http --> D[Django views / DRF]
    Q -- websocket --> CH[Channels consumer]
```

---

## 4. Django REST framework (DRF)

DRF перетворює Python-об'єкти на JSON і назад і додає перевірку прав, ліміти та документацію.

**Аналогія: митниця в аеропорту.** Кожен запит проходить пункти контролю по черзі:

```mermaid
flowchart LR
    R[Запит] --> A[Автентифікація<br/>хто ти? JWT]
    A --> P[Права<br/>тобі можна?]
    P --> T[Ліміт частоти<br/>не забагато?]
    T --> V[Serializer<br/>дані правильні?]
    V --> S[services.py<br/>бізнес-логіка]
    S --> O[Serializer<br/>об'єкт → JSON]
    O --> Resp[Відповідь]
```

- **simplejwt** видає й перевіряє токени ведучого. Ми налаштували його на старий формат (`sub`, `type: "host"`), тож токени, видані FastAPI, досі дійсні.
- **Serializers** (`quizzes/serializers.py`) перевіряють вхід: довжини, діапазони, зайві поля. Помилка завжди однакової форми: `422 {"error": {"code": "validation_error", "fields": [...]}}`. Цей формат дає наш `common/errors.py`, а не стандартний DRF.
- **Права.** Чужий квіз — **404, а не 403**. Так ніхто не дізнається, що такий id взагалі існує.
- **Ліміти** (`common/throttling.py`): вхід 10/хв, приєднання 60/хв з одного IP. Лічильник у Redis спільний для всіх інстансів.
- **OpenAPI** (drf-spectacular): `/api/docs` — інтерактивна документація. Схема `docs/openapi.yaml` у репозиторії; з неї генеруються TypeScript-типи фронтенду (розділ 9).

---

## 5. Django Channels: WebSocket

HTTP — це «лист»: запит, відповідь, з'єднання закрито. WebSocket — «телефонний дзвінок»: лінія відкрита, говорити можуть обидві сторони будь-коли.

Channels додає до Django три поняття:

| Поняття | Що це | Аналогія |
|---|---|---|
| **Consumer** (`realtime/consumers.py`) | об'єкт на одне з'єднання: `connect`, `receive`, `disconnect` | оператор, що веде одну розмову |
| **Group** | іменований список з'єднань, у нас одна на гру | груповий чат гри |
| **Channel layer** | пошта між процесами (у нас Redis pub/sub) | пошта між філіями |

```mermaid
sequenceDiagram
    participant Ph as Телефон (інстанс B)
    participant CB as Consumer B
    participant L as Channel layer (Redis)
    participant HA as Hub на інстансі A
    Ph->>CB: підключення ?team_token=...
    CB->>CB: Origin, ліміт, токен
    CB->>L: group_add("quiz.game.42")
    CB-->>Ph: snapshot (повний стан)
    Note over HA: ведучий на інстансі A натиснув «Старт»
    HA->>L: group_send("quiz.game.42", batch)
    L-->>CB: game_batch
    CB->>CB: фільтр: що можна бачити команді?
    CB-->>Ph: question_started
```

**Підключення по кроках.** Кожен крок може закрити сокет своїм кодом:
1. Origin не з нашого сайту → `4403`.
2. Забагато нових з'єднань з IP → `4429`. Перевіряється **до** токена, щоб підбір токенів не навантажував базу.
3. Токен неправильний → `4401`, `4400`, `4404`.
4. Вступ у групу, **потім** snapshot. Саме в такому порядку, щоб не пропустити подію між ними. Подію, яка вже є в snapshot, клієнт відкидає за номером версії.

**Фільтр за аудиторією.** В одну групу летить одна пачка повідомлень, і в кожного повідомлення є «кому»: ведучому, екрану, всім командам чи одній команді. Consumer кожного з'єднання пропускає тільки своє. Тому правильна відповідь до показу не доходить до телефона навіть у мережевому кадрі — це перевіряє E2E-тест.

**Перепідключення.** Будь-який новий сокет спершу отримує повний snapshot: фазу, питання, таймер, власну відповідь. Перепідключитись — нормальна подія, а не аварія.

---

## 6. Рушій гри і скінченний автомат

**Рушій** (`backend/games/engine/`) — це чиста функція:

```
apply(стан, команда, хто, зараз) → (новий стан, повідомлення)
```

У ньому немає бази, мережі й `time.time()`. Час передається параметром `now`. **Аналогія:** суддя з книгою правил. Він не бігає по полю й не дивиться на годинник сам: йому кажуть, що сталося і котра година, а він виносить рішення.

Навіщо так:
- тести миттєві й точні: «за 1 мс до дедлайну приймається, рівно в дедлайн — ні»;
- 559 тестів рушія за секунду;
- рушій переїхав з FastAPI в Django **без змін**, бо ні від чого не залежить.

**Скінченний автомат** — гра в кожен момент перебуває в одній фазі, і з неї можна перейти лише в дозволені:

```mermaid
stateDiagram-v2
    [*] --> LOBBY
    LOBBY --> QUESTION_ACTIVE: старт (≥1 команда)
    QUESTION_ACTIVE --> QUESTION_CLOSED: таймер або ведучий
    QUESTION_CLOSED --> REVIEW: відкрити перевірку
    REVIEW --> REVIEW: оцінити групу
    REVIEW --> ANSWER_REVEALED: показати відповідь (усе оцінено)
    ANSWER_REVEALED --> LEADERBOARD: табло
    ANSWER_REVEALED --> QUESTION_ACTIVE: далі
    LEADERBOARD --> QUESTION_ACTIVE: далі
    LEADERBOARD --> FINISHED: останнє питання
    ANSWER_REVEALED --> FINISHED: останнє питання
    FINISHED --> [*]
```

Таблиця «команда × роль × фаза» (`transitions.py`) — 308 комбінацій, і тест перевіряє кожну.

**Групування відповідей.** Спершу нормалізація: регістр, апострофи, латинські «двійники» в кириличних словах. Потім схожість через rapidfuzz — найкраща з трьох мір: ціле слово, набір слів, основи слів без закінчень. Третю міру додали, бо приклад із самого ТЗ, «Франко» / «Франка», давав 83,3 при порозі 85.

**Курсор гри в Postgres.** Після кожної команди в тій самій транзакції, що й відповіді, у таблицю `games` пишеться курсор: фаза, питання, дедлайн, версія. Тест після **кожної** команди відновлює гру лише з Postgres і порівнює з живою. Тому перезапуск сервера чи втрата Redis не обривають гру.

---

## 7. Масштабування і навантаження

**Вертикально** — потужніша машина. **Горизонтально** — більше машин (інстансів). Ми підготували горизонтальне.

**Sticky чи спільний стан?**
- *Sticky sessions*: кожна гра «прив'язана» до одного інстансу. Просто, але якщо він впаде, гра зникне, а nginx мусить знати, де чия гра.
- *Спільний стан* (наш вибір): стан у Redis, замок на гру в Redis, події — через channel layer. Будь-який запит можна віддати будь-якому інстансу.

```mermaid
flowchart LR
    Host[Ведучий] --> N[nginx<br/>round-robin]
    Phone[Телефон] --> N
    N --> A[Інстанс A]
    N --> B[Інстанс B]
    A <--> R[(Redis<br/>стан · замки · події · ліміти)]
    B <--> R
    A & B --> PG[(Postgres)]
```

**Доведено на справжніх процесах** (`scripts/prove_scaling.py`, `docs/SCALING.md`): проєктор підключений до web1, телефон — до web2, а подія від ведучого дійшла до обох.

**Таймер питання** має закрити питання рівно один раз, навіть якщо інстансів два. Інстанс «застовпує» таймер у Redis на 5 с і продовжує, поки живий. Якщо він впав — застовпить інший.

### Locust: що показало навантаження

Сценарій (`loadtest/locustfile.py`): кожна команда відповідає **за 2 с до дедлайну за годинником сервера**, тобто всі одночасно — найгірший реалістичний випадок. 3 питання на гру, 3 прогони на кожну конфігурацію; показано медіану, у дужках — мінімум і максимум. Машина: Intel Xeon 2,1 ГГц, 2 vCPU, 7,8 ГБ (сервери, Postgres, Redis і Locust на ній разом, тож мілісекунди відносні).

| Команд | Інстансів | Прийнято **до** виправлення | Прийнято **після** | Підтвердження p95, після |
|---|---|---|---|---|
| 30 | 1 | 90 / 90 | 90 / 90 | 340 мс (310–370) |
| 30 | 2 | 90 / 90 | 90 / 90 | 480 мс (430–580) |
| 150 | 1 | **434** / 450 (424–439) | 450 / 450 | 2,0 с (2,0–2,4) |
| 150 | 2 | **439** / 450 (426–450) | 450 / 450 | 1,1 с (1,1–1,5) |
| 300 | 1 | **576** / 900 (530–598) | 900 / 900 | 4,6 с (3,7–4,7) |
| 300 | 2 | **885** / 900 (882–900) | 900 / 900 | 2,2 с (2,2–2,5) |

**Що виявилось.** Раніше тут було написано, що сервер «чесно відхилив запізнілі відповіді». Перевірка показала інше: усі 1 117 відхилених відповідей **прийшли до дедлайну**. Їх відхиляли, бо оцінювали тоді, коли черга до спільного замка гри доходила до них, а дедлайн на той момент уже минав. Тепер сервер записує **час приходу** відповіді і судить за ним (D-66). Детально, з діаграмою: `docs/NEXT_GUIDE.md`, розділ 1.

**Як читати.**
- Одна гра в барі (30 команд) — великий запас навіть на одному інстансі.
- Відповіді **однієї** гри обробляються по черзі, під замком. Це навмисно: стан має бути послідовним. Тепер черга не коштує відповіді, лише часу на підтвердження.
- Комфортно, тобто з p95 підтвердження ≤ 2 с: ~150 команд на один інстанс; 300 команд — на двох.

**Тести знайшли справжні баги:**
1. Під ASGI кожен потік тримав своє з'єднання з Postgres, і база впиралась у ліміт → пул з'єднань (`DB_POOL_SIZE`).
2. Приєднання команди тримало з'єднання, поки чекало хаб, а хабу теж потрібне з'єднання. Десять приєднань одночасно забирали весь пул і чекали одне на одного — **взаємне блокування** (deadlock). Виправлено й покрито тестом.

**Аналогія до deadlock:** у пральні 10 кошиків. Десятеро людей узяли по кошику й чекають, поки звільниться ще один, щоб перекласти білизну. Ніхто ніколи не дочекається.

---

## 8. Celery: фонові задачі

Деякі справи не мають гальмувати відповідь користувачу. Для цього є **черга задач**.

**Аналогія: квитанція в хімчистці.** Ти здаєш річ, отримуєш квитанцію й ідеш. Річ чистять у підсобці, коли дійде черга.

```mermaid
flowchart LR
    G[Гра дійшла до фіналу] -- "після коміту транзакції" --> Q[(Redis<br/>черга quiz)]
    B[Celery beat<br/>будильник: щогодини] --> Q
    Q --> W[Celery worker]
    W --> PG[(Postgres<br/>game_reports)]
    Host[Ведучий] -- "GET /games/{id}/report.csv" --> API[Django] --> PG
```

**Задачі** (`backend/games/tasks.py`):
- `build_game_report` — CSV з результатами: місце, команда, бали, відповідь і бали за кожне питання. Ставиться в чергу **після коміту**, щоб воркер не прочитав напівзаписану гру.
- `finish_stale_games` — щогодини завершує покинуті лобі (12 год) і завислі ігри (6 год), прибирає їхній стан із Redis.

**Три правила надійних задач:**

| Правило | Як у нас |
|---|---|
| **Ідемпотентність** (двічі = один раз) | `update_or_create`: повторний запуск оновлює той самий звіт; умовний `UPDATE … WHERE state_version = …` для очищення |
| **Ретраї з backoff** | помилка бази → повтор через 2, 4, 8… с (до 60, з випадковим зсувом), не більше 5 разів |
| **Таймаути** | м'який ліміт 90 с, жорсткий 120 с |

`acks_late`: задача вважається виконаною лише **після** роботи. Якщо воркер впав посередині, задачу отримає інший. Це безпечно, бо задачі ідемпотентні.

Якщо воркера немає зовсім (безкоштовний Render), ендпоінт звіту збудує CSV сам, прямо в запиті.

---

## 9. TypeScript і Redux Toolkit

**TypeScript strict.** Компілятор перевіряє типи до запуску. У нас `strict`, `noUncheckedIndexedAccess` (елемент масиву може бути `undefined`) і жодного `any`.

**Типи REST генеруються з бекенду:**

```mermaid
flowchart LR
    S[DRF serializers] --> O[docs/openapi.yaml] --> G[npm run api:types] --> T[src/api/generated.ts] --> F[компоненти]
```

Змінила поле на бекенді й забула фронтенд — CI впаде: тест бекенду перевіряє, що схема свіжа, а CI фронтенду — що типи згенеровані з неї. Типи WebSocket пишемо руками в `src/realtime/protocol.ts`, бо OpenAPI WebSocket не описує.

**Redux Toolkit** тримає стан гри на клієнті (`src/game/gameSlice.ts`).

**Аналогія: табло на стадіоні.** Табло не вирішує, хто забив. Воно лише показує те, що повідомили судді (сервер). «Повідомлення» — це **actions**, а правила оновлення табло — **reducer**.

```mermaid
flowchart LR
    WS[GameSocket] -- "serverMessage(msg)" --> RD[reducer<br/>чиста функція]
    RD --> ST[(store гри)]
    ST -- selectView --> UI[React-компоненти]
    UI -- "send('submit_answer')" --> WS
```

- Один store на **кожну відкриту гру**: пішла зі сторінки — стан забувся.
- Reducer — чиста функція: `(старий стан, дія) → новий стан`. Тестується без браузера.
- `GameSocket` сам перепідключається (backoff + випадковий зсув), синхронізує годинник через ping/pong і **помічає «мертвий» сокет**: немає pong за 5 с → перепідключення. Це знайшов E2E-тест.

i18n (UA/EN) і дизайн «Неон і лев» не змінювались.

---

## 10. Тести

**Піраміда тестів:** унизу багато швидких і дешевих, угорі мало повільних і «справжніх».

```mermaid
flowchart TB
    E2E["E2E — Playwright: 5<br/>справжні браузери, уся система"]
    INT["Інтеграційні — 470+<br/>REST, WebSocket, Redis, Postgres, Celery"]
    UNIT["Модульні — 700+<br/>рушій 559, reducer, GameSocket, нормалізація"]
    E2E --- INT --- UNIT
```

| Рівень | Інструмент | Приклад |
|---|---|---|
| Модульні | pytest, vitest | «відповідь рівно в дедлайн відхиляється» — 1 мс, без бази |
| API | pytest-django + httpx | «чужий квіз → 404, нічого не змінилось» |
| WebSocket | Starlette TestClient, `WebsocketCommunicator` Channels | повна гра, перепідключення, два інстанси, втрата Redis |
| Компоненти | Testing Library | телефон команди від входу до місця, через фейковий сокет |
| E2E | Playwright | ведучий + 3 телефони + проєктор, офлайн, запізніла відповідь |
| Навантаження | Locust | 30/150/300 команд, 1 vs 2 інстанси |

**Ідеї, які варто запам'ятати:**
- **Фейковий годинник** робить тести часу миттєвими й стабільними.
- **Тест на інваріант:** «гра, відновлена з Postgres, дорівнює живій» перевіряється після кожної команди, а не раз наприкінці.
- **Тест спочатку має впасти.** Для багу з deadlock тест перевірено без виправлення — він падав.
- **Покриття 97 %** не означає, що помилок немає. Три баги знайшли E2E і навантаження, а не модульні тести.

```powershell
cd backend; pytest --cov            # 964 тести
cd ..\frontend; npm test            # 196
npm run e2e                         # 5, потрібні запущені бекенд і воркер
```

---

## 11. Спостережуваність і деплой

**Спостережуваність** — щоб у продакшні бачити, що відбувається, не підключаючи дебагер.

| Що | Питання, на яке відповідає | Де |
|---|---|---|
| Логи JSON з `request_id` і `game_code` | «що сталося з цим запитом і цією грою?» | `common/observability.py` |
| Метрики `/metrics` (Prometheus) | «скільки сокетів, як швидко відповідаємо, чи росте черга?» | `common/metrics.py` |
| `/health` | «процес живий?» | Docker healthcheck |
| `/ready` | «можна слати трафік?» (Postgres і Redis відповідають) | deploy-скрипт, балансувальник |
| Sentry (якщо є `SENTRY_DSN`) | «яка помилка, де, скільки разів?» | без персональних даних, токени замасковані |

**Аналогія.** Логи — бортовий журнал. Метрики — прилади на панелі. `/health` — «пульс є?», а `/ready` — «готовий працювати?».

**Деплой на власний сервер (підготовлено, не виконано):**

```mermaid
flowchart TB
    I[Інтернет] -- "443 HTTPS" --> NG[nginx<br/>HTTPS · gzip · заголовки безпеки<br/>фронтенд + проксі]
    NG --> W1[web 1] & W2[web 2]
    W1 & W2 --> PG[(Postgres)] & R[(Redis)]
    R --> WK[worker] & BT[beat]
    CB[certbot] -.-> NG
    FW["ufw: лише 22, 80, 443"]
```

- **Docker multi-stage:** у першому етапі ставимо залежності, у фінальний образ копіюємо лише результат. Без компіляторів, менший розмір, менше вразливостей. Процес працює від користувача `app`, не від root.
- **nginx:** HTTPS (Let's Encrypt), проксі WebSocket, статика, gzip, заголовки HSTS/CSP; `/metrics` назовні закритий.
- **`deploy/setup_server.sh`** (один раз): оновлення, окремий користувач `quiz`, вхід лише за SSH-ключем, фаєрвол, Docker, fail2ban.
- **`deploy/deploy.sh`** (кожне оновлення): бекап → міграції (один раз, **до** нової версії) → старт → чекаємо `/ready` → якщо не готово, відкат на попередню версію.

Простіший варіант — один сервіс Render з `render.yaml` (застосунок, API і WebSocket разом, D-68): `docs/deploy.md` і покроково `docs/DEPLOY_CHECKLIST.md`.

### 11.1. Добудова стеку (грудень 2026)

Пʼять гілок `stack/01`–`05` додали те, про що питають на співбесідах. Усе пояснено в
одному місці простими словами: **[STACK_GUIDE.md](STACK_GUIDE.md)**. Детальніше:

| Тема | Що зроблено | Документ |
|---|---|---|
| SQL | `EXPLAIN ANALYZE` на 715 200 відповідях, два індекси, рейтинг на CTE і віконних функціях | [SQL_GUIDE.md](SQL_GUIDE.md) |
| Спостережуваність | Sentry на сервері й у браузері без персональних даних; Prometheus, Grafana, 5 алертів | [OBSERVABILITY.md](OBSERVABILITY.md) |
| QA | Page Object, Allure, Postman/Newman, тест-план і 20 тест-кейсів | [qa/TEST_PLAN.md](qa/TEST_PLAN.md) |
| Хмара | Cloud Run без ключів (WIF), Secret Manager, оцінка вартості | [CLOUD_GUIDE.md](CLOUD_GUIDE.md) |
| Kubernetes | маніфести, проби, Job міграцій, kind у CI | [K8S_GUIDE.md](K8S_GUIDE.md) |

---

## 12. Git-процес: гілки, PR, Conventional Commits

Кожен етап — окрема гілка від актуального `main`:

```mermaid
gitGraph
    commit id: "fastapi-final" tag: "fastapi-final"
    branch feat/01-django-skeleton
    commit id: "settings"
    commit id: "apps + CI"
    checkout main
    merge feat/01-django-skeleton
    branch feat/02-models
    commit id: "models"
    commit id: "admin"
    checkout main
    merge feat/02-models
    branch feat/07-celery
    commit id: "tasks"
    commit id: "report API"
    checkout main
    merge feat/07-celery
```

- **Малі коміти:** один коміт — одна думка. Їх легше переглядати й відкочувати.
- **Conventional Commits:** `тип(область): що зроблено`.

| Тип | Коли | Приклад |
|---|---|---|
| `feat` | нова можливість | `feat(api): add GET /games/{id}/report.csv` |
| `fix` | виправлення | `fix(api): release the DB connection before a join waits for the hub` |
| `test` | лише тести | `test(e2e): add Playwright tests…` |
| `docs` | документація | `docs: load test results…` |
| `build`, `ci`, `style`, `refactor` | збирання, CI, форматування, переписування без зміни поведінки | `refactor!: remove the FastAPI backend…` (`!` — несумісна зміна) |

- **PR (pull request)** — запит злити гілку. Опис PR — `docs/prs/NN-*.md` за шаблоном `.github/pull_request_template.md`: що, чому, як перевірити, ризики, чекліст.
- **CI на кожен PR:** бекенд, фронтенд, E2E, продакшн-файли. Злиття — лише коли все зелене.
- **Злиття `--no-ff`:** в історії лишається коміт злиття, тож видно, які коміти належали етапу.
- **Тег `fastapi-final`** — «закладка» на останній версії FastAPI: `git switch --detach fastapi-final`.

---

## 13. Моя частина: що зробити тобі

Я не мала доступу до твого GitHub, серверів і акаунтів і нічого не пушила. Нижче — кроки в PowerShell.

### 13.1. Забрати репозиторій

Ти отримаєш файли `quiz-night.bundle` (весь git-репозиторій: усі гілки, теги, коміти) і `MAIN_HASH.txt` (хеш `main`, з яким звіряється клон). Поклади обидва в `Downloads` і запусти скрипт **з розпакованого архіву** (у ньому є `scripts\setup_local.ps1`):

```powershell
# Дозволити скрипти лише в цьому вікні PowerShell (нічого не змінює назавжди):
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
Set-Location C:\dev
# Якщо в C:\dev\quiz-night є незбережені зміни — спершу збережи їх (git stash або коміт).
& "$HOME\Downloads\quiz-night\scripts\setup_local.ps1" -Bundle "$HOME\Downloads\quiz-night.bundle" -Target C:\dev\quiz-night
```

Скрипт стару папку `quiz-night` не видаляє, а перейменовує на `quiz-night-old-<дата>`. Він робить локальними всі гілки, звіряє хеш `main`, ставить `origin` на GitHub (нічого не пушить), створює `.venv`, ставить залежності бекенду й фронтенду, браузер для Playwright, pre-commit і `.env`.

Коміти підписані автором `Quiz Night (local) <local@quiz-night.invalid>`, а GitHub зараховує коміти лише за email твого акаунта. Автора можна переписати у всій історії; хеші комітів при цьому зміняться.

> **Застереження.** Якщо частина цих комітів (до `fastapi-final`) уже є на GitHub, після переписування пуш `main` відхилять. Тоді або не переписуй (найпростіше), або після перевірки запуш із `git push --force-with-lease origin main`. Це перезапише історію на GitHub. У репозиторії, де працюєш лише ти, це нормально.

Впиши своє ім'я та email, прив'язаний до GitHub:

```powershell
$env:FILTER_BRANCH_SQUELCH_WARNING = 1
git filter-branch -f --tag-name-filter cat --env-filter @'
if [ "$GIT_AUTHOR_EMAIL" = "local@quiz-night.invalid" ]; then
  export GIT_AUTHOR_NAME="Твоє Ім'я" GIT_AUTHOR_EMAIL="email-з-github@example.com"
  export GIT_COMMITTER_NAME="Твоє Ім'я" GIT_COMMITTER_EMAIL="email-з-github@example.com"
fi
'@ -- --all
git log -3 --format="%an <%ae>  %s"            # перевір
# Старі версії git зберіг як резерв у refs/original. Коли все добре — прибери їх:
git for-each-ref --format="%(refname)" refs/original | ForEach-Object { git update-ref -d $_ }
```

### 13.2. Перевірити локально

```powershell
.\scripts\verify_local.ps1
```

Скрипт проганяє все, що перевіряє CI: ruff, mypy, pytest із Postgres і Redis, oxlint, tsc, vitest із порогами покриття, build, npm audit, `render.yaml`. Далі через Docker: dev-compose і смоук-гру на ньому, усі Playwright-тести, збирання прод-compose, образ для Render (з поганими змінними він має відмовитись стартувати) і смоук-гру в цьому образі поруч із Postgres 18 і Redis. У кінці — `✅ можна пушити` або список того, що впало.

Запустити застосунок, щоб погратися:

```powershell
docker compose up -d                             # API + Celery + Postgres + Redis
Set-Location frontend; npm run dev               # http://localhost:5173
```

### 13.3. GitHub: запушити і захистити `main`

Етапи вже злиті в `main` локально. Найпростіше — запушити все як є: історія збереже коміти злиття кожного етапу.

```powershell
git push origin main
git push origin --tags
git push origin "refs/heads/feat/*:refs/heads/feat/*"     # гілки етапів, для історії
```

Якщо `main` відхилено (`non-fast-forward`), на GitHub є коміти, яких тут немає. Подивись їх (`git fetch origin; git log origin/main --oneline -5`) і вирішуй свідомо: злити їх (`git merge origin/main`) чи перезаписати (`--force-with-lease`).

Захист `main`: GitHub → Settings → Branches → Add rule → `main` → Require a pull request + Require status checks (Backend, Frontend, E2E, Ops). Далі кожна зміна — через PR.

Наступну зміну через PR зручно робити з GitHub CLI:

```powershell
winget install GitHub.cli; gh auth login
git switch -c feat/11-something
# ... коміти ...
git push -u origin feat/11-something
gh pr create --title "feat: коротко, що зроблено" --body-file .github/pull_request_template.md
```

Після першого пушу перевір вкладку **Actions**: workflow ще ніде не запускались. Найімовірніше можуть впасти `e2e.yml` (таймінги) і `ops.yml` (збирання Docker-образів). Логи помилок — в Actions → запуск → крок.

### 13.4. Якщо вже є деплой на Render

Не міняй старі сервіси руками. Перемикання тепер окремий процес із бекапом, репетицією на копії й відкатом: **`docs/DEPLOY_CHECKLIST.md`**. Коротко:

```powershell
.\scripts\predeploy.ps1          # бекап старої бази + репетиція + перевірка render.yaml
# вимкнути автодеплой старих сервісів (Render, Vercel), git push, New -> Blueprint
.\scripts\predeploy.ps1 -Import  # перенесення даних: --dry-run, потім за словом IMPORT
# або, якщо стару безкоштовну базу вже видалено (шлях A), — з дампа:
.\scripts\predeploy.ps1 -Import -Dump latest
```

Шлях A (усе безкоштовне, стару базу видаляємо після бекапу) і шлях B (стара база лишається) з різницею у відкаті описано на початку чекліста.

Адреси баз скрипти питають у прихованому полі. Не вписуй їх у команди на кшталт `$env:DATABASE_URL="…"`: такий рядок назавжди лишиться в історії PowerShell.

### 13.5. Власний сервер (VPS) і домен

Потрібно: VPS з Ubuntu, домен із двома записами DNS A (`quiz.твій-домен` і `api.quiz.твій-домен`) на IP сервера.

```powershell
ssh-keygen -t ed25519 -C "quiz-night"                   # ключ, якщо ще немає
scp deploy\setup_server.sh root@SERVER_IP:/root/
ssh root@SERVER_IP "bash /root/setup_server.sh"
ssh quiz@SERVER_IP                                       # у НОВОМУ вікні, перевірити вхід
```

Далі на сервері — `docs/DEPLOY_VPS.md`, кроки 3–5: `.env`, `init_letsencrypt.sh`, `deploy.sh`.

### 13.6. Sentry (необов'язково)

sentry.io → Create Project → Django → скопіюй DSN → додай `SENTRY_DSN=...` у `.env` на сервері (або в Render) → перезапуск. Без DSN Sentry вимкнений повністю.

### 13.6a. Добудова стеку: твої кроки

- **Скріншоти Grafana:** `.\scripts\observability_demo.ps1 -Load`, потім збережи
  `docs/img/grafana-dashboard.png` і `docs/img/grafana-latency.png` (тут Grafana недоступна).
- **Sentry для браузера (необовʼязково):** окремий проєкт у Sentry → його DSN у
  `SENTRY_FRONTEND_DSN` (Render → Environment). Порожньо = вимкнено.
- **Google Cloud (необовʼязково):** проєкт, платіжний акаунт, бюджет з алертом, потім
  `deploy/cloudrun/setup.sh` і workflow «Deploy to Cloud Run» — покроково в
  [CLOUD_GUIDE.md](CLOUD_GUIDE.md), розділ 7.
- **Kubernetes:** нічого робити не треба, kind запускається в CI після `git push`.

### 13.7. Прибрати за собою

`quiz-night-old` видали, коли переконаєшся, що все на місці.

---

## 14. Підготовка до співбесіди

### 14.1. Pitch на 2 хвилини (англійською)

> Quiz Night is a real-time pub-quiz platform I built for cafés and bars. The host runs the game from a laptop, teams answer from a phone, and a projector shows the question, a synchronized timer and a live leaderboard. The key feature is that free-text answers are grouped by similarity, tuned for Ukrainian, so the host can accept "Franko", "I. Franko" and "Franka" with one click instead of counting paper sheets.
>
> Technically, I first built it with FastAPI, then migrated the backend to Django, DRF, Channels and Celery with strict parity. Before touching code I wrote an inventory of 83 behaviours — REST formats, WebSocket close codes, game rules — and at the end linked every item to the tests that prove it. The game logic is a pure state machine with the clock injected, so 559 engine tests run in about a second, and the engine moved to Django unchanged.
>
> The server is the single source of truth: clients only send intentions, the server validates role, phase and deadline. Every change is written to Postgres before it is acknowledged, so a game survives restarts and even Redis losing its data. Live state, locks and events go through Redis, so two instances behind nginx share a game without sticky sessions — I proved that with real processes.
>
> I tested it at several levels: about 1,100 unit and integration tests, Playwright end-to-end tests with a host, three phones and a projector, and a Locust load test where every team answers two seconds before the deadline. The browser and load tests found three real bugs — a silently dead WebSocket, Postgres connection exhaustion under ASGI, and a connection-pool deadlock — which I fixed and covered with regression tests. Finally I prepared production: multi-stage non-root Docker images, nginx with HTTPS, JSON logs with request IDs, Prometheus metrics, and deploy scripts with health checks and rollback.

### 14.2. 20 питань і короткі відповіді

1. **Why migrate from FastAPI to Django at all?** Django gives the admin, ORM, migrations and auth out of the box; Celery and Channels integrate well. For a CRUD-heavy app with an editor that's less custom code. The cost: the ORM is synchronous, so async code calls it through `sync_to_async`.
2. **How did you make sure nothing broke?** A parity inventory of 83 behaviours written before the migration; the same tests ported; old JWTs and the old schema kept; every inventory item linked to tests, with a test that checks the links.
3. **What is ASGI and why do you need it?** The async successor of WSGI. It supports long-lived connections like WebSockets; uvicorn runs the app, and a router sends HTTP to Django views and WebSockets to Channels consumers.
4. **What is a Channels group and a channel layer?** A group is a named set of connections (one per game). The channel layer delivers messages between processes; I use the Redis pub/sub layer, so an event from instance A reaches sockets on instance B.
5. **How do you prevent a team from seeing the correct answer early?** Every outgoing message has an audience; each consumer forwards only what its role may see. Unit tests search snapshots for secrets, and Playwright checks every WebSocket frame the projector received.
6. **How is the timer made trustworthy?** The server owns the deadline. An answer is accepted only if `now < ends_at` on the server clock. Clients only display a countdown corrected by a ping/pong clock offset.
7. **Two instances — who closes the question?** One instance claims the timer in Redis with a short TTL and keeps renewing it; if it dies, the claim expires and another instance closes the question. Tests cover a dead claimer.
8. **Why a per-game lock, and isn't it a bottleneck?** It keeps a game's state consistent: one command at a time. It is the main bottleneck — 30 simultaneous answers queue for ~0.3 s — but different games run in parallel, which is where a second instance helps.
9. **Sticky sessions vs shared state?** Sticky is simpler but loses a game if its instance dies and needs routing knowledge. Shared state in Redis lets any instance serve any request; the cost is Redis as a dependency.
10. **What happens if Redis loses its data mid-game?** The game's cursor is in Postgres, written in the same transaction as answers; the next command rebuilds the state from Postgres. A test does exactly that mid-question.
11. **What did the load test show?** One game of 30 teams has plenty of headroom on one instance. With 300 teams in 6 games, one instance rejected 244 late answers (`time_is_up`), two instances accepted all 900.
12. **Tell me about a bug you found.** Under load, team joins got 500s. A sync view held its pooled DB connection while waiting for the async hub, which needed a connection too; ten joins took the whole pool and waited for each other. I release the connection before calling the hub and added a regression test that fails without the fix.
13. **Why a connection pool under ASGI?** Django runs each request in its own thread; persistent connections (`CONN_MAX_AGE`) stay per thread and pile up until Postgres refuses clients. psycopg's pool caps connections per process and makes requests wait briefly instead.
14. **What makes a Celery task reliable?** Idempotency (running twice equals once), retries with exponential backoff and jitter for transient errors, time limits, and `acks_late` so a crashed worker's task is redelivered. And queueing it after the transaction commits.
15. **What if the worker is down?** The report endpoint builds the CSV on demand; the game never depends on the broker — a broker error is logged, not raised.
16. **How do frontend types stay in sync with the API?** drf-spectacular generates OpenAPI; openapi-typescript generates TypeScript; CI fails if the committed schema or the generated types are stale.
17. **Why Redux Toolkit for game state?** The state was already a pure reducer of server messages; RTK gives a standard store and devtools. One store per open game, so leaving the page forgets the game.
18. **How do you debug a problem in production?** JSON logs with a `request_id` (also returned in the `X-Request-ID` header) and a `game_code`, so one grep finds everything about a request or a game; Prometheus metrics for latency and queue length; Sentry for exceptions without personal data.
19. **How is the production setup secured?** Non-root containers; only nginx exposes ports; HTTPS with HSTS and CSP; SSH keys only, ufw 22/80/443, fail2ban; secrets only in `.env`; tokens masked in logs; per-IP limits shared through Redis; the client IP read from the right end of `X-Forwarded-For`.
20. **What would you do next?** Run the CI on GitHub and fix what fails, deploy to a VPS, add PgBouncer if instances grow, browser tests for the editor and projector views, mutation testing, and media questions.
