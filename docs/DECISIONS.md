# Design decisions

Each entry: what was decided, why, and what else was considered.
The redesign runs on the Git branch `design/neon`, one commit per stage.
The design canvas with all concepts: Claude artifact "Quiz Night — варіанти стилю".

## D-01 · Concept: "Neon & Lion" (2026-12-21)

**Decision.** Concept 1 from the canvas, with a lion mascot (see D-02) instead of the beaver:
dark bar background, amber neon line as the main accent, lilac as a second accent.

**Why.**
- The game happens in a dark bar with a projector: a dark theme does not dazzle and reads well from far away.
- Mostly student audience: playful, but not childish.
- The structure of the current UI stays; mostly tokens change, so the risk for game logic is low.

**Alternatives.**
- "Prime time" (navy + gold, game-show look): strongest on a big screen, looks empty without a projector.
- "Campus" (Fixel font, coral + lime, light/dark phone): lightest and most "product-like", less pub character.
- Beaver mascot that "sorts" answers: explains grouping, but the owner preferred a lion (a Lviv nod).

## D-02 · Mascot: flat cartoon lion "A", only where it does not get in the way

**Decision.** Lion variant "A" from the canvas: flat colours without outlines, natural orange mane,
big eyes with highlights and blush. One body and head; poses change only paws, eyes, mouth and the prop:

| Pose | File | Where |
|---|---|---|
| with a microphone | `frontend/src/assets/mascot/lion-mic.svg` | lobby on the projector, home page |
| nod + check mark | `lion-ok.svg` | team phone after sending an answer |
| cheering | `lion-cheer.svg` | projector, answer reveal |
| with a cup | `lion-cup.svg` | final, projector and winners' phones |

Each file is a plain SVG of about 3–4 kB. Not on the host screen: that screen is for fast, error-free work.
The SVGs are stored now; wiring them into screens is the mascot stage.

**Alternatives** (all on the canvas, page "Концепції v2"): neon outline lion (lost detail on phones in daylight),
sticker lion, geometric lion (hard to give emotions), head-only badge (kept as an idea for the favicon),
chibi lion in brand colours (too cute for a bar), hybrids B and C (bigger head; C with a lilac mane ring),
a beaver that "sorts" answers (the owner preferred a lion: a Lviv nod).

## D-03 · Fonts: Unbounded + Manrope, self-hosted via Fontsource

**Decision.** `@fontsource-variable/unbounded` for headings, timer and scoreboard;
`@fontsource-variable/manrope` for the interface. Both OFL, both with Cyrillic, variable (one file per script).

**Why.** Self-hosting: no request to Google from players' phones (privacy, works on a venue's local network),
versions are pinned in `package.json`. Each file has `unicode-range`, so a browser loads only the scripts on the page.

**Measured cost** (from `vite build`): Latin + Cyrillic files of both fonts are 14 + 25 + 31 + 51 ≈ 121 kB of woff2.
The other subsets (Greek, Vietnamese, Latin Extended) are built but not downloaded for Ukrainian or English text.

**Alternatives.** Fixel (Ukrainian, OFL, not on Fontsource: would need manual files), Inter (previous, neutral),
Google Fonts CDN (simpler, but an external request and no version pinning).

## D-04 · Palette and a contrast test

**Decision.** New tokens in `frontend/src/theme/theme.css`:

| Token | Value | Use |
|---|---|---|
| bg | #0d0b14 | page |
| surface | #17131f | cards |
| surface-raised | #221c2e | raised cards, rows |
| border | #3a3049 | decorative dividers |
| border-strong | #7d6f92 | inputs and outlined buttons |
| text | #fff7ec | main text |
| muted | #b4a9c4 | secondary text |
| primary | #ffb627 | main action, timer |
| primary-contrast | #1b1200 | text on primary |
| accent | #c4a3ff | "new / selected" |
| success | #3ddc97 | accepted |
| danger | #ff5c7a | rejected, errors |

`theme.contrast.test.ts` reads `theme.css` and fails if any text colour drops below 4.5:1
on any surface, or `border-strong` below 3:1 (WCAG 2.2 AA, 1.4.3 and 1.4.11).
The old `border` (about 1.6:1) stays for decorative dividers only; inputs and outlined buttons moved to `border-strong`.

**Why a test.** Palette tweaks are the most likely future change, and contrast breaks silently.

**Alternative.** Checking by hand in Coolors: easy to forget, and the full-palette check there is a paid feature.

## Known issues found during stage 1 (to fix in later stages)

- On a phone the long placeholder of the game code field ("НАПРИКЛАД, K7M…") is cut off by the wide letter spacing.
- Inputs use `outline-none` and show focus only by border colour; a visible focus ring is planned for the phone stage.

## D-05 · Host review: group cards and keyboard (stage 2)

**Decision.** The review is a list of cards, one per group of similar answers: number of teams, the main text,
other spellings, team names (first 4, then "ще N"), and two large buttons (≥44 px). The chosen verdict button is
filled and has `aria-pressed`, so the host sees and screen readers announce what was decided.
A verdict can be changed until the answer is revealed: the engine (`_judge`) simply overwrites it, no new protocol needed.

Keyboard: ↑/↓ (or J/K) choose a group, Y (or A) accepts, N (or D) rejects, Enter opens per-team judging.
After Y/N the selection jumps to the next group that still needs a decision.

**Why.**
- The host judges under time pressure in a noisy room: one key per group is faster than aiming the mouse.
- Keys are matched by `event.code` (the physical key), so Y and N work in the Ukrainian layout,
  where `event.key` would be "н" and "т".
- Shortcuts are ignored while typing in a field, with Ctrl/Cmd/Alt, and for a held-down key (no accidental series of verdicts).

**Alternatives.** Swipe gestures (tablet only, easy to trigger by accident); a single "accept all likely correct" button
(fast, but hides mistakes of the automatic grouping, which the host must see); Enter as "reveal answer"
(rejected: one stray key would show the answer to the whole room).

## D-06 · Question progress strip (stage 2)

**Decision.** Above the question the host sees five steps: Question → Time up → Review → Reveal → Scoreboard,
the current one filled with amber and marked `aria-current="step"`. Next to a disabled "Show answer" button a line
explains why it is disabled.

**Why.** Under pressure the host should not have to guess what comes next or why a button does not react.

**Alternative.** Only the button labels (as before): less screen space, but no sense of where the evening is.

## D-07 · Screen format (Projector / TV / Hall) moves to the projector stage

**Decision.** The format switch will live on the projector page itself (and can be preset by a parameter in the
screen link the host copies). It is not on the host screen yet.

**Why.** All projector sizes are in `vh`; the format changes those sizes, so it belongs with the projector work.
A host-side switch that changes nothing yet would only confuse. A switch sent through the server would need a
protocol change, which the redesign avoids.

## D-08 · Team phone: controls under the thumb (stage 3)

**Decision.** During a question the text and timer stay at the top; the answer field and the "Send" button sit in
the lower part of the screen (a sticky card, 56 px tall controls). The layout uses `100dvh` and the iPhone safe area,
so the button is not hidden behind the browser bar or the home indicator. Inputs use 18 px text (iOS does not zoom in).

**Why.** People hold a phone in one hand with a drink in the other; the lower third is what the thumb reaches.

**Alternative.** Field right under the question (as before): fine on small phones, a long stretch on big ones.

## D-09 · Offline answers wait in a queue (stage 3)

**Decision.** If the socket is not open when a team presses "Send", the answer is kept and shown as
"waits in the queue"; it is sent automatically after reconnecting. It is sent only after the fresh snapshot of the
new connection arrives (`GameView.synced`), so a phone never acts on a stale view. If the question ended meanwhile,
the answer is dropped and the team is told so on the "Time's up" card.

**Why.** Bar Wi-Fi drops for a few seconds all the time; losing a typed answer is the worst experience on a phone.
Waiting for the snapshot avoids sending an answer to a question that is already closed.

**Limits.** The queue lives in memory: reloading the page while offline loses it (the server still keeps
any answer that did arrive). In a real Chromium run with emulated offline the existing socket stayed half-open,
so the browser delivered the message itself after the network came back; the queue path is covered by unit tests
(`answerQueue.test.ts`, offline cases in `PlayGamePage.test.tsx`).

**Alternatives.** Service worker with background sync (heavier, needs HTTPS and more testing for little gain here);
sending over REST as a fallback (needs a new endpoint, i.e. a backend change).

## D-10 · Accessibility basics on all screens (stage 3)

**Decision.** One visible focus ring for every control (`:focus-visible`, 3 px lilac); `outline-none` removed
everywhere. Field hints are linked with `aria-describedby` and are not part of the field's name.
Lion pictures are decorative (`alt=""`): the text next to them always says the same thing.

**Why.** WCAG 2.2: 2.4.7 Focus Visible, 2.4.11 Focus Not Obscured, 1.3.1 Info and Relationships.

## D-11 · Screen format: Projector / TV / Hall (stage 4)

**Decision.** Every projector text size is `calc(Nvh * var(--s))`. The format sets `--s` and the frame padding:
Projector 1.0 (default), TV 0.92 with thinner margins, Hall 1.2 with secondary lines hidden (`hall:` variant).
The host picks the format in the lobby and it goes into the screen link (`#t=…&f=hall`); on the screen itself
F switches formats and the choice is remembered on that device.

**Why.** The person who sets up the room knows the screen; no server or protocol change is needed.
The format stays in the fragment, like the token, so it never reaches server logs.

**Alternative.** A host-side switch sent through the server to the screen (live, but a protocol change).

## D-12 · Projector motion and the scoreboard (stage 4)

**Decision.**
- The correct answer appears with a short "light up" (scale + blur, 700 ms); the lion cheers if anyone was right.
- The last 5 seconds of the timer pulse; big numbers have a soft neon glow.
- Scoreboard rows slide to their new places (FLIP, already there) and show ▲/▼ with the number of places moved.
  Previous places are rebuilt from the data (score − points of this question), so arrows also appear when the
  scoreboard opens fresh or the screen reconnects. After the first question no arrows are shown (everyone was at zero).
- With "reduce motion" in the OS every animation and transition ends at once (global rule in `theme.css`).

**Found while testing.** The first version remembered places between renders; in the real run the scoreboard
is a new component every time it opens, so no arrows ever appeared. Rebuilding from the data fixed it.

**Alternative.** Sending previous places from the server (exact for every case, but a protocol change).

## D-13 · Sounds: synthesized in the browser, projector only (stage 5)

**Decision.** Four short cues made with the Web Audio API (oscillators with a soft envelope), no audio files:
a tick in each of the last 5 seconds, a rising "ta-da" on the answer reveal, a fanfare at the end,
a soft "pop" when a team joins the lobby. Only the room screen plays sound; phones and the host stay silent.
M or the button in the corner mutes; the choice is remembered on that device. Browsers block audio until the page
is clicked or a key is pressed, so the screen shows "click anywhere to turn the sound on" until then.
A reconnect does not replay sounds (no cue on the first snapshot).

**Why.** No files means no licence questions, no downloads on slow venue Wi-Fi and nothing to host.
Phones in a bar would only add noise; the room hears the projector's speakers.

**Alternatives.** CC0 sound files (e.g. Freesound with the CC0 filter): richer sound, but files to download,
check and host, and this environment cannot download them. A host-side mute sent through the server
(a protocol change).

## D-14 · English next to Ukrainian (stage 6)

**Decision.** `i18n/en.ts` with the same keys as `uk.ts`. The `Messages` type (uk.ts with every string widened)
makes a missing key or a wrong function signature a compile error; `languages.test.ts` also checks at runtime:
same keys, same parameters, no empty strings, no Cyrillic in English, natural plurals ("1 point", "2nd place").
App code imports `t` from `i18n/index.ts`, a live binding switched by `setLang()`; `<html lang>` follows.
The first language is the saved choice, else Ukrainian when the browser lists Ukrainian (or nothing), else English.
The UK · EN switch is on the home page, the team pages and the host header; on the projector the L key switches.
Quotes around answers come from the dictionary too («…» / “…”).

**Why.** Students include international ones; a switch is cheap once all text lives in one place
(the rule enforced since stage 1 by `noHardcodedText.test.ts`). Quiz content stays in the language the host wrote it.

**Limits.** Switching language re-mounts the app (the page stays, sockets reconnect in about a second);
switching mid-question is rare enough for that.

**Alternatives.** react-i18next or FormatJS (pluralization rules, lazy loading; worth it with more languages,
an extra dependency now); one global language chosen by the host for everyone (simpler, but forces a language
on every phone).

## D-15 · Client IP from the right end of X-Forwarded-For (audit A-01)

**Decision.** `client_ip()` reads `X-Forwarded-For` itself and takes the entry `TRUSTED_PROXY_HOPS` places from
the right (Render: 1). `start.sh` no longer passes `--proxy-headers`.

**Why.** Each proxy appends the address it saw, so only the right end is written by someone we trust.
Uvicorn with `--forwarded-allow-ips='*'` took the left end, which the client writes: in the audit, 14 failed
logins with forged headers got no 429. Render appends to the header and does not clear it.

**Alternatives.** Listing Render's proxy addresses in `--forwarded-allow-ips` (Render does not publish a fixed list);
a provider-specific header such as `CF-Connecting-IP` (undocumented on Render, could change).

## D-16 · Hard rules before fuzzy matching: numbers and negation (audit A-04)

**Decision.** Two answers are never similar if their numbers differ ("100" / "1000", "1991" / "1990") or if only one
of them contains a negation word (не, ні, ніколи, not, no, never). Otherwise the score is unchanged.

**Why.** Fuzzy scores treat "1000" as 85.7 % like "100" and "не франко" as 100 % like "франко" (token set),
and both got the "likely correct" mark: one click would give points for a wrong answer.

**Trade-off.** "Людовик XIV" and "Людовик 14" are now separate groups; the host judges both (one more click,
no wrong points). Words that only contain "не" ("небо", "Нева") are not negations: the rule looks at whole words.

## D-17 · Shortcuts never cancel a button's own Enter (audit A-05)

**Decision.** Enter is a shortcut only when focus is not on a button, link or `role="button"`. Focusing a group
card's button selects that card, so Y / N act on the group the keyboard user is on.

**Why.** The global Enter handler called `preventDefault()`, so Tab + Enter on "Accept" judged nothing and opened the
team list instead (WCAG 2.1.1). Found by the audit, not by the earlier tests, which clicked with a mouse.

## D-18 · Free-plan operations: wake, back up, say what is happening (audit A-02, A-06, A-08–A-10)

**Decision.**
- `scripts/wake.py` wakes the API before a game; the home page shows "the server is waking up" and keeps checking
  for up to two minutes instead of saying "unavailable" at once.
- `scripts/backup.py` makes and verifies weekly copies (the free Postgres has none and expires after 30 days).
- WebSocket connections from another site's Origin are closed with 4403 (scripts without Origin still work).
- `GET /join/{code}` is limited per IP (`REST_LOOKUP_PER_MINUTE`, 120).
- Vercel sends a Content-Security-Policy (no inline scripts, no framing; `data:` fonts are allowed because Vite
  inlines small font files) and `nosniff`, `Referrer-Policy`, `X-Frame-Options`, `Permissions-Policy`.

**Checked.** A full game in Chromium against the built frontend served with exactly these headers: 0 console errors
(the first run found the blocked `data:` fonts, then fixed).

**Not solved in code:** the CPU of the free instance (A-03) and the database plan (A-02) are hosting decisions.


---

# Migration to Django (December 2026)

Goal: the same behaviour on Django + DRF + Channels (+ Celery), as a learning project.
The parity contract is `docs/FEATURE_INVENTORY.md`; the FastAPI version stays in the tag `fastapi-final`.

## D-19 · A new folder `backend_dj/` during the migration, `backend/` in the end

**Chosen.** The Django backend grows in `backend_dj/` next to the FastAPI `backend/`; stage 10 deletes the old code and renames the folder to `backend/` (deploy configs and docs keep the old path).

**Alternatives.** Rewrite inside `backend/` (two frameworks, two `tests/` and two dependency sets in one folder until the end); a separate repository (loses the shared history the tag points to).

**Why.** Both versions stay runnable side by side, so every stage can be compared with the old server; CI runs both until the switch.

## D-20 · Ruff for linting and formatting, no separate Black

**Chosen.** `ruff check` + `ruff format` in CI and in pre-commit.

**Alternatives.** Black + ruff (the brief says "ruff/black").

**Why.** `ruff format` is a Black-compatible formatter (same output for practically all code), already used by the project, one tool instead of two, ~100× faster.

## D-21 · One typed settings object; Django settings are built from it

**Chosen.** `common/app_settings.py` (pydantic-settings, the same fields as the FastAPI `Settings`) reads env and `.env`; `config/settings/base.py` builds `DATABASES`, `SIMPLE_JWT`, CORS from it; `dev`, `test`, `prod` modules only change what differs. `prod` refuses to start with default or short `JWT_SECRET` / `DJANGO_SECRET_KEY`.

**Alternatives.** `django-environ` and plain `os.environ` reads in `settings.py`.

**Why.** Same variable names and validation as before (parity of `.env.example`), typed access in code, and the validation rules are already tested.

New variables: `DJANGO_SECRET_KEY` (Django's own signing key, separate from the JWT secret), `ALLOWED_HOSTS`, `DJANGO_SETTINGS_MODULE`.

## D-22 · An ASGI wrapper with a per-app Runtime

**Chosen.** `realtime/app.py` `create_app(settings)` returns an ASGI app: Channels `ProtocolTypeRouter` (HTTP → Django, WebSocket → consumers) wrapped by a small class that answers ASGI `lifespan` and puts a `Runtime` (settings + game hub + limiters) into every scope. Views and consumers read it with `runtime_of(...)`.

**Alternatives.** Globals created at import time (module-level hub), Django settings for everything.

**Why.** Django settings are global per process, but the tests start two "server instances" with different limits in one process (that is how scaling and restarts are tested). Lifespan gives the hub a clean start and stop (timers, Redis connections). The old test suite talks to the app through Starlette's `TestClient`, which works with any ASGI app, so the same tests can run against Django.

## D-23 · Test database by pytest-django

**Chosen.** pytest-django creates `test_<name>` from `DATABASE_URL`, runs the Django migrations once per session and drops it at the end.

**Alternatives.** The old custom fixture (fixed `quiz_test` database, refuses names without `_test`).

**Why.** The standard Django way; it never touches the real database by construction, so the old safety rule is no longer needed.

## D-24 · The same tables and column names as the FastAPI schema

**Chosen.** Django models with `db_table = "hosts" | "quizzes" | …`, the same column names (`password_hash` stays `password_hash` via `db_column`), the same CHECK and UNIQUE constraint names, the partial unique index on active game codes and `ix_games_code`, 32-bit ids (`DEFAULT_AUTO_FIELD = AutoField`). Extra columns only where Django needs them: `hosts.last_login`, `is_active`, `is_staff`, `is_superuser`.

**Alternatives.** Django's default names (`accounts_host`, `quizzes_quiz`, …).

**Why.** Scripts (`backup.py`, raw SQL in tests and docs) keep working, the old data can be copied 1:1, and the learning notes about the schema stay true.

## D-25 · Hosts are Django users with plain bcrypt hashes

**Chosen.** `accounts.Host(AbstractBaseUser)` is `AUTH_USER_MODEL`; `set_password` / `check_password` store and check a plain bcrypt hash (`$2b$12$…`), exactly the format of the FastAPI version, with the same 72-byte rule.

**Alternatives.** Django's `BCryptSHA256PasswordHasher` (format `bcrypt_sha256$…`): old hashes would need a custom hasher or a password reset for every host.

**Why.** Imported hosts log in with their old passwords; the same account works for the REST API (JWT) and the admin site.

## D-26 · `on_delete`: CASCADE where the child cannot live alone, PROTECT where history matters

| Relation | on_delete | Why |
|---|---|---|
| quiz → host, game → host | CASCADE | Deleting an account deletes its quizzes and games |
| round → quiz, question → round | CASCADE | A round makes no sense without its quiz |
| game → quiz | PROTECT | A played quiz keeps its games (API: 409 `quiz_has_games`) |
| answer → question | PROTECT | An answered question cannot disappear (409 `question_has_answers`) |
| team → game, answer → game / team | CASCADE | Teams and answers belong to one game |

Difference from FastAPI: Django runs CASCADE/PROTECT in Python (it deletes children itself), the database foreign keys are `DEFERRABLE INITIALLY DEFERRED` without `ON DELETE`. A raw `DELETE FROM quizzes` in SQL now fails instead of cascading. The API checks the same conditions before deleting, so its answers do not change.

## D-27 · Django Admin as the quiz editor, scoped to the signed-in host

**Chosen.** Every host has `is_staff=True` and permissions only for the `quizzes` app. Quiz page: rounds inline; round page: questions inline (positions are editable numbers); search and filters. Querysets and foreign-key choices are filtered by `request.user`; a new quiz gets the signed-in host. Superusers see everything, including games and hosts.

**Alternatives.** Django's permission tables and groups (more setup for the same result); a separate admin per host (django-guardian).

**Why.** Questions inside rounds inside quizzes need two levels of inlines; Django Admin has one level, so the round page holds the question inline. The React editor stays the main editor; the admin is a second, quick way.

## D-28 · Data migration: `import_legacy` command instead of `migrate --fake-initial`

**Chosen.** A fresh database gets the Django migrations; `python manage.py import_legacy --source <old URL>` copies all rows with their ids in one transaction, moves the id sequences and keeps bcrypt hashes. It refuses a database that already has hosts and never prints the source URL (it contains a password).

**Alternatives.** Run Django on the old database with `migrate --fake-initial`.

**Why.** The old `hosts` table lacks `last_login` / `is_staff` / …; faking the initial migration would mark them as created when they are not. Copying is explicit, repeatable and tested against the real old schema (`tests/fixtures/legacy_schema.sql`, a `pg_dump` of the `fastapi-final` migrations).

Plan for the deployed database: (1) `backup.py` of the old database; (2) a new empty database for Django; (3) `migrate`; (4) `import_legacy`; (5) check the host page and a game; (6) switch `DATABASE_URL`. The old database stays untouched for rollback.

## D-29 · DRF with APIViews and serializers that copy the pydantic rules

**Chosen.** Plain `APIView` classes (one per URL) and serializers. Request serializers reproduce the old pydantic rules exactly: strict types (a number is not a title, `true` is not an integer), unknown fields → error, spaces collapsed in one-line texts, blank optional text → `null`, the same length limits, invisible-character check for team names, de-duplicated answer variants. Response serializers produce the same JSON as before. The URLs are the same (no trailing slash, `APPEND_SLASH = False`).

**Alternatives.** `ModelViewSet` + routers (they would add `/quizzes/` with a slash, PUT for full updates and nested routes the frontend does not use); keeping pydantic for REST validation.

**Why.** The frontend must not change (parity). ViewSets shine when the API is plain CRUD; here half of the endpoints are actions (reorder, rotate a token, join). Validation lives in serializers, the work in `services.py`, the views stay thin — the same layering as before.

## D-30 · One exception handler for the old error shape

**Chosen.** `common.errors.exception_handler` turns every DRF error into `{"error": {"code", "message"}}`; validation errors become **422** `validation_error` with `fields` (DRF would answer 400 with its own shape); a broken JSON body is a 422 too; 401 carries `WWW-Authenticate: Bearer`; unknown URLs answer JSON 404 (`handler404`). Ids in URLs are captured as text and checked in the view, so `/quizzes/abc` is a 422 naming `quiz_id` (like FastAPI), not a bare 404. Field messages use pydantic's wording where tests or users could see them.

**Why.** The frontend reads `error.code` everywhere; one shape is easier for every client.

## D-31 · Host JWT via simplejwt, with the old claims

**Chosen.** `HostAccessToken(AccessToken)` with `token_type = "host"`; settings `USER_ID_CLAIM = "sub"`, `TOKEN_TYPE_CLAIM = "type"`, HS256, lifetime `JWT_EXPIRES_MINUTES`, signed with `JWT_SECRET`. No refresh tokens (the frontend never used them).

**Why.** Tokens look exactly like before, so a token issued by the FastAPI server stays valid after the switch (tested). Note: the JWT secret now comes from Django settings, i.e. it is the same for every app instance in a process (it could never differ between instances anyway).

## D-32 · Per-IP limits as DRF throttles over the old sliding windows

**Chosen.** `AuthThrottle`, `JoinThrottle`, `LookupThrottle` (DRF `BaseThrottle`) use the same `SlidingWindow` counters as before, kept in the app Runtime, with the client IP from the right end of `X-Forwarded-For`. 429 body: `rate_limited`, "try again in N s".

**Alternatives.** DRF `AnonRateThrottle` with the cache backend (Redis): limits shared by all instances.

**Why.** Same behaviour as before and per-app limits in tests. Moving the counters to Redis is still the open audit item A-11 (needed only with several instances).

## D-33 · Pagination only on request

**Chosen.** `GET /quizzes` and `GET /games` accept `?limit=N&offset=M` and then answer `{"count", "next", "previous", "results"}`; without `limit` they return the plain list as before.

**Why.** The brief asks for pagination; the frontend expects arrays. Opt-in pagination gives both.

## D-34 · Synchronous views

**Chosen.** DRF views are ordinary (sync) functions; Django runs them in a thread pool under ASGI. The team-join view notifies the live game with `async_to_sync(hub.notify_team_joined)` after the commit.

**Alternatives.** Async views (DRF has no native async support; adrf is an extra library), `sync_to_async` around ORM calls.

**Why.** The ORM is synchronous; REST traffic is small (editing quizzes, joining). The hot path — answers during a game — goes over WebSocket, not REST.

## D-35 · Channels consumer + the same GameHub

**Chosen.** `realtime/consumers.py` `GameConsumer` replaces the FastAPI WebSocket endpoint and does the same checks in the same order (Origin → handshakes per IP → token → connection limit → snapshot). Behind it the `GameHub` from the FastAPI version is kept almost line by line: per-game lock, `engine.apply`, Postgres first, then the state store, then publish; the question timer runs in the server process with a Redis claim. Only its database access changed (Django ORM in worker threads, `realtime/db.py`). WebSocket messages are still validated with the same pydantic models (`realtime/protocol.py`), so error texts are identical.

**Alternatives.** Put the game logic into the consumer (the usual Channels tutorial shape); DRF serializers for WebSocket messages.

**Why.** The hub is already tested against hundreds of cases (restarts, two instances, races); rewriting it would mean re-finding those bugs. The consumer is the thin "transport" part, which is exactly what Channels is for.

**Delivery.** One Channels group per game (`<prefix>.game.<id>`). The hub sends one `game.batch` event per state change; each consumer forwards only the messages for its role and team and skips versions already contained in its snapshot. The consumer joins the group *before* asking for the snapshot, so nothing between the two is lost.

**Found while porting.** Starlette's test client cancels the app task right after sending `websocket.disconnect`; Channels' default disconnect awaited `group_discard` first, so the hub never heard that the socket was gone and the next connection of that team got 4409. The consumer now frees its slot synchronously first, and also in a `finally` around the whole consumer (a cancelled task on server shutdown behaves the same way).

## D-36 · channels-redis pub/sub layer, one layer per app instance

**Chosen.** `RedisPubSubChannelLayer` with prefix `<REDIS_PREFIX>:asgi` when `STATE_STORE=redis`, `InMemoryChannelLayer` otherwise. Each `create_app()` registers its own layer under its own alias, and its consumers use it.

**Alternatives.** `channels_redis.core.RedisChannelLayer` (the default in the docs).

**Why.** The core layer keeps group membership in Redis keys. The test "Redis loses all its data mid-question" (Render's free Key Value restarts without persistence) failed with it: sockets stayed open but stopped receiving events, because their group memberships were gone. The pub/sub layer, like the old psubscribe broadcaster, keeps no state in Redis keys, so the same test passes. Per-app layers let one test run two "server instances" in one process.

## D-37 · Tests: the old WebSocket suite on Starlette's TestClient + Channels' communicator

**Chosen.** All 113 WebSocket scenario tests of the FastAPI version run unchanged against the Django app through Starlette's `TestClient` (it speaks plain ASGI), in both memory and Redis mode. New tests in `tests/ws/test_channels_communicator.py` use `channels.testing.WebsocketCommunicator`. `QuizApp.state` exposes `hub`, `redis`, `settings` like the FastAPI app did, so the tests did not need rewriting.

**Why.** The same tests passing on both backends is the strongest proof of parity; rewriting them for the communicator would have tested the new code with new (possibly wrong) expectations.

**Checked live.** The audit's 15 protocol probes (`/tmp/audit/probe.py`) against two uvicorn processes of the Django app sharing Redis: 15/15, including killing one server mid-question (the team reconnects to the other one and the timer still closes the question).

## D-38 · Two instances behind nginx, round-robin, no sticky sessions

**Chosen.** Compose profile `scaling`: `web1`, `web2` (Redis mode) and `nginx` (`deploy/nginx/scaling.conf`) with WebSocket upgrade headers, `X-Forwarded-For` appended by nginx (`TRUSTED_PROXY_HOPS=1`). Each instance names itself in the `X-Quiz-Instance` response header (`INSTANCE_NAME`). `scripts/prove_scaling.py` puts the projector and a team on different instances and shows the answer count arriving across Redis.

**Alternatives.** `ip_hash` / sticky cookies.

**Why.** The players of one game are on different instances anyway, and after a crash clients move to another instance; shared state handles both. See `docs/SCALING.md`.

## D-39 · Per-IP limits shared through Redis (audit A-11), failing open

**Chosen.** With `STATE_STORE=redis` the REST and WebSocket-handshake limits use `RedisSlidingWindow`: a sorted set per key, one Lua script (atomic, Redis server clock). If Redis does not answer, the request is allowed and a warning is logged. The connection-count limit per team stays per instance (a socket lives in one process).

**Why.** Through nginx, 12 failed logins in a row got no 429: each instance counted its own 10. A shared window fixes that. Failing open keeps a Redis blip from locking a whole bar out; the limits are a brake on abuse, not the only line of defence (passwords are bcrypt, tokens are 256-bit).

## D-40 · REST types generated from the OpenAPI schema

**Chosen.** The backend writes `docs/openapi.yaml` (drf-spectacular, `COMPONENT_SPLIT_REQUEST`, response serializers read-only so every response field is required); `npm run api:types` turns it into `frontend/src/api/generated.ts` (openapi-typescript, run through `npx` because it still needs TypeScript 5 while the project uses 7); `src/api/types.ts` only gives the generated types their old names. A backend test fails when the committed schema is stale; the frontend CI regenerates the types and fails on any difference. WebSocket types stay hand-written in `src/realtime/protocol.ts` (OpenAPI does not describe WebSocket messages).

**Alternatives.** Keep hand-written REST types (drift is found only at run time); orval / openapi-generator (heavier clients we do not need: `api/http.ts` already is a small typed client).

**Found.** The first generated types marked optional request fields as required (`--default-non-nullable` is on by default in openapi-typescript 7) — the typecheck caught it in `HostHomePage`; the script now passes `--default-non-nullable false`.

## D-41 · Redux Toolkit for the live game state, one store per open game

**Chosen.** `src/game/gameSlice.ts`: `createSlice` with three actions (`serverMessage`, `connectionChanged`, `errorDismissed`) and a selector; the reducers call the existing pure functions in `gameReducer.ts`. `GameProvider` creates a store per mounted game (`useState(makeGameStore)`) and wraps it in react-redux's `Provider`; components still use `useGame()`, so no page changed.

**Alternatives.** One global store for the whole app (quiz editor, auth, game): the game state would outlive the game page and need manual resets.

**Why.** The brief asks for Redux Toolkit. The state was already a pure reducer, so the move was small and safe; one store per game keeps "leaving the page = forgetting the game" exactly as before. The TypeScript side was already `strict` with `noUncheckedIndexedAccess` and no `any`.

**Checked.** All 186 vitest tests plus new store tests; the full UI game of `/tmp/e2e/run.py` (host + projector + phone in Chromium, five bot teams, offline queue, two questions, podium) against the Django backend in Redis mode: finished without errors, server log clean.

## D-42 · Celery with Redis as the broker; tasks keep their results in Postgres

**Chosen.** `config/celery.py`, settings `CELERY_*` from Django settings. Broker = the same Redis as the game state (`CELERY_BROKER_URL` empty → `REDIS_URL`). No result backend: a task writes what it produced (a `GameReport` row) and returns only a short status. `acks_late` + prefetch 1, a soft time limit of 90 s and a hard one of 120 s, own queue `quiz`. Database errors (`OperationalError`) are retried with exponential backoff (2, 4, 8 … ≤ 60 s, jitter, at most 5 retries). Tests run tasks eagerly (`CELERY_TASK_ALWAYS_EAGER`).

**Alternatives.** RabbitMQ (one more server for two small tasks); Django-Q / Dramatiq / RQ (the brief asks for Celery); a result backend in Redis (nobody waits for results).

**Why.** Redis is already there. `acks_late` means a task whose worker dies is delivered again — safe because both tasks are idempotent (D-43).

## D-43 · Report after the game: CSV, built by a task, downloadable by the host

**Chosen.** When the game reaches `finished`, the persistence code queues `build_game_report` **after the transaction commits** (`transaction.on_commit`), so the worker never reads a half-written game. A broker outage is logged and does not affect the game. The task does `update_or_create` on `game_reports` (unique `game + format`), so running it twice changes nothing. `GET /games/{id}/report.csv` (owner only; `409 game_not_finished` before the end) returns the stored report or, if no worker has built it, builds it right in the request — the download works without Celery too. The CSV: place, team, score, the answer and points for every question, then the questions with correct answers; UTF-8 with a BOM so Excel shows Cyrillic. The host page shows a "Download results (CSV)" button after the final.

**Alternatives.** PDF as well. Not done: WeasyPrint (used for the learning PDF) needs Pango/Cairo system packages in the server image, and a results table is more useful as CSV (opens in Excel and Google Sheets, can be sorted). It can be added as one more `format` value later.

**Found.** A real worker failed on a quiz without questions (`A game needs at least one question` in the engine). Such a game can't be started, but a quiz can be emptied afterwards; the report now lists just the teams then. A test covers it.

## D-44 · Hourly cleanup of stale games (Celery beat)

**Chosen.** `finish_stale_games`: a lobby older than `STALE_LOBBY_HOURS` (12) or a started game with no question and no answer for `STALE_GAME_HOURS` (6) becomes `finished`. The update is conditional on `state_version` and raises it, so a server still holding the old live state can't overwrite the result (the same fencing as the hub writes, D-35). The live state key in Redis is deleted. A started game gets its report. One `beat` service only (compose has exactly one).

**Alternatives.** A cron job calling a management command (the brief asks for beat); Redis key TTLs alone (Postgres would still say `in_progress` forever).

**Why.** Abandoned games kept their Redis state and showed as running in the host's list. No media tasks: the project has no media (FEATURE_INVENTORY section 8).

## D-45 · E2E on @playwright/test in TypeScript, against the real stack

**Chosen.** `frontend/e2e/*.spec.ts`, `frontend/playwright.config.ts` (`npm run e2e`). The tests use real roles: the host on a desktop viewport, teams on a phone (`devices['Pixel 7']`), the room screen; Django + Celery worker + Postgres + Redis + Vite. A quiz and a game are created through REST; one host account per run (the sign-in limit is 10 per minute per IP — the first version registered a host per test and hit it). CI (`.github/workflows/e2e.yml`) uploads the HTML report, screenshots, videos and traces only when a test fails. `@playwright/test` is pinned to 1.63.0, the version whose Chromium build is installed.

**Covered.** A full game with three phones and the projector to the final + CSV download; the correct answer never reaches the projector or a wrong team before the reveal — checked in the DOM *and* in every WebSocket frame those pages received; sign-in through the form; the screen without a token; a phone that goes offline (the answer waits in the queue and goes out when the network is back), then reloads (same team, same answer, not a second team); a late answer sent by a script with the team's own token is refused by the server (`question_closed`).

**Alternatives.** Python Playwright (the earlier ad-hoc scripts): the frontend is TypeScript, and the tests share its language and types; Cypress (one browser tab at a time, a poor fit for host + phones + screen in one test).

## D-46 · A silently dead WebSocket is noticed (pong timeout, offline event)

**Found by the E2E test.** With the network off, the phone never showed "No connection": Chrome kept the socket "open", and so does a phone whose Wi-Fi drops without closing TCP. The answer would sit in a dead socket.

**Chosen.** `GameSocket`: after every ping a 5 s timer; no pong → the socket is given up as if it closed with 1006, and the normal reconnect (backoff, snapshot) starts. The browser's `offline` event drops it at once, `online` reconnects at once without waiting for the backoff. Unit tests with fake timers.

**Alternatives.** Only the `offline` event (misses a dead Wi-Fi that the OS still thinks is up); a shorter ping interval alone (still never notices a missing pong).

## D-47 · A bounded Postgres pool per process (found by the load test)

**Found by Locust.** 150 teams joining at once got `500`: Postgres `too many clients`. Under ASGI, Django runs every request in its own thread, and `CONN_MAX_AGE=60` kept one connection per thread; two instances quickly used all 100 slots.

**Chosen.** psycopg's pool, built into Django 5.1+: `DB_POOL_SIZE` (default 10) connections per process at most, `CONN_MAX_AGE=0`; under a spike a request waits up to 10 s for a free connection instead of failing. Rule in `.env.example`: (instances × `DB_POOL_SIZE`) + workers < Postgres `max_connections`. Tests run without the pool (pytest-django creates and drops its own database).

**Alternatives.** PgBouncer in front of Postgres (one more service; still a good idea for many instances); `CONN_MAX_AGE=0` alone (a new connection per request: no exhaustion, but no upper bound and slower).

## D-48 · Locust load test: real games, answers 2 s before the deadline

**Chosen.** `loadtest/locustfile.py`. Every Locust user is a team in a real game (one game per 50 teams — the server's limit); a host greenlet per game starts it, opens the review, accepts the group, reveals and moves on. Each team sends its answer `--before` (2) seconds before the deadline **on the server clock** (from `ends_at` and `server_now` in `question_started`), so all answers arrive in one burst. Measured as Locust "requests": `submit -> accepted`, `question_started fan-out` (host sends → team receives), `timer close lag`. 1 vs 2 instances are compared through the same nginx (port 8081 → one instance, 8080 → two), so the extra hop is the same in both. Results and their limits: `docs/LOAD_TEST.md`.

**Alternatives.** The existing asyncio script (kept at first, removed on 25.12.2026 once Locust covered all it measured); k6 (JavaScript, its WebSocket API does not fit a host driving a game well).

## D-49 · A join gives its DB connection back before waiting for the hub

**Found by Locust** right after D-47: with the pool, even 30 teams joining at once sometimes got `500` — `couldn't get a connection after 10.00 sec`. `POST /join/{code}` is a sync view: it committed the team, then waited (`async_to_sync`) for the hub to add the team to the live game — still holding its pooled connection. The hub saves that change with a connection of its own. Ten joins at once held all ten connections and waited for each other until the pool timeout: a deadlock.

**Chosen.** The view closes its connection (back to the pool) before calling the hub; everything it needs afterwards is already in memory. A regression test checks that the connection is closed at the moment the hub is called (and fails without the fix).

**Alternatives.** A bigger pool (only moves the threshold); notifying the hub in the background without waiting (the response could then reach the phone before the host's lobby shows the team, and errors would be lost).

## D-50 · Logs: JSON lines with request_id and game_code from context variables

**Chosen.** `common/observability.py`. `RequestIdMiddleware` gives each request an id: it takes nginx's `$request_id` or `X-Request-ID` if harmless (8–64 of `[A-Za-z0-9._-]`), otherwise generates a new one, and returns it in the response. It notes `game_code` from the URL and writes its own access line (`quiz.access`; uvicorn's access logger is lowered to WARNING because it logs outside the request and has no id). The WebSocket consumer sets `game_code` at the start of `connect`. A logging filter copies both into every record; `JsonFormatter` writes them with the time, level, logger and instance and masks tokens. `LOG_FORMAT=text` keeps dev readable.

**Alternatives.** structlog (another way of writing every log call); django-guid / django-request-id (one feature each, and neither knows game codes).

## D-51 · Sentry only with SENTRY_DSN; sentry-sdk 2.x

**Chosen.** `init_sentry` does nothing — not even the import — without a DSN. With one: `send_default_pii=False` and a `before_send` that masks tokens in URLs. Pinned to sentry-sdk 2.78: in 3.x `send_default_pii` was replaced by a different data-collection option, and I'd rather keep the documented, well-known switch than guess the new semantics.

## D-52 · /metrics (prometheus_client) and /ready

**Chosen.** Counters and histograms update where things happen (`ANSWERS`, `WS_COMMAND_SECONDS` in the consumer, `HTTP_SECONDS` in a middleware labelled by route name). Gauges are computed at scrape time (`LiveCollector`): sockets and rooms from the hub, unfinished games from Postgres, Celery queue length from Redis (`LLEN`). Each source fails on its own, so a down Redis does not break the whole page. A separate registry (not the global one) keeps tests independent. `/metrics` is open unless `METRICS_TOKEN` is set; nginx returns 404 for it from outside. `/ready` checks Postgres (and Redis in Redis mode) and answers 503 if not ready; `/health` stays a database-free liveness check.

**Alternatives.** django-prometheus (instruments every DB query and cache call: many series, few of them useful here, and it knows nothing about games); one metrics process for all instances (Prometheus already adds instances up).

## D-53 · Production on one VPS: docker-compose.prod.yml, nginx with Let's Encrypt, scripts

**Chosen.**
- Backend image: multi-stage (a virtualenv built in `builder`, copied into a slim runtime), user `app` (uid 10001, no shell), admin static collected at build time, `HEALTHCHECK /health`.
- nginx image: builds the frontend (`API_URL` build arg), serves it as an SPA and proxies the API to the `web` replicas (2, round-robin through Docker DNS) with WebSockets; gzip, HSTS/CSP/nosniff/frame/referrer headers, TLS 1.2+, `/metrics` hidden, `X-Request-ID` passed on.
- One certificate for both domains through the webroot challenge; the `certbot` service renews it, nginx reloads every 6 h.
- Only nginx publishes ports; Redis has AOF and a memory limit; every container's logs rotate.
- `deploy/setup_server.sh`: Ubuntu updates and unattended upgrades, user `quiz`, SSH keys only (and only if a key is present, checked with `sshd -t`), ufw 22/80/443, Docker from Docker's repository, fail2ban.
- `deploy/init_letsencrypt.sh`: the first certificate (throw-away self-signed → nginx → real).
- `deploy/deploy.sh`: commit-tagged images, `pg_dump` backup, migrations once before the new version, `collectstatic`, `up`, nginx reload, wait for `/ready` through nginx, roll back to the previous commit on failure.

**Checked here.** shellcheck clean. The rendered nginx template ran on a local nginx 1.24 (`http2 on` and IPv6 `listen` removed, as this nginx/sandbox lacks them) with a self-signed certificate in front of a real Django instance (prod settings, JSON logs) and the built frontend:
- redirect to HTTPS, the ACME path;
- SPA routes and all security headers;
- gzip and immutable caching of assets;
- `/ready` 200 with `X-Request-ID`, `/metrics` 404, admin static 200, TLS 1.1 refused;
- WSS through nginx: a snapshot arrives; another Origin is closed with 4403; tokens are masked in the log.

**Not checked here (no Docker in this environment).** The image builds, `docker compose config` and `nginx -t` in the real nginx 1.27 image — the new CI workflow `ops.yml` does exactly these. A real VPS, DNS and Let's Encrypt — the user's part (docs/DEPLOY_VPS.md).

**Alternatives.** Kubernetes / Swarm (far more than one server needs); Caddy instead of nginx + certbot (automatic HTTPS, fewer moving parts — but the brief names nginx and certbot); Render as before (still works: `start.sh` keeps `RUN_MIGRATIONS`, and `/ready` is a better health check path there).

## D-54 · FastAPI code removed, `backend_dj` renamed to `backend`

**Chosen.** After every item of `docs/FEATURE_INVENTORY.md` was linked to the tests that prove it on Django (`backend/tests/test_inventory.py` fails if a linked test disappears), the FastAPI backend and its CI workflow were deleted; the code stays in the tag `fastapi-final`. `backend_dj` became `backend`, so paths look as before (`backend/Dockerfile`, Render's Root Directory `backend` keeps working). `docker-compose.yml` now starts Django + Celery by default. The old learning notes stay as history, with a pointer to the new guide. Older DECISIONS and PR notes keep the name `backend_dj`: they describe the past.

**Parity — where it is partial.** Routes `/`, `/host/register`, `/host` and the quiz editor have no automated browser test (checked by hand in stage 6); the lion's poses are checked only visually; the old asyncio load script sat next to Locust (removed later); the GitHub workflows have not run on GitHub yet.

## Audit after the migration (docs/AUDIT_REPORT.md)

## D-55 · A contract check instead of trusting the inventory

**Chosen.** `scripts/contract_check.py` runs one scenario of 256 steps (REST incl. errors and validation, ten WebSocket close codes, a full game with protocol errors, a late team, a second host tab) against two servers and diffs the normalized recordings. The old version runs from the `fastapi-final` tag in a git worktree. It found behaviour the hand-written inventory did not list (message language, auth schemes, doc URLs); each difference is now an inventory row with a status.

**Alternatives.** Only reading code side by side (misses what a framework does on its own, like DRF's `Allow` header or Django translating messages); recording traffic from the old version and replaying it (needs stable ids and times; the normalizing diff is simpler).

## D-56 · The API answers in English, the admin in Ukrainian

**Chosen.** `LANGUAGE_CODE` stays `uk` for the Django admin (the hosts' quiz editor). A middleware switches every non-admin request to English, as the FastAPI version answered. The frontend shows its own UA/EN text by error code; the API message is for developers and logs.

**Alternatives.** `LANGUAGE_CODE="en"` everywhere (the admin in English for Ukrainian hosts); `LocaleMiddleware` by `Accept-Language` (the API would answer in the browser's language: mixed again, and harder to grep logs).

## D-57 · Production refuses incomplete settings; HTTPS in Django too

**Chosen.** With `APP_ENV=prod` the app does not start unless `ALLOWED_HOSTS`, `DATABASE_URL`, `FRONTEND_ORIGIN` (and `REDIS_URL` in Redis mode) are set explicitly. Django sets HSTS and redirects HTTP to HTTPS (health checks and `/metrics` exempt), so a deployment without our nginx (Render) is covered; `manage.py check --deploy` passes in a test. The HSTS preload list stays the domain owner's decision (`HSTS_PRELOAD`).

**Alternatives.** Relying on the proxy for HTTPS (true for our nginx, not guaranteed elsewhere); warnings instead of refusing (they scroll past in deploy logs).

## D-58 · Admin sign-in shares the API sign-in limit; /metrics only for the private network

**Chosen.** Posts to the admin login count in the same per-IP window as `/auth/login`, shared through Redis; the admin path is configurable (`ADMIN_URL`). Without `METRICS_TOKEN`, `/metrics` answers only requests that reach the instance directly from loopback or a private range (RFC 1918, IPv6 ULA) — never through a proxy (`X-Forwarded-For`) or from a public address.

**Alternatives.** django-axes (locks accounts: an attacker could lock a host out before a quiz night); 2FA for the admin (the right next step for a bigger team, heavy for this one); always requiring a token for metrics (one more secret even for local Prometheus).

## D-59 · Surviving a store outage: join anyway, heal on connect

**Chosen.** If the hub cannot be told about a new team (Redis down), the join still answers 201 with the token and logs a warning. When a team connects and is missing from the live state, the hub drops that state and rebuilds it from Postgres, which has every team and answer.

**Alternatives.** Rolling back the team when the hub cannot be told (the phone would retry into the same outage, and Postgres was fine); writing the join through the hub (the join would depend on Redis even for a game nobody has opened yet).

## D-60 · CSV cells that look like formulas are neutralized

**Chosen.** A text cell starting with `= + - @`, a tab or a carriage return gets a leading apostrophe (OWASP's recommendation for CSV injection). Answers like `-5` therefore show as `'-5` in a plain text editor; spreadsheets show them as text.

**Alternatives.** Dropping such characters (changes what players wrote); exporting `.xlsx` (no formulas from strings, but one more dependency and no plain-text file).

## D-61 · Review verdicts send only the groups they touched (N-02)

**Chosen.** After `host:judge` the host gets `review_groups_updated` with the changed groups, not a full `review_ready`. The client merges them by id; a reconnect still gets the full list in the snapshot. Measured with 50 teams and 28 groups: 6 211 → 291 bytes per verdict, 173 908 → 8 155 bytes for judging every group (`scripts/measure_review_size.py`).

**Alternatives.** JSON Patch (generic, but harder to read and to test); keeping the full list (simple, but grows with teams × verdicts on the slowest link, the host's phone).

## D-62 · Sessions in httpOnly cookies, one site for the app and the API (S-08)

**Chosen.** Access and refresh tokens live in `httpOnly` cookies (`Secure` in production, `SameSite=Lax`); page scripts cannot read them, so an XSS cannot steal a session. Writes authenticated by the cookie need `X-CSRF-Token` equal to the readable `qn_csrf` cookie (double submit). The API also answers under `/api`, so the app and the API share one site: cookies stay first-party. Bearer headers still work for programs (no CSRF needed: browsers never send them by themselves).

**Alternatives.** Tokens in localStorage (readable by any script on the page, what S-08 was about); a cookie on another site (vercel.app and onrender.com are different sites: Safari and Firefox block or partition such cookies).

## D-63 · Access token 15 minutes, refresh token 14 days with rotation (S-07)

**Chosen.** simplejwt with the blacklist app: a used refresh token is blacklisted and a new pair is issued; replaying the old one is refused; logout blacklists it. The client refreshes silently once on a 401 (one shared request for all callers). Tokens carry a `jti`, so tokens issued by the FastAPI version are not accepted: **after the switch every host signs in once more** (their passwords are unchanged).

**Alternatives.** One long token (cannot be revoked); server-side sessions (one more store to scale; JWT already verified everywhere).

## D-64 · Django's password validators on sign-up (S-10)

**Chosen.** Similar to the email or name, shorter than 8, too common, only digits → 422 with a code per rule (`password_too_common` …). The API text stays English (D-56); the app shows its own Ukrainian/English text by code. Existing passwords are not re-checked.

**Alternatives.** A strength meter only in the browser (bypassed by any client); zxcvbn on the server (a heavier dependency for little gain at this size).

## D-65 · The host's WebSocket uses a one-time ticket; teams keep their tokens

**Chosen.** `POST /auth/ws-ticket {game_code}` returns a random ticket valid 30 s, for one game, used once (Redis `GETDEL`); the socket URL carries `?ticket=`, never the JWT (URLs end up in logs and history). Teams and room screens keep their per-game tokens: they are not accounts, unlock one game only, can be re-issued by the host, and a phone that reloads must rejoin without signing in. They stay in localStorage, now validated by zod on read (U-03).

**Alternatives.** The JWT in the URL (logged by proxies); cookies for teams (a phone in a bar may block third-party storage, and one browser could not play two teams for testing).

## D-66 · An answer counts by when it arrived, not when its turn came (load finding)

**Chosen.** The consumer stamps `received_at` when a message arrives; the engine accepts it if it arrived before the deadline, even when the game lock (shared by all teams) is reached after it. A cross-instance in-flight counter in Redis makes `open_review` wait (up to 5 s) for answers already received. Before: at 300 teams on one instance 576 of 900 answers were accepted (median of 3 runs, 530–598), and every one of the 1 117 refused answers across the runs had arrived before the deadline; after: 900 of 900 in every run (`docs/LOAD_TEST.md`). The column `question_closed_at` is new; rows imported from the FastAPI version keep NULL there, which keeps the old rule: an answer to a closed question is refused.

**Alternatives.** A bigger grace period (still loses answers under more load, and lets truly late ones in); one lock per team (the deadline and review still need a game-wide order).

## D-67 · Storage outages fail in about 3 seconds with a clear code (R-02)

**Chosen.** `DB_TIMEOUT_SECONDS` and `REDIS_TIMEOUT_SECONDS` (3 s by default) bound connecting, waiting for a pooled connection and socket reads. The API answers 503 `service_unavailable` with `Retry-After: 3`; the WebSocket sends `error service_unavailable`. Measured: a stopped Postgres 10.0 s `internal_error` → 3.0 s; a paused Redis 5.0 s → 3.0 s.

**Alternatives.** Library defaults (10 s and more, then a generic 500); a circuit breaker (more state for an app that runs one or two instances).

## D-68 · The Django server serves the built app; one Render service instead of Render + Vercel

**Chosen.** The root `Dockerfile` builds the frontend and the backend into one image; `common/spa.py` serves the app with the security headers `vercel.json` used to set (assets immutable, `index.html` no-cache). On Render, `ALLOWED_HOSTS` and `FRONTEND_ORIGIN` default to `RENDER_EXTERNAL_HOSTNAME`. The old Vercel project is told not to build from Git (`git.deploymentEnabled: false`) so a rollback finds it unchanged.

**Alternatives.** Keep Vercel and proxy `/api` through Vercel rewrites (WebSockets are not proxied there, so the host and the teams would still need another site); a custom domain for both (possible later; one more thing to buy and set up now).

## D-69 · The switch-over: a new database and an import, rehearsed (option b)

**Chosen.** A new Postgres, the Django migrations, then `import_legacy` (D-28) copies every row from the old database, which is only read. `--dry-run` imports, checks every table against the source and rolls back; `scripts/rehearse_import.py` repeats the whole switch on a copy (restore → migrate → dry run → import → `migrate --check`). The old services keep running, with auto-deploy off, until the new ones passed a smoke game: a rollback is sending people back to the old address. Full steps: `docs/DEPLOY_CHECKLIST.md`.

**Alternatives.** (a) migrating the old database in place (no clean rollback); (c) a new empty database (hosts lose their quizzes).

## D-70 · Production variables are checked before the database is touched

**Chosen.** `start.sh` runs `python -m common.env_check` before migrating: every problem is listed by name (never a value) and the start fails, so Render keeps the running version. `scripts/check_env.py --blueprint render.yaml` checks the Blueprint in CI: every needed variable declared, no typos, no literal secrets, `/ready`, migrations, `noeviction`. Settings errors no longer append their input (`hide_input_in_errors`): pydantic used to print the tail of the settings, part of a secret, into the logs.

**Alternatives.** Rely on the settings failing inside Django (one problem per deploy, after migrations started, and with part of the input in the message).

## D-71 · Without a worker the web process does the background work (BACKGROUND_TASKS=inline)

**Chosen.** Render's free plan has no background worker. With `BACKGROUND_TASKS=inline` the report is built in the web process right after the transaction that finished the game commits (a failure is logged; the download still builds it on demand), and the clean-up of stale games runs in an asyncio loop inside the web process every `CLEANUP_INTERVAL_SECONDS`. With several instances only one runs each interval: a Redis `SET NX EX` lock that frees shortly before the next one. `render.yaml` uses inline; the worker block is commented with how to turn it on, and a test uncomments it and checks the result. `celery` (the default) is unchanged.

**Alternatives.** A paid worker (≈ the price of a small instance, for one hourly job and a CSV per game); Render cron jobs (also no free plan, and a separate service to keep in sync); no clean-up (abandoned lobbies stay "in progress" forever).

**Switch-over on free plans.** One free Postgres and one free Key Value per workspace: plan A deletes the old ones after the backup and imports from the dump (`predeploy.ps1 -Import -Dump`), with rollback by restoring the dump into a new database (`predeploy.ps1 -Restore`); plan B keeps the old database and imports from it directly. `docs/DEPLOY_CHECKLIST.md`.

## D-72 · Indexes follow measured plans; the clean-up reads one index entry per open game

**Chosen.** `manage.py bench_seed` (715 200 answers) and `manage.py explain_queries` show the real plans of the app's key querysets. Two changes came out of them, each with a test that reads the plan (`tests/test_query_plans.py`):
- `ix_answers_game_submitted (game_id, submitted_at DESC)` + the clean-up's last activity as a correlated subquery instead of `JOIN … MAX`: 100.5 → 0.16 ms (median of 7); it no longer reads every answer ever given.
- `ix_games_host_created (host_id, created_at DESC, id DESC)` replaces the plain `host_id` index: the host's game list is read in order, no sort (0.245 → 0.040 ms for 300 games).

The leaderboard also exists in raw SQL (`games/sql.py`, a CTE and window functions) as a teaching example and for reports; a test checks it matches the engine row for row. `docs/SQL_GUIDE.md`.

**Alternatives.** Storing `last_activity` on the game (one more column to keep right on every answer); a partial index on open games only (the existing `uq_games_active_code` already serves that filter).

## D-73 · Observability is opt-in: Sentry by DSN, Prometheus and Grafana by compose profile

**Chosen.**
- Sentry on both sides, each only with its own DSN (`SENTRY_DSN`, `SENTRY_FRONTEND_DSN`). Events are scrubbed before they leave: no bodies, cookies, user, local variables; a header allowlist; tokens and tickets masked. Local variables are off because a test showed the default scrubber, which works by variable name, let a `query` string with `ticket=` through.
- The browser learns its DSN from a `<meta>` the server writes into `index.html` at serve time, not from a build variable: one image serves any environment, and without the tag `@sentry/react` is never downloaded (a separate chunk behind `import()`).
- `quiz_ready{check}`: the `/ready` checks as a gauge, so "instance not ready" is an alert rule without a blackbox exporter.
- Compose profile `observability`: Prometheus (DNS discovery of `api`, `web1`, `web2`), five alert rules with `promtool` unit tests, Grafana with a provisioned datasource and dashboard. Ports bound to 127.0.0.1; the scrape token comes from `.env` at start.

**Alternatives.** Sentry's performance tracing and logs (not needed yet; logs can carry user text). OpenTelemetry + a collector (more moving parts than one app needs). Alertmanager (no channel to send to yet). Grafana Cloud or a hosted Prometheus (an account; see the questions in the stack report).

## D-74 · QA tooling: Page Objects, Allure, a generated Postman collection

**Chosen.**
- Playwright tests use Page Objects (`frontend/e2e/pages`): one class per screen, actions as boxed `test.step`s. Selectors live in one place; reports read as the story of a game.
- Allure for both test suites: Playwright steps, screenshots and WebSocket frames; for pytest, every API call of the test client is a step (method, path, status only, so no token reaches the artifact) and the list is attached when a test fails. Allure 3 (Node) builds the HTML in CI: no Java needed.
- The Postman collection is generated from `qa/postman/build_collection.py` and a test keeps the JSON in step with it: reviewable as code, editable in Postman too. The host signs in with cookies as in the browser; a collection script echoes `qn_csrf` into `X-CSRF-Token`. Newman runs it in the e2e workflow against the real server.
- `docs/qa/TEST_PLAN.md` and 20 test cases, each naming the test that runs it; a test checks those names exist.

**Alternatives.** Hand-written collection JSON only (hard to review in a diff); Bearer tokens in Postman (simpler, but would not test the cookie + CSRF path browsers use); Allure 2 CLI (needs Java).

## D-75 · Cloud Run is prepared, not deployed: manual workflow, WIF, Secret Manager

**Chosen.** `deploy/cloudrun` (service, migrate job, one-time `setup.sh`) and `deploy-cloudrun.yml`, run only by hand, behind a GitHub Environment. GitHub's OIDC token is exchanged through Workload Identity Federation limited to this repository's `main`; no service-account key exists. Two service accounts: the runtime one reads its five secrets and connects to Cloud SQL; the deploy one may update Cloud Run, push to one Artifact Registry repo and act as the runtime account only. Instance-based billing (`cpu-throttling: false`) because question timers and inline background work run outside requests; `minScale 0` between nights; `/ready` as the startup probe. Two app changes came with it, each test-first: platform probes by IP are answered (`common/probes.py`), and `?host=/cloudsql/...` in `DATABASE_URL` is a Unix socket.

**Alternatives.** `gcloud run deploy --source` (Cloud Build builds; less control over the image); a JSON key in GitHub Secrets (long-lived, stealable); App Runner (no WebSockets, closed to new customers since 30 April 2026); `minScale 1` always (≈ $44/month of CPU alone). `docs/CLOUD_GUIDE.md`.

## D-76 · Kubernetes manifests are plain YAML + kustomize, checked on kind in CI

**Chosen.** `k8s/base` (namespace with Pod Security "restricted", ConfigMap, web Deployment with 2 replicas and `maxUnavailable: 0`, Service, Ingress, one Celery worker with the beat and `Recreate`), the migrate Job applied before a rollout, a Secret template only, and a `kind` overlay with in-cluster Postgres/Redis. Readiness is `/ready`, liveness is `/health` (which never touches the database, so an outage takes pods out of the Service instead of restarting them all). CI builds the image, deploys to kind and plays a game through the Service.

**Alternatives.** A Helm chart (templating one app is more than it needs); migrations in an init container (every pod would race to migrate); ingress-nginx-only routing (retired in March 2026, hence a Gateway API route next to the Ingress). `docs/K8S_GUIDE.md`.

## D-77 · One-command local start: a compose profile for the app, secrets made on the user's computer

**Chosen.** `docker compose --profile web up` adds the Vite app (`node:22-alpine`, the repository's `frontend/` mounted, `node_modules` in a named volume, `npm ci` only when `package-lock.json` changes) next to the existing services; without the profile nothing changes. `scripts/make_env.py` writes `.env` from `.env.example` with fresh secrets and local http settings and never prints them; it only completes an existing `.env` and never changes its database password. `scripts/bootstrap_windows.ps1` ties tools, `.env`, compose, migrations and the host account (hidden password via `SEED_PASSWORD`) together and is safe to run again. Found on the way: the test settings took `ALLOWED_HOSTS` from the developer's `.env`, so a fresh clone with a strict value failed every API test; the test settings now accept any host.

**Alternatives.** The production image (one site on :10000) for local use (needs https-only settings turned off one by one and a rebuild for every frontend change); keeping `ALLOWED_HOSTS=*` in local `.env` (works, but teaches the wrong default and hides host problems before a deploy); a PowerShell-only `.env` generator (no unit tests in CI; Python is needed anyway for the seed).

## D-78 · Redesign "Style 3": three themes from one set of tokens, the lion on a stage

**Chosen.** The look was chosen on a design canvas: bold Unbounded headings with one italic Playfair Display word ("Що граємо *сьогодні*?"), JetBrains Mono caps for meta lines, capsule buttons (the main action is a dark capsule with a round amber icon), rounded cards with depth, the timer as a dial of ticks, and the mascot under a lamp with a beam instead of on a plain background. Three themes share the same token names in `theme.css`: **Savanna** (default; dark and warm, built from the lion's own colours), **Sand** (light) and **Night club** (dark blue and amber with neon glow). `html[data-theme]` picks the set; the glow lives in `glow-*` classes that only the club theme styles. `primary` (fills) and `primary-text` (amber as text) are separate tokens because the light theme cannot use the same amber for both and keep 4.5:1. The contrast test checks every pair in every theme. The choice is saved per device; the projector switches with **T**, like F and L. Texts became gender-neutral ("Веду гру" instead of "Я ведучий").

**Alternatives.** One theme (simpler, but the room and the lighting differ from venue to venue); themes as separate CSS files (duplicated rules, no single test of the token set); a theme stored on the server per host (the room screen and the phones are not the host's devices). The phone does not show "answered 4 of 6": the server sends that count to the host and the screen only, and the redesign does not change the protocol.
