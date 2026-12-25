# Перелік функцій Quiz Night — контракт паритету

Складено на етапі 0 з коду тегу `fastapi-final` (коміт `6b54cb1`). Після переходу на Django кожен пункт має працювати так само. У колонці «Паритет» (заповнено на етапі 10, перевірено аудитом) — статус і тести, що його доводять: ✅ паритет · ⚠️ навмисна або нешкідлива зміна (з поясненням) · ❌ втрачено. Шляхи `backend/tests/...` — це код Django після перейменування `backend_dj` → `backend`; `tests/test_inventory.py` перевіряє, що кожен згаданий тест існує.

Позначки: **ID** — щоб посилатися з PR і тестів. Джерело — файл старого коду, де правило живе.

## 1. Ролі й вхід

| ID | Функція | Правило | Джерело | Паритет |
|---|---|---|---|---|
| R-01 | Реєстрація ведучого | `POST /auth/register` {email, password ≥ 8 символів і ≤ 72 байти UTF-8, display_name 1–80 після стискання пробілів} → 201; email без урахування регістру, дубль → 409 `email_taken`. **Змінено:** відповідь `{host}`, токени в httpOnly cookie (S-08); пароль ще проходить валідатори Django — поширений, лише цифри, схожий на email чи ім'я → 422 з кодом поля (S-10) | `api/auth.py`, `services/auth_service.py` | ⚠️ навмисно змінено (D-62, D-64) `backend/tests/api/test_auth.py::test_register_returns_the_host_and_sets_cookies`; `backend/tests/api/test_auth.py::test_register_refuses_weak_passwords_with_a_code`; `backend/tests/api/test_auth.py::test_register_duplicate_email_case_insensitive`; `backend/tests/api/test_auth.py::test_register_rejects_password_over_72_bytes`; `backend/tests/api/test_validation.py::test_password_rules` |
| R-02 | Вхід ведучого | `POST /auth/login` → 200 той самий формат (тепер `{host}` + cookie); неправильний email чи пароль → 401 `invalid_credentials`, однаковий час відповіді (фіктивна перевірка bcrypt) | те саме | ✅ `backend/tests/api/test_auth.py::test_login_success`; `backend/tests/api/test_auth.py::test_login_wrong_password_and_unknown_email_look_the_same` |
| R-03 | Профіль | `GET /auth/me` з `Authorization: Bearer` (або cookie `qn_access`, S-08) → `{id, email, display_name, created_at}`; без токена / прострочений / підпис іншим секретом / тип не `host` → 401 | `deps.py`, `security.py` | ✅ `backend/tests/api/test_auth.py::test_me_returns_current_host`; `backend/tests/api/test_auth.py::test_me_without_token`; `backend/tests/api/test_auth.py::test_me_with_expired_token`; `backend/tests/test_security.py::test_token_with_wrong_type_is_rejected`; `backend/tests/test_security.py::test_token_signed_with_another_secret_is_rejected` |
| R-04 | JWT ведучого | HS256, `sub` = id, `type` = `host`, строк `JWT_EXPIRES_MINUTES` (720) | `security.py` | ⚠️ навмисно змінено (S-07/S-08, D-62, D-63): access 15 хв + refresh 14 днів із ротацією; обидва в httpOnly cookie, не в тілі відповіді; є `jti`, тож старі токени FastAPI більше не діють (ведучий входить ще раз) `backend/tests/test_security.py::test_access_token_claims`; `backend/tests/test_security.py::test_a_token_from_the_fastapi_version_is_no_longer_accepted`; `backend/tests/api/test_auth_cookies.py` |
| R-05 | Команда приєднується | `GET /join/{code}` → `{code, status, venue_name, quiz_title}`; `POST /join/{code}` {name} → 201 `{team_id, game_id, game_code, name, team_token}`; код без урахування регістру й пробілів; завершена гра → 404 `game_not_found` | `api/games.py`, `services/game_service.py` | ✅ `backend/tests/api/test_games.py::test_public_game_info`; `backend/tests/api/test_games.py::test_join_game`; `backend/tests/api/test_games.py::test_unknown_or_finished_game_is_not_found`; `backend/tests/api/test_games.py::test_normalize_game_code` |
| R-06 | Назва команди | 1–40 символів після стискання пробілів; невидимі символи (Unicode Cf, крім ZWJ в емодзі) → 422; «скелет» назви унікальний у грі («Котики» = «Kотики») → 409 `team_name_taken`; ≤ 50 команд → 409 `game_full` | `schemas/common.py`, `engine/normalize.py` | ✅ `backend/tests/api/test_games.py::test_team_name_validation`; `backend/tests/api/test_games.py::test_look_alike_team_names_are_one_name`; `backend/tests/api/test_games.py::test_invisible_or_tricky_names_are_rejected`; `backend/tests/api/test_games.py::test_game_accepts_at_most_50_teams` |
| R-07 | Екран | токен екрана видається один раз при створенні гри; `POST /games/{id}/screen-token` → новий, старий перестає працювати; для завершеної гри → 409 `game_finished` | `services/game_service.py` | ✅ `backend/tests/api/test_games.py::test_screen_token_is_not_returned_again`; `backend/tests/api/test_games.py::test_rotate_screen_token`; `backend/tests/ws/test_cursor.py::test_screen_link_still_works_after_rebuild` |
| R-08 | Зберігання токенів | токени команд і екрана — 32 випадкові байти (base64url), у БД лише SHA-256; паролі — bcrypt | `security.py` | ✅ `backend/tests/test_security.py::test_random_tokens_are_unique_and_long`; `backend/tests/test_security.py::test_token_hash_matches_only_its_token`; `backend/tests/api/test_auth.py::test_password_is_stored_as_bcrypt_hash` |

## 2. REST API

Формат помилки завжди `{"error": {"code", "message"}}`. Валідація → **422** `validation_error` з `fields: [{field, message}]`, введені значення не повертаються. Чужі ресурси → **404**, ніколи 403.

| ID | Маршрут | Відповідь | Особливості | Паритет |
|---|---|---|---|---|
| A-01 | `GET /health` | `{status: "ok", version, env}` | без БД | ⚠️ версія `0.2.0` замість `0.1.0`; `backend/tests/test_health.py::test_health_answers_without_database` |
| A-02 | `GET /quizzes` | `[{id, title, description, round_count, question_count, created_at, updated_at}]` | лише свої, новіші першими | ⚠️ з `?limit=&offset=` — сторінка `{count, next, results}` (D-33), без параметрів — як раніше; `backend/tests/api/test_quizzes.py::test_list_shows_only_own_quizzes_with_counts` |
| A-03 | `POST /quizzes` | 201 QuizDetail | title 1–120, description ≤ 1000 (порожнє → null), default_answer_time_sec 5–600 (60), similarity_threshold 50–100 (85) | ✅ `backend/tests/api/test_quizzes.py::test_create_quiz_with_defaults`; `backend/tests/api/test_quizzes.py::test_create_quiz_validation` |
| A-04 | `GET /quizzes/{id}` | QuizDetail `{…, rounds: [{id, quiz_id, position, title, questions: [...]}]}` | раунди й питання за `position` | ✅ `backend/tests/api/test_quizzes.py::test_rounds_get_sequential_positions`; `backend/tests/api/test_quizzes.py::test_reorder_rounds` |
| A-05 | `PATCH /quizzes/{id}` | QuizDetail | лише передані поля; null для обов'язкових → 422 | ✅ `backend/tests/api/test_quizzes.py::test_patch_quiz_changes_only_sent_fields`; `backend/tests/api/test_quizzes.py::test_patch_quiz_can_clear_description_but_not_title`; `backend/tests/api/test_validation.py::test_patch_may_not_null_a_required_field` |
| A-06 | `DELETE /quizzes/{id}` | 204 | квіз з іграми → 409 `quiz_has_games` | ✅ `backend/tests/api/test_quizzes.py::test_delete_quiz`; `backend/tests/api/test_games.py::test_quiz_with_games_cannot_be_deleted` |
| A-07 | `POST /quizzes/{id}/rounds` | 201 RoundOut | у кінець | ✅ `backend/tests/api/test_quizzes.py::test_rounds_get_sequential_positions` |
| A-08 | `PUT /quizzes/{id}/rounds/order` | QuizDetail | `ids` — рівно всі раунди квізу, без повторів, інакше 422/409 | ✅ `backend/tests/api/test_quizzes.py::test_reorder_rounds`; `backend/tests/api/test_quizzes.py::test_reorder_rounds_requires_every_id_once` |
| A-09 | `PATCH /rounds/{id}`, `DELETE /rounds/{id}` | RoundOut / 204 | позиції після видалення без дірок; раунд з відповідями → 409 `round_has_answers` | ✅ `backend/tests/api/test_quizzes.py::test_rename_round`; `backend/tests/api/test_quizzes.py::test_delete_round_renumbers_the_rest`; `backend/tests/api/test_games.py::test_answered_question_and_its_round_cannot_be_deleted` |
| A-10 | `POST /rounds/{id}/questions` | 201 QuestionOut | text ≤ 1000, correct_answer 1–200, accepted_variants ≤ 20 без дублікатів (без урахування регістру, без самої відповіді), answer_time_sec 5–600 або null, points 1–10, explanation | ✅ `backend/tests/api/test_quizzes.py::test_create_question_cleans_variants`; `backend/tests/api/test_quizzes.py::test_create_question_validation`; `backend/tests/api/test_quizzes.py::test_question_text_keeps_line_breaks` |
| A-11 | `PUT /rounds/{id}/questions/order`, `PATCH/DELETE /questions/{id}` | RoundOut / QuestionOut / 204 | як для раундів; питання з відповідями → 409 `question_has_answers` | ✅ `backend/tests/api/test_quizzes.py::test_update_question_rechecks_variants`; `backend/tests/api/test_quizzes.py::test_reorder_and_delete_questions`; `backend/tests/api/test_games.py::test_answered_question_and_its_round_cannot_be_deleted` |
| A-12 | `POST /games` | 201 `{id, quiz_id, code, status, venue_name, created_at, started_at, finished_at, screen_token}` | порожній квіз → 409 `quiz_empty`; код 6 символів з алфавіту без 0/O/1/I, унікальний серед незавершених ігор | ✅ `backend/tests/api/test_games.py::test_create_game`; `backend/tests/api/test_games.py::test_cannot_start_game_with_empty_quiz`; `backend/tests/api/test_games.py::test_generated_codes_use_only_safe_characters`; `backend/tests/api/test_games.py::test_code_can_be_reused_after_game_finished` |
| A-13 | `GET /games`, `GET /games/{id}`, `GET /games/{id}/teams` | GameOut / `[{id, name, joined_at}]` | лише свої | ⚠️ пагінація за запитом, як в A-02 (D-33); `backend/tests/api/test_games.py::test_host_sees_teams_in_join_order`; `backend/tests/api/test_ownership.py::test_stranger_gets_404_everywhere_and_nothing_changes`; `backend/tests/api/test_ownership.py::test_strangers_lists_do_not_include_my_data` |
| A-14 | Ліміти за IP | login/register 10/хв, join 60/хв, lookup 120/хв → 429 `rate_limited` | IP з правого кінця `X-Forwarded-For` за `TRUSTED_PROXY_HOPS` | ⚠️ лічильники тепер у Redis, спільні для інстансів (D-39); ліміти й відповіді ті самі; `backend/tests/ws/test_ws_scenarios.py::test_rest_login_is_limited_per_ip`; `backend/tests/ws/test_ws_scenarios.py::test_rest_join_is_limited_per_ip`; `backend/tests/ws/test_ws_scenarios.py::test_forged_x_forwarded_for_does_not_reset_the_limit`; `backend/tests/ws/test_ws_limits.py::test_game_lookup_is_limited_per_ip`; `backend/tests/ws/test_scaling.py::test_login_limit_counts_attempts_on_every_instance` |
| A-15 | CORS | лише `FRONTEND_ORIGIN` (кілька — через кому) | `main.py` | ⚠️ preflight з чужого сайту: 200 без `Access-Control-Allow-Origin` замість 400 (браузер однаково блокує); `backend/tests/test_health.py::test_cors_allows_frontend_origin`; `backend/tests/test_health.py::test_cors_rejects_unknown_origin`; `backend/tests/test_health.py::test_cors_allows_each_configured_origin` |

## 3. WebSocket

Адреса: `/ws/games/{code}?ticket=<одноразовий квиток>` (**змінено, S-08**: замість `?token=<JWT>`; квиток з `POST /auth/ws-ticket`, 30 с, один раз, лише для цієї гри) | `?team_token=…` | `?screen_token=…`. Повідомлення: `{"type", "payload"}`.

### 3.1. Підключення

| ID | Правило | Код закриття | Паритет |
|---|---|---|---|
| W-01 | Origin не з `FRONTEND_ORIGIN` (без Origin — можна) | 4403 «Origin not allowed» | ✅ `backend/tests/ws/test_ws_limits.py::test_websocket_from_a_foreign_origin_is_refused`; `backend/tests/ws/test_ws_limits.py::test_websocket_without_origin_is_allowed_for_scripts` |
| W-02 | > 120 нових з'єднань з IP за хвилину (до перевірки токена) | 4429 | ✅ `backend/tests/ws/test_ws_limits.py::test_handshakes_per_ip_are_limited_before_the_token_is_checked`; `backend/tests/ws/test_scaling.py::test_new_websockets_per_ip_are_counted_across_instances` |
| W-03 | немає токена / кілька токенів / код не за шаблоном | 4400 | ✅ `backend/tests/ws/test_ws_scenarios.py::test_connection_requires_exactly_one_valid_token` |
| W-04 | гри немає | 4404 | ✅ `backend/tests/ws/test_ws_scenarios.py::test_connection_requires_exactly_one_valid_token` |
| W-05 | токен недійсний для цієї гри | 4401 | ✅ `backend/tests/ws/test_ws_scenarios.py::test_team_token_of_another_game_is_rejected`; `backend/tests/ws/test_channels_communicator.py::test_bad_token_is_closed_with_4401` |
| W-06 | квиток іншої гри (раніше: JWT не власника) | 4403 | ⚠️ змінено разом з адресою (S-08) `backend/tests/ws/test_ws_scenarios.py::test_a_ticket_of_another_game_is_refused`; `backend/tests/ws/test_ws_scenarios.py::test_a_ticket_opens_one_socket_only`; `backend/tests/ws/test_ws_scenarios.py::test_the_host_jwt_in_the_url_is_not_accepted_any_more` |
| W-07 | > 2 з'єднань команди / 3 екрана / 2 ведучого (на інстанс) | 4409 | ✅ `backend/tests/ws/test_ws_limits.py::test_third_phone_of_a_team_is_turned_away`; `backend/tests/ws/test_ws_limits.py::test_screen_and_host_limits`; `backend/tests/ws/test_ws_limits.py::test_a_reconnecting_phone_gets_in_once_a_slot_is_free` |
| W-08 | гра запущена до появи курсора, живий стан втрачено | 4410 | ✅ `backend/tests/ws/test_ws_scenarios.py::test_game_started_before_the_cursor_existed_closes_with_a_clear_code` |
| W-09 | Після підключення першим приходить `snapshot`; усе, що увійшло в snapshot, повторно не надсилається | — | ✅ `backend/tests/ws/test_reliability.py::test_snapshot_and_broadcast_do_not_duplicate_events`; `backend/tests/ws/test_channels_communicator.py::test_roles_get_their_own_snapshot_and_events` |

### 3.2. Вхідні повідомлення

| ID | type | Хто | payload | Фаза | Паритет |
|---|---|---|---|---|---|
| W-10 | `ping` | усі | `{}` | будь-яка → `pong {server_now}` | ✅ `backend/tests/ws/test_ws_scenarios.py::test_pong_carries_server_time_for_clock_sync` |
| W-11 | `submit_answer` | команда | `{question_id, text}` | QUESTION_ACTIVE | ✅ `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams`; `backend/tests/ws/test_ws_scenarios.py::test_answer_after_deadline_is_rejected`; `backend/tests/ws/test_ws_scenarios.py::test_long_answer_gets_a_friendly_rejection` |
| W-12 | `host:start_game` | ведучий | `{}` | LOBBY (потрібна ≥ 1 команда) | ✅ `backend/tests/engine/test_transitions.py::test_every_combination`; `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams` |
| W-13 | `host:close_question` | ведучий | `{}` | QUESTION_ACTIVE | ✅ `backend/tests/engine/test_transitions.py::test_every_combination`; `backend/tests/ws/test_failures.py::test_closing_a_question_by_hand_stops_its_timer` |
| W-14 | `host:open_review` | ведучий | `{}` | QUESTION_CLOSED | ✅ `backend/tests/engine/test_review_and_scoring.py::test_open_review_groups_answers_and_tells_only_the_host` |
| W-15 | `host:judge` | ведучий | `{is_correct, group_id}` або `{is_correct, team_ids[]}` (рівно одне) | REVIEW | ✅ `backend/tests/engine/test_review_and_scoring.py::test_judge_a_whole_group`; `backend/tests/engine/test_review_and_scoring.py::test_judge_single_teams_inside_a_group`; `backend/tests/engine/test_review_and_scoring.py::test_invalid_judge_commands` |
| W-16 | `host:reveal_answer` | ведучий | `{}` | REVIEW, усі відповіді оцінені | ✅ `backend/tests/engine/test_review_and_scoring.py::test_cannot_reveal_while_answers_are_unjudged`; `backend/tests/engine/test_review_and_scoring.py::test_question_without_answers_can_be_revealed` |
| W-17 | `host:show_leaderboard` | ведучий | `{}` | ANSWER_REVEALED | ✅ `backend/tests/engine/test_transitions.py::test_every_combination`; `backend/tests/engine/test_transitions.py::test_target_phases` |
| W-18 | `host:next` | ведучий | `{}` | ANSWER_REVEALED, LEADERBOARD | ✅ `backend/tests/engine/test_transitions.py::test_every_combination`; `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams` |
| W-19 | `host:finish` | ведучий | `{}` | LOBBY, ANSWER_REVEALED, LEADERBOARD | ✅ `backend/tests/engine/test_transitions.py::test_every_combination`; `backend/tests/ws/test_ws_scenarios.py::test_finished_game_can_still_show_the_podium` |

Помилки протоколу (з'єднання не закривається): `message_too_large` (> 8 КБ), `rate_limited` (> 5/с), `invalid_json`, `invalid_message`, `unknown_type`, `internal_error`, коди рушія (`forbidden`, `not_owner`, `invalid_transition`, `game_finished`, `no_teams`, `unknown_group`, `unknown_team`, `unjudged_answers` …). Відхилена відповідь команди → `answer_rejected {reason, message}` (`question_closed`, `time_is_up`, `wrong_question`, `empty`, `too_long`).

### 3.3. Вихідні повідомлення

| ID | type | Кому | payload | Паритет |
|---|---|---|---|---|
| W-20 | `snapshot` | тому, хто підключився | `{role, server_now, game{id, code, quiz_title, phase, version, question_count}, teams, question, timer, reveal, leaderboard}` + `host{…всі відповіді, групи, бали}` / `me{team_id, name, score, answer}` / `screen{answers_count}` | ✅ `backend/tests/engine/test_snapshot.py::test_host_sees_every_answer`; `backend/tests/engine/test_snapshot.py::test_team_sees_only_its_own_answer`; `backend/tests/engine/test_snapshot.py::test_screen_never_sees_any_answer_text`; `backend/tests/ws/test_channels_communicator.py::test_roles_get_their_own_snapshot_and_events` |
| W-21 | `team_joined` | ведучий, екран | `{team{id, name}, team_count}` (+ `answers_count`) | ✅ `backend/tests/ws/test_ws_scenarios.py::test_host_and_screen_see_teams_join_live` |
| W-22 | `question_started` | усі | `{question (без відповіді), ends_at, server_now, remaining_ms}` (+ `answers_count` ведучому й екрану) | ✅ `backend/tests/engine/test_answers_and_deadline.py::test_question_started_never_contains_the_correct_answer`; `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams` |
| W-23 | `answer_accepted` | лише ця команда | `{question_id, text, updated}` | ✅ `backend/tests/ws/test_ws_scenarios.py::test_resubmitted_answer_updates_the_same_row`; `backend/tests/ws/test_ws_scenarios.py::test_private_messages_reach_only_their_audience` |
| W-24 | `answers_count` | ведучий, екран | `{submitted, total}` | ✅ `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams` |
| W-25 | `question_closed` | усі | `{question_id, reason: "timer" \| "host"}` | ✅ `backend/tests/ws/test_ws_scenarios.py::test_timer_closes_the_question_for_everyone`; `backend/tests/ws/test_failures.py::test_closing_a_question_by_hand_stops_its_timer` |
| W-26 | `review_ready` | ведучий | `{question_id, groups[{id, representative, count, team_ids, variants, likely_correct, match_score, verdict}]}` при відкритті перевірки; **змінено (N-02):** після judge замість повного `review_ready` іде `review_groups_updated {question_id, groups[лише зачеплені]}`; snapshot при перепідключенні — повний | ⚠️ навмисна зміна протоколу (D-61) `backend/tests/engine/test_review_and_scoring.py::test_open_review_groups_answers_and_tells_only_the_host`; `backend/tests/engine/test_review_and_scoring.py::test_a_verdict_sends_only_the_group_it_touched`; `frontend/src/game/gameReducer.test.ts` |
| W-27 | `answer_revealed` | ведучий, екран, кожна команда окремо | ведучий і екран: `{question_id, correct_answer, explanation, correct_count, answered_count}`; кожна команда окремо: те саме + `your_answer, your_score` | ✅ `backend/tests/engine/test_review_and_scoring.py::test_reveal_tells_each_team_its_own_result`; `backend/tests/ws/test_ws_scenarios.py::test_private_messages_reach_only_their_audience` |
| W-28 | `leaderboard` | усі | `{teams[{team_id, name, score, delta, place}]}` | ✅ `backend/tests/engine/test_review_and_scoring.py::test_delta_is_relative_to_the_previously_shown_leaderboard`; `backend/tests/engine/test_snapshot.py::test_leaderboard_is_public_in_leaderboard_phase` |
| W-29 | `game_finished` | усі | `{leaderboard}` | ✅ `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams` |
| W-30 | `pong` | відправнику | `{server_now}` | ✅ `backend/tests/ws/test_ws_scenarios.py::test_pong_carries_server_time_for_clock_sync` |

## 4. Бізнес-правила гри

| ID | Правило | Паритет |
|---|---|---|
| G-01 | Фази: LOBBY → QUESTION_ACTIVE → QUESTION_CLOSED → REVIEW → ANSWER_REVEALED → [LEADERBOARD] → наступне питання або FINISHED; таблиця дозволів `engine/transitions.py` | ✅ `backend/tests/engine/test_transitions.py::test_rules_table_matches_the_specification`; `backend/tests/engine/test_transitions.py::test_every_combination` |
| G-02 | Сервер — джерело правди; клієнт лише показує | ✅ `backend/tests/ws/test_ws_scenarios.py::test_team_cannot_send_host_commands`; `backend/tests/ws/test_ws_scenarios.py::test_screen_is_read_only`; `backend/tests/ws/test_ws_scenarios.py::test_answer_after_deadline_is_rejected`; `frontend/e2e/resilience.spec.ts` |
| G-03 | Таймер на сервері: `ends_at`, відповідь приймається лише при `now < ends_at`; закриття таймером — `reason: "timer"` | ✅ `backend/tests/engine/test_answers_and_deadline.py::test_answer_exactly_at_deadline_is_rejected`; `backend/tests/engine/test_answers_and_deadline.py::test_answer_one_millisecond_after_deadline_is_rejected_even_before_timer_fires`; `backend/tests/engine/test_answers_and_deadline.py::test_timer_closes_the_question`; `backend/tests/ws/test_ws_scenarios.py::test_early_wakeup_does_not_close_the_question` |
| G-04 | Повторна відповідь замінює попередню (`updated: true`), у БД один рядок на (гра, питання, команда) | ✅ `backend/tests/ws/test_ws_scenarios.py::test_resubmitted_answer_updates_the_same_row`; `backend/tests/ws/test_failures.py::test_two_tabs_of_one_team_answering_at_once_keep_one_answer` |
| G-05 | Кожна прийнята відповідь записана в Postgres до `answer_accepted` | ✅ `backend/tests/ws/test_failures.py::test_a_save_that_fails_after_the_commit_loses_nothing`; `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams` |
| G-06 | Хто що бачить: команда — лише свою відповідь, вердикт і бали після показу; екран — жодних текстів відповідей; правильна відповідь — лише ведучому до показу | ✅ `backend/tests/engine/test_snapshot.py::test_correct_answer_is_hidden_before_reveal`; `backend/tests/engine/test_snapshot.py::test_screen_never_sees_any_answer_text`; `backend/tests/engine/test_snapshot.py::test_team_does_not_learn_its_verdict_or_score_during_review`; `frontend/e2e/full-game.spec.ts` |
| G-07 | Групування: нормалізація + rapidfuzz (max ratio / token_set / основи), поріг квізу, жорсткі правила чисел і заперечень, детермінований порядок | ✅ `backend/tests/engine/test_grouping.py::test_spec_example_in_full`; `backend/tests/engine/test_grouping.py::test_unrelated_answers_stay_apart`; `backend/tests/engine/test_normalize.py::test_normalize` |
| G-08 | Оцінка групою або командами; повторний judge перезаписує; показ неможливий з неоціненими | ✅ `backend/tests/engine/test_review_and_scoring.py::test_judge_a_whole_group`; `backend/tests/engine/test_review_and_scoring.py::test_judging_again_overrides_the_verdict`; `backend/tests/engine/test_review_and_scoring.py::test_cannot_reveal_while_answers_are_unjudged` |
| G-09 | Бали: points питання за правильну; місця 1-1-3; delta відносно попереднього показаного табло | ✅ `backend/tests/engine/test_review_and_scoring.py::test_points_follow_the_question_value`; `backend/tests/engine/test_review_and_scoring.py::test_standings_share_places_on_equal_scores`; `backend/tests/engine/test_review_and_scoring.py::test_delta_is_relative_to_the_previously_shown_leaderboard` |
| G-10 | Питання копіюються в гру на старті (зміни квізу не впливають на гру, що йде) | ✅ `backend/tests/ws/test_cursor.py::test_quiz_edited_during_the_game_does_not_change_a_rebuilt_game` |
| G-11 | Пізня команда (приєдналась під час гри) бачить поточний стан, бере участь з наступної відповіді | ✅ `backend/tests/ws/test_ws_scenarios.py::test_team_joins_in_the_middle_of_a_question`; `backend/tests/engine/test_review_and_scoring.py::test_late_team_starts_with_zero_and_appears_on_the_leaderboard` |
| G-12 | Перепідключення з тим самим токеном → snapshot з власною відповіддю і таймером | ✅ `backend/tests/ws/test_ws_scenarios.py::test_team_reconnects_and_gets_its_answer_back`; `backend/tests/ws/test_ws_scenarios.py::test_host_page_refresh_restores_everything`; `backend/tests/ws/test_channels_communicator.py::test_reconnect_with_the_same_token_restores_the_answer`; `frontend/e2e/resilience.spec.ts` |
| G-13 | Кілька інстансів: стан у Redis з версією, розподілений замок, подія з інстансу A доходить до клієнтів інстансу B; таймер закриває рівно один інстанс (claim TTL 5 с, повтор кожні 2 с) | ✅ `backend/tests/ws/test_reliability.py::test_two_instances_share_one_game`; `backend/tests/ws/test_reliability.py::test_question_closes_exactly_once_with_timers_on_two_instances`; `backend/tests/ws/test_failures.py::test_a_question_closes_even_if_the_instance_that_claimed_it_died`; `backend/tests/ws/test_failures.py::test_timer_claim_expires_within_seconds`; `scripts/prove_scaling.py` (docs/SCALING.md) |
| G-14 | Курсор гри в Postgres (`state_version`, `phase`, `question_index`, таймери, JSONB snapshot); fencing `WHERE state_version < new`; втрата Redis не губить гру | ✅ `backend/tests/ws/test_cursor.py::test_postgres_can_rebuild_the_game_after_every_command`; `backend/tests/ws/test_cursor.py::test_a_stale_writer_is_rejected_and_its_answers_rolled_back`; `backend/tests/ws/test_reliability.py::test_game_survives_redis_losing_its_data_mid_question` |
| G-15 | Статуси гри в БД: lobby → in_progress → finished, `started_at`, `finished_at` | ✅ `backend/tests/ws/test_full_game.py::test_full_game_with_two_teams`; `backend/tests/test_models.py::test_check_constraints` |

## 5. Модель даних (Postgres)

| Таблиця | Ключові колонки | Обмеження |
|---|---|---|
| `hosts` | id, email (unique, зберігається в нижньому регістрі), password_hash (bcrypt), display_name, created_at | |
| `quizzes` | id, host_id → hosts (CASCADE), title, description, default_answer_time_sec (60), similarity_threshold (85), created_at, updated_at | CHECK 5–600, 50–100 |
| `rounds` | id, quiz_id → quizzes (CASCADE), position (1…n без дірок), title | |
| `questions` | id, round_id → rounds (CASCADE), position, text, correct_answer, accepted_variants `varchar(200)[]`, answer_time_sec (NULL = як у квізі), points, explanation | CHECK 1–10, 5–600 |
| `games` | id, quiz_id → quizzes (**RESTRICT**), host_id → hosts (CASCADE), code, screen_token_hash, status, venue_name, created/started/finished_at; курсор: state_version, phase, question_index (−1), question_started_at, question_ends_at, question_closed_at (нове, міграція 0004, Етап 1), quiz_snapshot JSONB, groups JSONB, leaderboard JSONB, last_shown_scores JSONB | CHECK status і phase; частковий unique `uq_games_active_code` (code WHERE status <> 'finished'); `ix_games_code` |
| `teams` | id, game_id → games (CASCADE), name, name_key, token_hash (unique), joined_at | unique `uq_teams_game_id_name_key` (game_id, name_key) |
| `answers` | id, game_id → games (CASCADE), question_id → questions (**RESTRICT**), team_id → teams (CASCADE), raw_text, normalized_text, submitted_at, is_correct, points_awarded (0), judged_at | unique `uq_answers_game_question_team` |

Наслідки RESTRICT: квіз з іграми → 409 `quiz_has_games`; питання чи раунд з відповідями → 409 `question_has_answers` / `round_has_answers`.

Окремої таблиці `scores` немає: бали рахуються з `answers.points_awarded`.

## 6. Фронтенд

| ID | Функція | Паритет |
|---|---|---|
| U-01 | Маршрути: `/`, `/host/login`, `/host/register`, `/host` (квізи), `/host/quizzes/:quizId` (редактор), `/host/games/:gameId` (гра), `/play`, `/play/:code`, `/play/:code/game`, `/screen/:code#t=…[&f=формат]` | ✅ `frontend/e2e/full-game.spec.ts`; `frontend/e2e/resilience.spec.ts` (`/host/login`, `/host/games/:id`, `/play/:code`, `/play/:code/game`, `/screen/:code`). `/`, `/host/register`, `/host` і редактор квізу — без автотесту, перевірені вручну в браузері на етапі 6 |
| U-02 | i18n UA/EN з перемиканням наживо; кирилиця лише в `src/i18n` | ✅ `frontend/src/i18n/languages.test.ts`; `frontend/src/i18n/noHardcodedText.test.ts`; `frontend/src/components/LanguageSwitch.test.tsx` |
| U-03 | Дизайн «Неон і лев»: токени в `theme.css`, тест контрасту WCAG AA, лев у 4 позах | ✅ `frontend/src/theme/theme.contrast.test.ts`; пози лева — без автотесту (лише візуально) |
| U-04 | Ведучий: картки груп, клавіші Y/N/↑↓/Enter за `event.code`, смужка фаз, вибір формату екрана | ✅ `frontend/src/zones/host/ReviewPanel.test.tsx`; `frontend/src/zones/host/reviewKeys.test.ts` |
| U-05 | Телефон: офлайн-черга відповідей, керування під пальцем, збереження токена команди | ✅ `frontend/src/zones/play/answerQueue.test.ts`; `frontend/src/zones/play/PlayGamePage.test.tsx`; `frontend/src/zones/play/PlayJoinPage.test.tsx`; `frontend/e2e/resilience.spec.ts` |
| U-06 | Екран: формати Проєктор/ТВ/Зал (F), звук Web Audio (M), мова (L), стрілки місць на табло, подіум | ✅ `frontend/src/zones/screen/ScreenLayout.test.tsx`; `frontend/src/zones/screen/format.test.ts`; `frontend/src/zones/screen/sound.test.ts`; `frontend/src/game/placeMoves.test.ts` |
| U-07 | GameSocket: перепідключення з backoff + jitter, клієнтська черга ≤ 4/с, ping 15 с, синхронізація часу | ✅ `frontend/src/realtime/GameSocket.test.ts`; `frontend/src/realtime/reconnect.test.ts`; `frontend/src/realtime/timeSync.test.ts` |
| U-08 | ApiStatus: «Сервер прокидається…» з повторами до 2 хв | ✅ `frontend/src/components/ApiStatus.test.tsx` |

## 7. Інфраструктура й скрипти

| ID | Функція | Паритет |
|---|---|---|
| I-01 | `scripts/seed.py` — демо-ведучий і квіз (ідемпотентно) | ✅ `backend/tests/ws/test_seed.py::test_seed_twice_keeps_one_quiz`; `backend/tests/ws/test_seed.py::test_demo_quiz_plays_from_lobby_to_podium` |
| I-02 | навантажувальний тест — N команд відповідають в останні секунди | ✅ замінено Locust `loadtest/locustfile.py` (той самий сценарій і ті самі виміри, плюс шторм перепідключень); asyncio-скрипт видалено 25.12.2026; прогони в `docs/LOAD_TEST.md` |
| I-03 | `scripts/wake.py`, `scripts/backup.py` | ✅ `backend/tests/test_ops_scripts.py::test_wake_waits_through_a_sleeping_service`; `backend/tests/test_ops_scripts.py::test_rotate_keeps_the_newest_copies` |
| I-04 | Docker Compose: api + postgres + redis; Dockerfile без root з HEALTHCHECK | ✅ `backend/tests/test_deploy_files.py::test_backend_image_is_multi_stage_and_not_root`; `backend/tests/test_deploy_files.py::test_only_nginx_is_reachable_from_outside` |
| I-05 | CI: ruff, mypy, pytest з `REQUIRE_REDIS=1` і порогом покриття 95 %; фронтенд typecheck, lint, vitest, build | ✅ `.github/workflows/backend.yml`, `frontend.yml`, `e2e.yml`, `ops.yml` (локально прогнано всі кроки, крім Docker; на GitHub ще не запускались) |
| I-06 | Логи маскують токени (`token=***`) | ✅ `backend/tests/realtime/test_realtime_units.py::test_log_filter_redacts_access_log_arguments`; `backend/tests/test_observability.py::test_json_lines_carry_request_and_game_and_hide_tokens` |
| I-07 | Безпечні заголовки й CSP у `frontend/vercel.json` | ✅ `frontend/vercel.json` без змін; для VPS ті самі заголовки в nginx: `backend/tests/test_deploy_files.py::test_nginx_template` |

## 8. Знайдено аудитом (не було в переліку)

Контрактний прогін `scripts/contract_check.py` (256 кроків REST і WebSocket на обох версіях, режими memory і Redis) знайшов поведінку, якої перелік не містив. Подробиці — `docs/AUDIT_REPORT.md`.

| ID | Поведінка | Паритет |
|---|---|---|
| X-01 | Мова повідомлень API: англійська | ✅ після виправлення P-01 (була суміш української й англійської): `backend/tests/api/test_validation.py::test_api_messages_are_english_like_the_fastapi_version` |
| X-02 | `Authorization: Basic …` або `Bearer` без токена → 401 `not_authenticated` | ✅ після виправлення P-04: `backend/tests/api/test_auth.py::test_another_scheme_or_no_token_counts_as_missing` |
| X-03 | Документація API: `/docs`, `/redoc`, `/openapi.json` | ⚠️ тепер `/api/docs` і `/api/schema`; старі адреси ведуть туди (301): `backend/tests/test_health.py::test_old_api_doc_urls_lead_to_the_new_ones` |
| X-04 | Тексти повідомлень валідації (коди помилок і поля ті самі) | ⚠️ інші англійські формулювання DRF; клієнт показує текст за кодом |
| X-05 | Невідомий шлях і 405 | ⚠️ було `{"detail": "..."}` (не наш формат), стало `{"error": {...}}`; у dev (`DEBUG=True`) невідомий шлях — HTML Django: `backend/tests/test_health.py::test_unknown_url_and_method_answer_in_the_error_shape` |
| X-06 | Заголовок `Allow` у кожній відповіді | ⚠️ додає DRF, нешкідливо |
| X-07 | Стан гри в Redis живе 24 год (TTL) | ✅ однаково (перевірено `redis-cli ttl` на обох версіях) |
| X-08 | Протокол WebSocket: 123 кроки (10 кодів закриття, повна гра, помилки протоколу, пізня команда, друга вкладка ведучого) | ✅ ідентично в обох режимах сховища (`scripts/contract_check.py`) |

## 9. Що НЕ входить у старий проєкт (у ТЗ переходу згадано)

- **Медіа / Cloudinary** — у Quiz Night немає завантаження файлів. Не переносимо.
- **Звіт після гри** — раніше не існувало. Додається як нова функція на етапі 7 (Celery).
- **Таблиця `scores`** — немає (див. розділ 5).
- **Подія `join` по WebSocket** — приєднання йде через REST `POST /join/{code}`, по WebSocket команда лише підключається з токеном.
- **Адреса `/ws/game/{code}`** у ТЗ переходу — у коді `/ws/games/{code}`. Лишаємо як є (паритет протоколу).
