# Quiz Night — Test Cases

Format: priority (P1 = blocks a game night, P2 = important, P3 = nice to have),
preconditions, steps, expected result, and the automated test that runs the case.
"Newman n.m" = folder n, request m of `qa/postman/quiz-night.postman_collection.json`.

## Accounts and session

### TC-01 · Registration signs the host in with httpOnly cookies — P1
- **Pre:** no account with the e-mail.
- **Steps:** POST `/api/auth/register` with e-mail, password, display name.
- **Expected:** 201; cookies `qn_access`, `qn_refresh` (httpOnly) and `qn_csrf` (readable)
  are set; the body has no JWT; `document.cookie` and `localStorage` hold no token.
- **Automated:** Newman 2.1; e2e `auth.spec.ts` › sign-in puts no token where page scripts can read it.

### TC-02 · A wrong password is refused with the common error shape — P2
- **Steps:** POST `/api/auth/login` with a wrong password; then the same in the login form.
- **Expected:** 401, `{"error": {"code", "message"}}`; the form shows an alert, no sign-in.
- **Automated:** Newman 2.3; e2e `a11y.spec.ts` (state `login-error`).

### TC-03 · A cookie write without X-CSRF-Token is refused — P1
- **Pre:** signed in with cookies.
- **Steps:** POST `/api/quizzes` without the header; again with a wrong value; again with
  the `qn_csrf` value.
- **Expected:** 403 `csrf_failed`, 403 `csrf_failed`, 201.
- **Automated:** Newman 2.5 (and the collection's CSRF script for all writes);
  `tests/api/test_auth_cookies.py` (3 tests).

### TC-04 · An expired access cookie is refreshed without the host noticing — P2
- **Steps:** sign in; delete `qn_access`; open `/host`.
- **Expected:** the page loads signed in; a new access cookie; the refresh cookie rotated.
- **Automated:** e2e `auth.spec.ts` › an expired access cookie is refreshed…; Newman 5.1.

### TC-05 · Logout revokes the session on the server — P1
- **Steps:** sign in; Sign out; replay the old refresh cookie with its CSRF value.
- **Expected:** redirected to login; the replay gets 401; `/api/auth/me` gets 401.
- **Automated:** e2e `auth.spec.ts` › logout clears the session…; Newman 5.2–5.3.

## Quiz editor and games

### TC-06 · The host builds a quiz — P1
- **Steps:** create a quiz; rename it; add a round; add a question; add an accepted
  variant; read the quiz.
- **Expected:** 201/200 for each step; the quiz has one round with one question and the
  variant.
- **Automated:** Newman 3.1–3.8; `tests/api/test_quizzes.py`.

### TC-07 · An unknown field is a validation error, not silently ignored — P3
- **Steps:** POST a question with `answer_tim_sec` (typo).
- **Expected:** 422 `validation_error`.
- **Automated:** Newman 3.6; `tests/api/test_validation.py`.

### TC-08 · A game gets a code and a screen token shown only once — P1
- **Steps:** POST `/api/games`; GET `/api/games/{id}`.
- **Expected:** a 6-character code and a screen token on create; no screen token on read.
- **Automated:** Newman 4.1–4.2; `tests/api/test_games.py` › test_screen_token_is_not_returned_again.

### TC-09 · Teams join by code; names are unique in a game — P1
- **Steps:** join as "Owls …"; join again with the same name; join a missing code.
- **Expected:** 201 with a team token; 409 `team_name_taken`; 404 `game_not_found`; the
  host's team list shows one team.
- **Automated:** Newman 4.3–4.6; `tests/api/test_games.py` (case-insensitive and
  look-alike names).

## Playing a game

### TC-10 · Host, three phones and the room screen play to the final — P1
- **Pre:** a game with one question (60 s).
- **Steps:** three teams join; host starts; teams answer "Shevchenko", "shevchenko",
  "Franko"; host closes, reviews (accepts the first group, rejects "Franko"), reveals,
  shows the scoreboard and the final; downloads the CSV.
- **Expected:** the two spellings form one group; "Correct!" for two phones, "Not this
  time" for one; a shared 1st place; "Winners" on the screen; `quiz-night-<code>.csv`.
- **Automated:** e2e `full-game.spec.ts` › host, three phones and the room screen…

### TC-11 · The host signs in through the form and sees the game — P2
- **Automated:** e2e `full-game.spec.ts` › a host signs in through the form…

### TC-12 · The correct answer is never sent before the reveal — P1
- **Steps:** record every WebSocket frame of the room screen and of a team with a wrong
  answer until the review.
- **Expected:** no frame contains the correct answer; it is not on either page.
- **Automated:** e2e `full-game.spec.ts` (frames attached to the Allure report); WS tests
  in `tests/ws/`.

### TC-13 · The room screen needs its token — P1
- **Steps:** open `/screen/<code>` without `#t=`.
- **Expected:** "Open the screen link the host shows you."; joining still works.
- **Automated:** e2e `full-game.spec.ts` › the room screen opens with its token only.

### TC-14 · A phone that loses the network keeps its answer and its team — P1
- **Steps:** go offline during a question; send an answer; go online; reload the page.
- **Expected:** "No connection. Reconnecting…", then the answer is queued, delivered
  ("Answer received ✓"), and still there after the reload; the game has one team, not two.
- **Automated:** e2e `resilience.spec.ts` › a phone that loses the network…

### TC-15 · A late answer is refused by the server, not only hidden — P1
- **Steps:** answer in time; let the timer close the question; send another answer over
  the WebSocket with the team's token.
- **Expected:** `answer_rejected` with `question_closed`; the review shows only the
  answer sent in time.
- **Automated:** e2e `resilience.spec.ts` › a late answer is refused…

### TC-16 · The host's socket opens with a one-time ticket — P1
- **Steps:** open the host page; watch WebSocket URLs; POST `/api/auth/ws-ticket`.
- **Expected:** the URL carries `ticket=`, never the access token; a ticket opens one socket only.
- **Automated:** e2e `auth.spec.ts` › the host socket works with a ticket…; Newman 4.7;
  `tests/ws/test_ws_scenarios.py` (ticket tests).

## Non-functional

### TC-17 · No WCAG 2.1 A/AA violations in any page or game phase — P2
- **Expected:** axe finds 0 violations in 25 states (start, login, editor, every phase in
  every zone).
- **Automated:** e2e `a11y.spec.ts`.

### TC-18 · The app opens offline; the API is never served from a cache — P2
- **Expected:** offline reload shows the app and a "No connection" note; `fetch('/api/health')`
  fails instead of returning cached data; Chrome reports no installability errors.
- **Automated:** e2e `pwa.spec.ts`.

### TC-19 · 150 teams answer 2 s before the deadline: all accepted — P1
- **Steps:** two prod-mode instances behind nginx; Locust 150 users, 3 games, 12 questions,
  all teams reconnect at question 6.
- **Expected:** every answer sent in time is accepted; no failed requests.
- **Result (25.12.2026):** 1 800 / 1 800 accepted, 0 failures (`docs/OBSERVABILITY.md`).
- **Automated:** manual run, `loadtest/locustfile.py`.

### TC-20 · Error reports carry no secrets; nothing is sent without a DSN — P1
- **Expected:** with no DSN the transport receives no events; with a DSN an error event has
  no cookies, body, local variables, Authorization header or token values.
- **Automated:** `tests/test_sentry.py`; `frontend/src/lib/sentry.test.ts`.
