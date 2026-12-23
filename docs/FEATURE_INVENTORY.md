# Перелік функцій Quiz Night — контракт паритету

Складено на етапі 0 з коду тегу `fastapi-final` (коміт `6b54cb1`). Після переходу на Django кожен пункт має працювати так само. У колонці «Паритет» на етапі 10 стоїть посилання на тест, який це доводить.

Позначки: **ID** — щоб посилатися з PR і тестів. Джерело — файл старого коду, де правило живе.

## 1. Ролі й вхід

| ID | Функція | Правило | Джерело | Паритет |
|---|---|---|---|---|
| R-01 | Реєстрація ведучого | `POST /auth/register` {email, password ≥ 8 символів і ≤ 72 байти UTF-8, display_name 1–80 після стискання пробілів} → 201 `{access_token, token_type: "bearer", host}`; email без урахування регістру, дубль → 409 `email_taken` | `api/auth.py`, `services/auth_service.py` | |
| R-02 | Вхід ведучого | `POST /auth/login` → 200 той самий формат; неправильний email чи пароль → 401 `invalid_credentials`, однаковий час відповіді (фіктивна перевірка bcrypt) | те саме | |
| R-03 | Профіль | `GET /auth/me` з `Authorization: Bearer` → `{id, email, display_name, created_at}`; без токена / прострочений / підпис іншим секретом / тип не `host` → 401 | `deps.py`, `security.py` | |
| R-04 | JWT ведучого | HS256, `sub` = id, `type` = `host`, строк `JWT_EXPIRES_MINUTES` (720) | `security.py` | |
| R-05 | Команда приєднується | `GET /join/{code}` → `{code, status, venue_name, quiz_title}`; `POST /join/{code}` {name} → 201 `{team_id, game_id, game_code, name, team_token}`; код без урахування регістру й пробілів; завершена гра → 404 `game_not_found` | `api/games.py`, `services/game_service.py` | |
| R-06 | Назва команди | 1–40 символів після стискання пробілів; невидимі символи (Unicode Cf, крім ZWJ в емодзі) → 422; «скелет» назви унікальний у грі («Котики» = «Kотики») → 409 `team_name_taken`; ≤ 50 команд → 409 `game_full` | `schemas/common.py`, `engine/normalize.py` | |
| R-07 | Екран | токен екрана видається один раз при створенні гри; `POST /games/{id}/screen-token` → новий, старий перестає працювати; для завершеної гри → 409 `game_finished` | `services/game_service.py` | |
| R-08 | Зберігання токенів | токени команд і екрана — 32 випадкові байти (base64url), у БД лише SHA-256; паролі — bcrypt | `security.py` | |

## 2. REST API

Формат помилки завжди `{"error": {"code", "message"}}`. Валідація → **422** `validation_error` з `fields: [{field, message}]`, введені значення не повертаються. Чужі ресурси → **404**, ніколи 403.

| ID | Маршрут | Відповідь | Особливості | Паритет |
|---|---|---|---|---|
| A-01 | `GET /health` | `{status: "ok", version, env}` | без БД | |
| A-02 | `GET /quizzes` | `[{id, title, description, round_count, question_count, created_at, updated_at}]` | лише свої, новіші першими | |
| A-03 | `POST /quizzes` | 201 QuizDetail | title 1–120, description ≤ 1000 (порожнє → null), default_answer_time_sec 5–600 (60), similarity_threshold 50–100 (85) | |
| A-04 | `GET /quizzes/{id}` | QuizDetail `{…, rounds: [{id, quiz_id, position, title, questions: [...]}]}` | раунди й питання за `position` | |
| A-05 | `PATCH /quizzes/{id}` | QuizDetail | лише передані поля; null для обов'язкових → 422 | |
| A-06 | `DELETE /quizzes/{id}` | 204 | квіз з іграми → 409 `quiz_has_games` | |
| A-07 | `POST /quizzes/{id}/rounds` | 201 RoundOut | у кінець | |
| A-08 | `PUT /quizzes/{id}/rounds/order` | QuizDetail | `ids` — рівно всі раунди квізу, без повторів, інакше 422/409 | |
| A-09 | `PATCH /rounds/{id}`, `DELETE /rounds/{id}` | RoundOut / 204 | позиції після видалення без дірок; раунд з відповідями → 409 `round_has_answers` | |
| A-10 | `POST /rounds/{id}/questions` | 201 QuestionOut | text ≤ 1000, correct_answer 1–200, accepted_variants ≤ 20 без дублікатів (без урахування регістру, без самої відповіді), answer_time_sec 5–600 або null, points 1–10, explanation | |
| A-11 | `PUT /rounds/{id}/questions/order`, `PATCH/DELETE /questions/{id}` | RoundOut / QuestionOut / 204 | як для раундів; питання з відповідями → 409 `question_has_answers` | |
| A-12 | `POST /games` | 201 `{id, quiz_id, code, status, venue_name, created_at, started_at, finished_at, screen_token}` | порожній квіз → 409 `quiz_empty`; код 6 символів з алфавіту без 0/O/1/I, унікальний серед незавершених ігор | |
| A-13 | `GET /games`, `GET /games/{id}`, `GET /games/{id}/teams` | GameOut / `[{id, name, joined_at}]` | лише свої | |
| A-14 | Ліміти за IP | login/register 10/хв, join 60/хв, lookup 120/хв → 429 `rate_limited` | IP з правого кінця `X-Forwarded-For` за `TRUSTED_PROXY_HOPS` | |
| A-15 | CORS | лише `FRONTEND_ORIGIN` (кілька — через кому) | `main.py` | |

## 3. WebSocket

Адреса: `/ws/games/{code}?token=<JWT>` | `?team_token=…` | `?screen_token=…`. Повідомлення: `{"type", "payload"}`.

### 3.1. Підключення

| ID | Правило | Код закриття | Паритет |
|---|---|---|---|
| W-01 | Origin не з `FRONTEND_ORIGIN` (без Origin — можна) | 4403 «Origin not allowed» | |
| W-02 | > 120 нових з'єднань з IP за хвилину (до перевірки токена) | 4429 | |
| W-03 | немає токена / кілька токенів / код не за шаблоном | 4400 | |
| W-04 | гри немає | 4404 | |
| W-05 | токен недійсний для цієї гри | 4401 | |
| W-06 | JWT дійсний, але ведучий не власник | 4403 | |
| W-07 | > 2 з'єднань команди / 3 екрана / 2 ведучого (на інстанс) | 4409 | |
| W-08 | гра запущена до появи курсора, живий стан втрачено | 4410 | |
| W-09 | Після підключення першим приходить `snapshot`; усе, що увійшло в snapshot, повторно не надсилається | — | |

### 3.2. Вхідні повідомлення

| ID | type | Хто | payload | Фаза |
|---|---|---|---|---|
| W-10 | `ping` | усі | `{}` | будь-яка → `pong {server_now}` |
| W-11 | `submit_answer` | команда | `{question_id, text}` | QUESTION_ACTIVE |
| W-12 | `host:start_game` | ведучий | `{}` | LOBBY (потрібна ≥ 1 команда) |
| W-13 | `host:close_question` | ведучий | `{}` | QUESTION_ACTIVE |
| W-14 | `host:open_review` | ведучий | `{}` | QUESTION_CLOSED |
| W-15 | `host:judge` | ведучий | `{is_correct, group_id}` або `{is_correct, team_ids[]}` (рівно одне) | REVIEW |
| W-16 | `host:reveal_answer` | ведучий | `{}` | REVIEW, усі відповіді оцінені |
| W-17 | `host:show_leaderboard` | ведучий | `{}` | ANSWER_REVEALED |
| W-18 | `host:next` | ведучий | `{}` | ANSWER_REVEALED, LEADERBOARD |
| W-19 | `host:finish` | ведучий | `{}` | LOBBY, ANSWER_REVEALED, LEADERBOARD |

Помилки протоколу (з'єднання не закривається): `message_too_large` (> 8 КБ), `rate_limited` (> 5/с), `invalid_json`, `invalid_message`, `unknown_type`, `internal_error`, коди рушія (`forbidden`, `not_owner`, `invalid_transition`, `game_finished`, `no_teams`, `unknown_group`, `unknown_team`, `unjudged_answers` …). Відхилена відповідь команди → `answer_rejected {reason, message}` (`question_closed`, `time_is_up`, `wrong_question`, `empty`, `too_long`).

### 3.3. Вихідні повідомлення

| ID | type | Кому | payload |
|---|---|---|---|
| W-20 | `snapshot` | тому, хто підключився | `{role, server_now, game{id, code, quiz_title, phase, version, question_count}, teams, question, timer, reveal, leaderboard}` + `host{…всі відповіді, групи, бали}` / `me{team_id, name, score, answer}` / `screen{answers_count}` |
| W-21 | `team_joined` | ведучий, екран | `{team{id, name}, team_count}` (+ `answers_count`) |
| W-22 | `question_started` | усі | `{question (без відповіді), ends_at, server_now, remaining_ms}` (+ `answers_count` ведучому й екрану) |
| W-23 | `answer_accepted` | лише ця команда | `{question_id, text, updated}` |
| W-24 | `answers_count` | ведучий, екран | `{submitted, total}` |
| W-25 | `question_closed` | усі | `{question_id, reason: "timer" \| "host"}` |
| W-26 | `review_ready` | ведучий | `{question_id, groups[{id, representative, count, team_ids, variants, likely_correct, match_score, verdict}]}`; після кожного judge — знову з оновленими verdict |
| W-27 | `answer_revealed` | ведучий і екран: `{question_id, correct_answer, explanation, correct_count, answered_count}`; кожна команда окремо: те саме + `your_answer, your_score` |
| W-28 | `leaderboard` | усі | `{teams[{team_id, name, score, delta, place}]}` |
| W-29 | `game_finished` | усі | `{leaderboard}` |
| W-30 | `pong` | відправнику | `{server_now}` |

## 4. Бізнес-правила гри

| ID | Правило | Паритет |
|---|---|---|
| G-01 | Фази: LOBBY → QUESTION_ACTIVE → QUESTION_CLOSED → REVIEW → ANSWER_REVEALED → [LEADERBOARD] → наступне питання або FINISHED; таблиця дозволів `engine/transitions.py` | |
| G-02 | Сервер — джерело правди; клієнт лише показує | |
| G-03 | Таймер на сервері: `ends_at`, відповідь приймається лише при `now < ends_at`; закриття таймером — `reason: "timer"` | |
| G-04 | Повторна відповідь замінює попередню (`updated: true`), у БД один рядок на (гра, питання, команда) | |
| G-05 | Кожна прийнята відповідь записана в Postgres до `answer_accepted` | |
| G-06 | Хто що бачить: команда — лише свою відповідь, вердикт і бали після показу; екран — жодних текстів відповідей; правильна відповідь — лише ведучому до показу | |
| G-07 | Групування: нормалізація + rapidfuzz (max ratio / token_set / основи), поріг квізу, жорсткі правила чисел і заперечень, детермінований порядок | |
| G-08 | Оцінка групою або командами; повторний judge перезаписує; показ неможливий з неоціненими | |
| G-09 | Бали: points питання за правильну; місця 1-1-3; delta відносно попереднього показаного табло | |
| G-10 | Питання копіюються в гру на старті (зміни квізу не впливають на гру, що йде) | |
| G-11 | Пізня команда (приєдналась під час гри) бачить поточний стан, бере участь з наступної відповіді | |
| G-12 | Перепідключення з тим самим токеном → snapshot з власною відповіддю і таймером | |
| G-13 | Кілька інстансів: стан у Redis з версією, розподілений замок, подія з інстансу A доходить до клієнтів інстансу B; таймер закриває рівно один інстанс (claim TTL 5 с, повтор кожні 2 с) | |
| G-14 | Курсор гри в Postgres (`state_version`, `phase`, `question_index`, таймери, JSONB snapshot); fencing `WHERE state_version < new`; втрата Redis не губить гру | |
| G-15 | Статуси гри в БД: lobby → in_progress → finished, `started_at`, `finished_at` | |

## 5. Модель даних (Postgres)

| Таблиця | Ключові колонки | Обмеження |
|---|---|---|
| `hosts` | id, email (unique, зберігається в нижньому регістрі), password_hash (bcrypt), display_name, created_at | |
| `quizzes` | id, host_id → hosts (CASCADE), title, description, default_answer_time_sec (60), similarity_threshold (85), created_at, updated_at | CHECK 5–600, 50–100 |
| `rounds` | id, quiz_id → quizzes (CASCADE), position (1…n без дірок), title | |
| `questions` | id, round_id → rounds (CASCADE), position, text, correct_answer, accepted_variants `varchar(200)[]`, answer_time_sec (NULL = як у квізі), points, explanation | CHECK 1–10, 5–600 |
| `games` | id, quiz_id → quizzes (**RESTRICT**), host_id → hosts (CASCADE), code, screen_token_hash, status, venue_name, created/started/finished_at; курсор: state_version, phase, question_index (−1), question_started_at, question_ends_at, quiz_snapshot JSONB, groups JSONB, leaderboard JSONB, last_shown_scores JSONB | CHECK status і phase; частковий unique `uq_games_active_code` (code WHERE status <> 'finished'); `ix_games_code` |
| `teams` | id, game_id → games (CASCADE), name, name_key, token_hash (unique), joined_at | unique `uq_teams_game_id_name_key` (game_id, name_key) |
| `answers` | id, game_id → games (CASCADE), question_id → questions (**RESTRICT**), team_id → teams (CASCADE), raw_text, normalized_text, submitted_at, is_correct, points_awarded (0), judged_at | unique `uq_answers_game_question_team` |

Наслідки RESTRICT: квіз з іграми → 409 `quiz_has_games`; питання чи раунд з відповідями → 409 `question_has_answers` / `round_has_answers`.

Окремої таблиці `scores` немає: бали рахуються з `answers.points_awarded`.

## 6. Фронтенд

| ID | Функція | Паритет |
|---|---|---|
| U-01 | Маршрути: `/`, `/host/login`, `/host/register`, `/host` (квізи), `/host/quizzes/:quizId` (редактор), `/host/games/:gameId` (гра), `/play`, `/play/:code`, `/play/:code/game`, `/screen/:code#t=…[&f=формат]` | |
| U-02 | i18n UA/EN з перемиканням наживо; кирилиця лише в `src/i18n` | |
| U-03 | Дизайн «Неон і лев»: токени в `theme.css`, тест контрасту WCAG AA, лев у 4 позах | |
| U-04 | Ведучий: картки груп, клавіші Y/N/↑↓/Enter за `event.code`, смужка фаз, вибір формату екрана | |
| U-05 | Телефон: офлайн-черга відповідей, керування під пальцем, збереження токена команди | |
| U-06 | Екран: формати Проєктор/ТВ/Зал (F), звук Web Audio (M), мова (L), стрілки місць на табло, подіум | |
| U-07 | GameSocket: перепідключення з backoff + jitter, клієнтська черга ≤ 4/с, ping 15 с, синхронізація часу | |
| U-08 | ApiStatus: «Сервер прокидається…» з повторами до 2 хв | |

## 7. Інфраструктура й скрипти

| ID | Функція | Паритет |
|---|---|---|
| I-01 | `scripts/seed.py` — демо-ведучий і квіз (ідемпотентно) | |
| I-02 | `scripts/load_test.py` — N команд відповідають в останні секунди | |
| I-03 | `scripts/wake.py`, `scripts/backup.py` | |
| I-04 | Docker Compose: api + postgres + redis; Dockerfile без root з HEALTHCHECK | |
| I-05 | CI: ruff, mypy, pytest з `REQUIRE_REDIS=1` і порогом покриття 95 %; фронтенд typecheck, lint, vitest, build | |
| I-06 | Логи маскують токени (`token=***`) | |
| I-07 | Безпечні заголовки й CSP у `frontend/vercel.json` | |

## 8. Що НЕ входить у старий проєкт (у ТЗ переходу згадано)

- **Медіа / Cloudinary** — у Quiz Night немає завантаження файлів. Не переносимо.
- **Звіт після гри** — раніше не існувало. Додається як нова функція на етапі 7 (Celery).
- **Таблиця `scores`** — немає (див. розділ 5).
- **Подія `join` по WebSocket** — приєднання йде через REST `POST /join/{code}`, по WebSocket команда лише підключається з токеном.
- **Адреса `/ws/game/{code}`** у ТЗ переходу — у коді `/ws/games/{code}`. Лишаємо як є (паритет протоколу).
