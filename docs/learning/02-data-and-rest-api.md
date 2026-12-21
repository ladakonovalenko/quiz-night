# Етап 2 — Дані та REST API

## Що ми побудували

Тепер у застосунку є «пам'ять» і «вхідні двері». Пам'ять — це сім таблиць у PostgreSQL, які створює міграція Alembic. Вхідні двері — REST API, через який:
- ведучий реєструється й входить (пароль зберігаємо як хеш bcrypt, пускаємо за JWT);
- ведучий редагує свої квізи, раунди й питання, а до чужих не може дістатися;
- ведучий створює гру й отримує 6-символьний код кімнати та секретне посилання для екрана;
- команда з телефона входить за кодом і назвою та отримує свій одноразовий токен.

Усе це покрито 77 тестами, які працюють зі справжнім Postgres.

## Діаграма 1: модель даних

```mermaid
erDiagram
    hosts ||--o{ quizzes : "створює"
    hosts ||--o{ games : "проводить"
    quizzes ||--o{ rounds : "містить"
    rounds ||--o{ questions : "містить"
    quizzes ||--o{ games : "грається в"
    games ||--o{ teams : "приймає"
    games ||--o{ answers : ""
    teams ||--o{ answers : "надсилає"
    questions ||--o{ answers : "отримує"

    hosts {
        int id PK
        string email UK
        string password_hash "bcrypt"
    }
    quizzes {
        int id PK
        int host_id FK
        int similarity_threshold "50..100, за замовч. 85"
    }
    rounds {
        int id PK
        int quiz_id FK
        int position "1..n без дірок"
    }
    questions {
        int id PK
        int round_id FK
        text correct_answer
        string_array accepted_variants
    }
    games {
        int id PK
        string code "унікальний серед активних"
        string screen_token_hash "sha256"
        string status "lobby | in_progress | finished"
    }
    teams {
        int id PK
        int game_id FK
        string name "унікальна без урахування регістру"
        string token_hash UK "sha256"
    }
    answers {
        int id PK
        int game_id FK
        int question_id FK "RESTRICT"
        int team_id FK
        bool is_correct "NULL = ще не перевірено"
    }
```

**Як читати стрілки видалення:**
- `CASCADE` (ведучий → квіз → раунд → питання): видаляєш батька, зникають і діти.
- `RESTRICT` (квіз ← гра, питання ← відповідь): база **не дасть** видалити квіз, у якого є ігри, і питання, на яке вже відповідали. Так ми не втрачаємо історію.

## Діаграма 2: шлях одного запиту крізь шари

```mermaid
sequenceDiagram
    participant C as Клієнт
    participant R as Роутер (api/quizzes.py)
    participant D as Залежності (deps.py)
    participant S as Сервіс (quiz_service.py)
    participant DB as PostgreSQL

    C->>R: PATCH /quizzes/7 {title}<br/>Authorization: Bearer …
    R->>D: CurrentHost, DbSession
    D->>D: decode_access_token → host_id
    D->>DB: SELECT host
    D-->>R: host, session
    Note over R: Pydantic уже перевірив тіло (QuizUpdate)
    R->>S: update_quiz(session, host, 7, data)
    S->>DB: SELECT quiz WHERE id=7 AND host_id=host.id
    alt квіз не мій або не існує
        S-->>C: 404 quiz_not_found
    else мій
        S->>DB: UPDATE + COMMIT
        S-->>R: quiz
        R-->>C: 200 QuizDetail
    end
```

Кожен шар має одну роботу:
- **роутер** — HTTP: шляхи, статус-коди, схеми відповідей;
- **залежності** — хто прийшов і яка в нього сесія БД;
- **сервіс** — правила (власник, позиції, ліміти);
- **моделі** — як дані лежать у таблицях.

## Діаграма 3: вхід команди і гонка за назвою

```mermaid
sequenceDiagram
    participant P1 as Телефон 1
    participant P2 as Телефон 2
    participant API
    participant DB as PostgreSQL

    P1->>API: POST /join/K7MP4Q {name:"Близнюки"}
    P2->>API: POST /join/K7MP4Q {name:"Близнюки"}
    API->>DB: SELECT game … FOR UPDATE (запит 1)
    Note over DB: рядок гри заблоковано
    API->>DB: SELECT game … FOR UPDATE (запит 2)
    Note over DB: запит 2 чекає в черзі ⏳
    API->>DB: перевірки → INSERT team → COMMIT (запит 1)
    Note over DB: блокування знято
    DB-->>API: запит 2 продовжує, бачить «Близнюки» вже є
    API-->>P1: 201 + team_token
    API-->>P2: 409 team_name_taken
```

## Карта файлів

| Файл | За що відповідає | Ключове |
|---|---|---|
| `app/db.py` | Базовий клас моделей, engine, фабрика сесій | `Base`, `NAMING_CONVENTION` |
| `app/models/*.py` | Таблиці як Python-класи | `Host`, `Quiz`, `Round`, `Question`, `Game`, `Team`, `Answer`, `GameStatus` |
| `alembic/env.py` | Як Alembic підключається до БД | `get_url`, `run_async_migrations` |
| `alembic/versions/…initial_schema.py` | Перша міграція: усі 7 таблиць | `upgrade`, `downgrade` |
| `app/security.py` | bcrypt, JWT, випадкові токени | `hash_password`, `create_access_token`, `decode_access_token`, `hash_token`, `tokens_match` |
| `app/errors.py` | Єдиний формат помилок | `AppError`, `app_error_handler` |
| `app/deps.py` | Сесія БД і поточний ведучий | `DbSession`, `CurrentHost` |
| `app/limits.py` | Усі числові обмеження продукту | `MAX_TEAMS_PER_GAME`, `GAME_CODE_ALPHABET` |
| `app/schemas/*.py` | Що API приймає й повертає | `QuizCreate`, `PatchModel`, `TeamJoinRequest`… |
| `app/services/auth_service.py` | Реєстрація, логін | `register_host`, `login_host` |
| `app/services/quiz_service.py` | Редактор квізів з перевіркою власника | `get_owned_quiz`, `delete_round`, `reorder_rounds`… |
| `app/services/positions.py` | Позиції 1..n без дірок | `renumber`, `apply_order` |
| `app/services/game_service.py` | Коди кімнат, ігри, вхід команд | `generate_game_code`, `create_game`, `join_game` |
| `app/api/auth.py`, `quizzes.py`, `games.py` | HTTP-ендпоінти | — |
| `tests/conftest.py` | Тестова БД, міграції, очищення таблиць | `migrated_database`, `app`, `client`, `db` |
| `tests/factories.py` | Створення тестових даних через API | `register_host`, `create_ready_quiz`, `join` |

### Ендпоінти

| Метод і шлях | Хто | Що робить |
|---|---|---|
| `POST /auth/register`, `POST /auth/login`, `GET /auth/me` | усі / ведучий | акаунт ведучого |
| `GET/POST /quizzes`, `GET/PATCH/DELETE /quizzes/{id}` | ведучий | квізи |
| `POST /quizzes/{id}/rounds`, `PUT /quizzes/{id}/rounds/order` | ведучий | раунди, порядок |
| `PATCH/DELETE /rounds/{id}` | ведучий | раунд |
| `POST /rounds/{id}/questions`, `PUT /rounds/{id}/questions/order` | ведучий | питання, порядок |
| `PATCH/DELETE /questions/{id}` | ведучий | питання |
| `POST/GET /games`, `GET /games/{id}`, `GET /games/{id}/teams` | ведучий | ігри |
| `POST /games/{id}/screen-token` | ведучий | нове посилання для екрана |
| `GET /join/{code}`, `POST /join/{code}` | будь-хто з кодом | інфо про гру, вхід команди |

## Розбір ключових фрагментів

### 1. Чужий квіз — це 404, а не 403

```python
quiz = await session.scalar(
    select(Quiz).where(Quiz.id == quiz_id, Quiz.host_id == host.id)
)
if quiz is None:
    raise not_found("quiz_not_found", "Quiz not found")
```

**Чому так.** Перевірка власника вбудована прямо в SQL-запит: «знайди квіз з id=7, **що належить мені**». Окремого кроку «спершу знайди, потім перевір власника» немає, тож про нього неможливо забути. А 404 замість 403 не підказує стороннім, що квіз №7 існує: перебираючи id, нічого не дізнаєшся.

### 2. Унікальний код лише серед активних ігор (partial index)

```python
Index("uq_games_active_code", "code", unique=True,
      postgresql_where=text("status <> 'finished'"))
```

**Чому так.** Кодів лише ~10⁹ (32⁶), і завершені ігри не повинні їх «займати» назавжди. Частковий індекс перевіряє унікальність тільки серед рядків, які відповідають умові `WHERE`. Цю гарантію дає **база**, а не наш код, тому вона тримається навіть тоді, коли два запити створюють гру одночасно.

### 3. Повтор зі SAVEPOINT, якщо код зайнятий

```python
for _ in range(CODE_ATTEMPTS):
    game = Game(code=generate_game_code(), ...)
    try:
        async with session.begin_nested():   # SAVEPOINT
            session.add(game)
        await session.commit()
    except IntegrityError:
        continue
```

**Чому так.** Ми не перевіряємо заздалегідь «чи вільний код», бо між перевіркою і вставкою його може зайняти інший запит (це race condition). Замість цього пробуємо вставити, і хай база скаже «ні». `begin_nested()` створює точку збереження: при помилці відкочується тільки ця спроба, а не вся сесія.

### 4. `SELECT … FOR UPDATE` для ліміту 50 команд

```python
query = select(Game).where(Game.code == code, ...).with_for_update()
```

**Чому так.** Унікальну назву гарантує індекс, а от «не більше 50» індекс перевірити не вміє. Без блокування два запити одночасно побачили б «49 команд» і обидва вставили б свою, вийшло б 51. `FOR UPDATE` змушує їх стати в чергу на рядок гри (діаграма 3).

### 5. Два різні хеші: bcrypt для паролів, sha256 для токенів

```python
def hash_password(password, rounds):   # bcrypt: повільно, із сіллю
def hash_token(token):                  # sha256: швидко, детерміновано
```

**Чому так.** Паролі вигадують люди, тому вони короткі й передбачувані, і хеш має бути *повільним*, щоб перебір словником тривав роками. Токени — це 32 випадкові байти, перебрати 2²⁵⁶ варіантів неможливо навіть зі швидким хешем. Зате sha256 детермінований: за токеном можна знайти команду в БД одним `WHERE token_hash = …`. З bcrypt так не вийде, бо в кожного хешу своя сіль.

### 6. Логін не видає, які email зареєстровані

```python
password_hash = host.password_hash if host else _dummy_hash(settings.bcrypt_rounds)
password_ok = verify_password(data.password, password_hash)
if host is None or not password_ok:
    raise unauthorized("invalid_credentials", ...)
```

**Чому так.** Якщо email не існує, ми все одно рахуємо bcrypt, тільки з фіктивним хешем. Інакше «невідомий email» відповідав би за 1 мс, а «неправильний пароль» за 250 мс, і по часу відповіді можна було б визначити, чи є такий акаунт. Текст помилки в обох випадках теж однаковий.

### 7. PATCH: «не надіслано» ≠ «надіслано null»

```python
def changes(self) -> dict[str, Any]:
    return self.model_dump(exclude_unset=True)
```

**Чому так.** `{"description": null}` означає «очисти опис», а `{}` означає «не чіпай опис». `exclude_unset=True` залишає тільки поля, які клієнт реально надіслав. А `NON_NULLABLE` забороняє `{"title": null}`, бо назва квізу обов'язкова.

## Нові поняття (з аналогіями)

```mermaid
flowchart LR
    subgraph Migrations["Міграції = історія ремонтів будинку"]
        direction LR
        M0["порожня ділянка"] -->|"0001: фундамент<br/>(7 таблиць)"| M1["v1"]
        M1 -->|"0002: прибудова<br/>(етап 6?)"| M2["v2"]
        M2 -.->|downgrade| M1
    end
```

- **Міграція (Alembic)** — пронумерований рецепт зміни схеми БД із кроками «вперед» (`upgrade`) і «назад» (`downgrade`). Аналогія: журнал ремонтів будинку. Новий власник не вгадує, які стіни переносили, а виконує записи по черзі й отримує той самий будинок. `alembic revision --autogenerate` порівнює моделі з базою і **пропонує** чернетку, а людина її перевіряє: ми, наприклад, викинули два зайві індекси.
- **ORM (SQLAlchemy)** — перекладач між Python-об'єктами й рядками таблиць. `Mapped[str | None]` одночасно означає тип для Python і `NULL`-ність для БД.
- **JWT** — підписаний «бейдж відвідувача»: усередині написано «ведучий №42, дійсний до 23:00». Сервер нічого не зберігає, а лише перевіряє підпис. Хто змінить хоч одну літеру, зламає підпис.
- **Сіль (salt)** — випадкова добавка до кожного пароля перед хешуванням. Два однакові паролі дають різні хеші, тому готові таблиці «хеш → пароль» не допомагають.
- **Транзакція й блокування** — черга до каси: `FOR UPDATE` означає «я обслуговуюсь, наступний чекає».
- **Race condition** — дві дії, кожна з яких окремо коректна, разом дають неправильний результат (51 команда з 50). Лікується гарантіями бази (унікальні індекси, блокування), а не перевірками в коді.

## Підводні камені, які ми обійшли

| Камінь | Що сталося б | Як обійшли |
|---|---|---|
| Колонка `Question.text` перекрила функцію `sqlalchemy.text` | `TypeError: 'MappedColumn' object is not callable` при старті | `from sqlalchemy import text as sql_text` |
| bcrypt ≥ 5 і паролі > 72 байт | 500-ка при реєстрації; кирилиця займає 2 байти, тож ліміт настає вже на 36 літерах | Валідація в байтах → 422 |
| «Перевір, потім встав» | Дублікати коду/назви при одночасних запитах | Унікальні індекси + `IntegrityError` → повтор або 409 |
| Тести стирають робочу базу | Втрата даних | Окрема `quiz_test` + захист «назва має закінчуватись на `_test`» |
| Моделі змінили, міграцію забули | Прод падає на відсутній колонці | `test_models_match_migrations` порівнює моделі з БД |
| Імена констрейнтів на кшталт `quizzes_host_id_fkey` | Їх важко видалити в наступних міграціях | `NAMING_CONVENTION` дає передбачувані імена |
| Порядок питань із «дірками» 1, 3, 4 | Плутанина на екрані й у рушії | `renumber` після кожного видалення |
| `alg: none` у JWT | Токен без підпису приймається | `algorithms=[...]` явно; тест на це |
| Надлишкові індекси | Повільніший запис, зайве місце | `(game_id, lower(name))` уже покриває пошук за `game_id` |

## Як це перевірити і як читати тести

Тести тепер працюють зі **справжнім Postgres**: у CI це сервіс у GitHub Actions, локально — `docker compose up -d postgres`.

```mermaid
flowchart TB
    S["Старт сесії pytest"] --> C["створити quiz_test, якщо її немає"]
    C --> D["alembic downgrade base<br/>(перевіряє downgrade)"]
    D --> U["alembic upgrade head"]
    U --> T{"кожен тест"}
    T --> TR["TRUNCATE усіх таблиць"]
    TR --> RUN["тест працює через API"]
    RUN --> T
```

| Файл | Що перевіряє |
|---|---|
| `tests/test_security.py` | bcrypt, JWT (прострочений, чужий секрет, `alg: none`), токени. Без БД |
| `tests/api/test_auth.py` | Реєстрація, дубль email, ліміт 72 байти, однакова відповідь на «немає email» і «не той пароль» |
| `tests/api/test_quizzes.py` | CRUD, валідація, позиції, порядок, очищення варіантів відповіді |
| `tests/api/test_ownership.py` | **15 запитів чужого ведучого → 404**, а квіз власника після них не змінився |
| `tests/api/test_games.py` | Коди, колізії й повтор, перевипуск screen-токена, вхід, 50 команд, 5 одночасних входів з однаковою назвою |
| `tests/test_migrations.py` | Моделі збігаються з міграціями |

Корисні прийоми, які трапляються в тестах:
- `monkeypatch.setattr(game_service, "generate_game_code", ...)` підміняє генератор, щоб *навмисно* отримати колізію коду. Випадковість у тестах треба контролювати.
- `asyncio.gather(*(join(...) for _ in range(5)))` запускає 5 запитів одночасно й перевіряє, що рівно один отримав 201.
- `@pytest.mark.parametrize` прогоняє один тест на багатьох наборах вхідних даних.

**Як переконатися, що тести не «завжди зелені».** Я тимчасово прибрав `Quiz.host_id == host.id` із запиту, і `test_ownership` одразу впав з `GET /quizzes/1 -> 200`. Потім так само вимкнув ліміт 50 команд, і впав `test_game_accepts_at_most_50_teams`. Цей прийом називається *мутаційне тестування*: зламай код і перевір, що тест це помітить.

## Питання на співбесіді

1. **Чим відрізняються 401, 403 і 404 і чому для чужого ресурсу ви повертаєте 404?**
   401 означає «я не знаю, хто ти», 403 — «знаю, але не можна», 404 — «такого немає». Для чужих даних 404 не розкриває, що ресурс існує, тож перебором id нічого не дізнаєшся.
2. **Чому паролі хешуються bcrypt, а токени команд — sha256?**
   Паролі низькоентропійні, тому потрібен повільний хеш із сіллю проти перебору. Токени — 256 біт випадковості, тож швидкий детермінований хеш безпечний і дозволяє шукати токен за індексом.
3. **Як ви запобігаєте race condition при вході команд?**
   Унікальність назви гарантує індекс `(game_id, lower(name))`, а при `IntegrityError` повертаємо 409. Ліміт 50 тримає `SELECT … FOR UPDATE` на рядку гри: запити йдуть по черзі. Є тест з 5 одночасними запитами.
4. **Що таке частковий (partial) індекс і де він у вас?**
   Це індекс з умовою `WHERE`. `UNIQUE(code) WHERE status <> 'finished'`: код унікальний лише серед активних ігор, тож після фіналу його можна використати знову.
5. **Як гарантувати, що міграції відповідають моделям?**
   Autogenerate дає чернетку, яку перевіряє людина. А тест через `alembic.autogenerate.compare_metadata` падає, якщо модель змінили без нової міграції. Плюс у тестах проганяємо `downgrade base` → `upgrade head`.

## Що спробувати самостійно

1. **Нове поле через міграцію.** Додай у `Quiz` колонку `is_archived: Mapped[bool] = mapped_column(server_default=sql_text("false"))`. Запусти `pytest`: має впасти `test_models_match_migrations`. Потім виконай `alembic revision --autogenerate -m "quiz archive flag"`, подивись згенерований файл, запусти `alembic upgrade head` і `pytest`: усе знову зелене.
2. **Свій тест на власника.** Додай у `stranger_requests` (у `test_ownership.py`) ще один запит, наприклад `PUT /rounds/{id}/questions/order` з порожнім списком. Передбач статус, який він поверне, до запуску: 404 чи 422? Перевір. Підказка: що FastAPI перевіряє раніше, тіло запиту чи власника?
