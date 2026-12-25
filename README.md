# Quiz Night

**Real-time pub-quiz app for cafés and bars.** The host runs the game from a laptop, teams answer
from the captain's phone, and the projector shows the question, a synchronised timer and a live
leaderboard.

The core idea: **answers are grouped by similarity** (`Франко ×7`, `І. Франко ×2`, `Франка ×1`),
so the host accepts a whole group with one click instead of spending 10–15 minutes counting paper
answer sheets. Unlike Kahoot, **speed does not affect the score**, answers are **free text**, and
the host has the final say on disputed answers.

| Projector (16:9) | Team phone | Host: grouped answers |
|---|---|---|
| ![Question on the projector](docs/screenshots/06-screen-question.png) | ![Answer accepted](docs/screenshots/05-team-answered.png) | ![Grouped answers](docs/screenshots/08-host-review.png) |

| Lobby with QR | Correct answer | Podium |
|---|---|---|
| ![Lobby](docs/screenshots/03-screen-lobby.png) | ![Reveal](docs/screenshots/10-screen-reveal.png) | ![Podium](docs/screenshots/13-screen-podium.png) |

> Screenshots come from automated browser runs (host, projector and a phone against WebSocket
> bots). Design concept "Neon & Lion": a dark bar theme, an amber neon accent and a lion mascot.
> The backend moved from FastAPI to **Django + DRF + Channels + Celery** with the same protocol, so
> the interface did not change. The old version is kept in the git tag `fastapi-final`.

## Features

- **Host:**
  - sign up, and a quiz editor: rounds, free-text questions, accepted variants, time, points, explanation, ordering; also available in the Django admin;
  - a game lobby with the room code, a QR code and a projector link;
  - a control panel with timer, answer counter and **grouped review**: accept or reject a group, or single teams, with the mouse or the keyboard (Y / N / ↑↓);
  - **a CSV results table** after the final, built by a background task ([screenshot](docs/screenshots/14-host-final-csv.png)).
- **Teams (mobile-first):**
  - join by code or QR, no registration;
  - change the answer until the time is up;
  - see the result and place;
  - reconnect automatically after Wi-Fi drops, even a silent drop;
  - an answer sent while offline waits in a queue.
- **Projector:**
  - lobby with QR, question with a big countdown and "answered 9 / 12";
  - leaderboard with a reorder animation and ▲▼ place changes, then a podium;
  - Projector / TV / Hall formats (F) and synthesized sounds (M).
- **Languages and accessibility:** Ukrainian and English, switched live; WCAG 2.2 AA contrast checked by a test; targets ≥ 44 px; "reduce motion" respected.
- **Reliability:**
  - the same countdown on every device (clock offset via ping/pong);
  - games survive a server restart, a deploy or Redis losing its data;
  - several server instances share one game;
  - abandoned games are finished by an hourly task.

## Architecture

```mermaid
flowchart LR
    subgraph Clients["React 19 + TypeScript (Vite)"]
        H["/host · laptop"]
        P["/play · phone"]
        S["/screen · projector"]
    end

    N["nginx<br/>HTTPS · static · round-robin"]

    subgraph API["Django ASGI app × N (uvicorn)"]
        REST["DRF<br/>auth · quizzes · games · join · report"]
        WS["Channels consumer<br/>/ws/games/{code}"]
        HUB["GameHub<br/>lock → engine → Postgres → Redis → group"]
        ENG["Game engine<br/>pure Python, no I/O"]
    end

    PG[("PostgreSQL<br/>hosts · quizzes · teams<br/>every answer · game cursor")]
    R[("Redis<br/>live state · per-game lock<br/>channel layer · Celery broker")]
    C["Celery worker + beat<br/>CSV report · stale-game cleanup"]

    H & P & S -- "HTTPS / WSS" --> N --> REST & WS
    WS --> HUB --> ENG
    REST --> PG
    HUB --> PG
    HUB <--> R
    R --> C --> PG
```

A command such as "submit answer" follows one path:
1. The Channels consumer validates it: size, rate limit, JSON, Pydantic.
2. Then, **under a per-game lock** (in Redis when there are several instances), the hub loads the state and asks the **pure engine** whether the command is allowed.
3. The answer is committed to **PostgreSQL**.
4. The new state is saved, and the messages are sent to the game's channel-layer group.
5. Every instance passes each message only to the sockets that may see it: host, screen, all teams or one team.

### Game state machine

```mermaid
stateDiagram-v2
    [*] --> LOBBY
    LOBBY --> QUESTION_ACTIVE: host:start_game (≥1 team)
    LOBBY --> FINISHED: host:finish
    QUESTION_ACTIVE --> QUESTION_CLOSED: host:close_question / timer
    QUESTION_CLOSED --> REVIEW: host:open_review (answers grouped)
    REVIEW --> REVIEW: host:judge
    REVIEW --> ANSWER_REVEALED: host:reveal_answer (all judged)
    ANSWER_REVEALED --> LEADERBOARD: host:show_leaderboard
    ANSWER_REVEALED --> QUESTION_ACTIVE: host:next
    LEADERBOARD --> QUESTION_ACTIVE: host:next
    ANSWER_REVEALED --> FINISHED: host:next (last) / host:finish
    LEADERBOARD --> FINISHED: host:next (last) / host:finish
    FINISHED --> [*]
```

The full transition table (command × role × phase) is in `backend/games/engine/transitions.py`, and
tests check all 308 combinations.

## Key decisions

All decisions with their alternatives are in [docs/DECISIONS.md](docs/DECISIONS.md); D-19 and later cover the move to Django.

**The server is the single source of truth.**
- Clients only send intentions (`submit_answer`, `host:next`).
- The server checks each one against the state machine and the sender's role. A team token can never trigger a host command.
- An answer after the deadline is refused even if the timer task fires late. An end-to-end test sends one from a script with the team's own token.

**A pure game engine with the clock as a dependency.**
- `apply(state, command, actor, now) -> (new_state, messages)`, with no Django, database or `time.time()` inside.
- Tests use a fake clock: "1 ms before the deadline is accepted, exactly at it is refused" runs instantly.
- 559 engine tests run in about a second.
- The engine moved from FastAPI to Django **unchanged**, which made the migration safe.

**A parity contract for the migration.**
- [docs/FEATURE_INVENTORY.md](docs/FEATURE_INVENTORY.md) lists 83 behaviours of the FastAPI version: REST formats, WebSocket close codes, messages, game rules.
- Each one is linked to the tests that prove it on Django, and a test checks that every linked test exists.
- Old URLs and the database schema keep working; `manage.py import_legacy` copies the data (with `--dry-run` and a rehearsal script). Old host tokens do not: sessions moved to httpOnly cookies, so every host signs in once after the switch (D-63).

**Role-filtered snapshots.**
- Before the reveal, the correct answer never reaches teams or the projector, and the projector never sees answer texts.
- Unit tests search every snapshot for secret strings.
- The browser tests also check every WebSocket frame the projector and a wrong team received.

**Answer grouping tuned on real Ukrainian.**
- Normalization: case, every kind of apostrophe, Latin look-alikes inside Cyrillic words.
- Similarity = `max(ratio, token_set_ratio, ratio of stems)` with rapidfuzz.
- The third measure exists because the spec's own example, `Франко` / `Франка`, scored 83.3 against a threshold of 85.

**PostgreSQL can rebuild any running game.**
- With every change, the game's *cursor* (phase, question, deadline, version, groups, leaderboard, a quiz snapshot) is written in the same transaction as the answers.
- A test checks after **every** command that the game rebuilt from PostgreSQL equals the live one.
- Updates only move forward (`WHERE state_version < new`), which also fences off a second writer.

**Scaling without sticky sessions.**
- Live state, locks, rate limits and the channel layer (`RedisPubSubChannelLayer`) are in Redis, so nginx can send any request or socket to any instance.
- One question timer closes a question exactly once (a claim with a TTL).
- Proven with two real instances: a phone on instance B gets the host's events from instance A ([docs/SCALING.md](docs/SCALING.md)).

**Background work in Celery, never in the request.**
- After the final, a task builds the CSV results table once the transaction has committed. It is idempotent (`update_or_create`) and retries database errors with exponential backoff.
- If no worker is running, the download endpoint builds the table on demand.
- Celery beat finishes abandoned games every hour.

## Tech stack

| Layer | Tech |
|---|---|
| Backend | Python 3.12, Django 5.2, Django REST framework, simplejwt, drf-spectacular (OpenAPI), Django Channels + channels-redis, Celery, psycopg 3 (with pool), PostgreSQL 16, Redis 7, Pydantic (protocol), bcrypt, rapidfuzz |
| Frontend | React 19, Vite, TypeScript (strict, no `any`), Redux Toolkit, Tailwind CSS v4, React Router, REST types generated from the OpenAPI schema |
| Tests | pytest + pytest-django, Channels `WebsocketCommunicator`, vitest + Testing Library, **Playwright** (Page Object Model), **Postman/Newman**, **Allure** reports, **Locust**, axe-core |
| Ops | Docker (multi-stage, non-root), Docker Compose, nginx, Let's Encrypt (certbot), **Prometheus + Grafana** (alert rules tested with promtool), JSON logs, **Sentry** (backend and browser, optional), GitHub Actions, **Google Cloud Run** (prepared: Workload Identity Federation, Secret Manager), **Kubernetes** (manifests, kind in CI) |
| Data | PostgreSQL: indexes chosen from `EXPLAIN (ANALYZE, BUFFERS)` on a seeded 715 200-answer database, the leaderboard as SQL with a CTE and window functions ([docs/SQL_GUIDE.md](docs/SQL_GUIDE.md)) |

## Quick start (Windows, PowerShell)

From a computer with nothing installed: [docs/QUICKSTART_WINDOWS.md](docs/QUICKSTART_WINDOWS.md)
(Ukrainian, step by step). With Git, Python 3.12, Node.js 22.22+ and Docker Desktop in place, one script
does the rest: it writes `.env` with fresh secrets, starts everything in Docker, runs the migrations and
creates your host account (the password is typed hidden) with a demo quiz.

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
.\scripts\bootstrap_windows.ps1          # add -Lan to play from phones on the same Wi-Fi
```

By hand, the same thing:

```powershell
py -3.12 scripts/make_env.py               # .env with fresh secrets (never printed)
docker compose --profile web up -d --build # Postgres, Redis, API, Celery, the app on :5173
pip install httpx
python scripts/seed.py                     # demo host demo@example.com / demo-password-123
```

For development without Docker for the backend (Vite and uvicorn with reload): the guide, "Шлях 2".

| URL | What |
|---|---|
| http://localhost:5173/host | host |
| http://localhost:5173/play | teams (or scan the QR in the lobby) |
| "Open screen" button in the lobby | projector |
| http://localhost:8000/api/docs | REST API (Swagger UI) |
| http://localhost:8000/admin/ | Django admin: the quiz editor (a host sees only their own quizzes) |

Two instances behind nginx (the scaling demo): `docker compose --profile scaling up --build`, API on
http://localhost:8080.

## Tests

```powershell
docker compose up -d postgres redis
cd backend
pip install -r requirements-dev.txt
ruff check .; mypy
pytest --cov                    # 1 173 tests (5 are skipped by design: they apply to only one of the two game-state stores), coverage ≥ 95 % enforced (now ≈ 96 %)

cd ../frontend
npm run typecheck; npm run lint; npm run test:coverage; npm run build   # 286 tests, coverage floors per zone
npm run e2e                     # Playwright: needs the backend and a Celery worker running (ALLURE=1 for an Allure report)

cd ..
npx newman run qa/postman/quiz-night.postman_collection.json -e qa/postman/local.postman_environment.json   # 25 requests, 99 assertions
```

| Suite | Tests | What it covers |
|---|---|---|
| `backend/tests/engine` | 570 | every command × role × phase, the deadline at ±1 ms, timers, scoring and shared places, role filtering, normalization and grouping (Ukrainian cases), team-name rules |
| `backend/tests/ws` | 162 | WebSocket scenarios, most run on both the **memory and Redis** backends: full games, close codes, reconnects, permissions, timers, late teams, protocol errors, limits, server restart, Redis losing data, two instances, failures after a commit; the state rebuilt from PostgreSQL equals the live state after every command; Channels `WebsocketCommunicator` tests; metrics |
| `backend/tests/api` | 127 | every endpoint incl. permissions (foreign ids → 404), validation (422 with field paths), one error format, CSV report, join without a pool deadlock |
| `backend/tests/realtime` + others | 314 | Redis lock/store/limits, channel layer, codec, models and constraints, admin, migrations ≡ models, settings, Celery tasks (idempotency, retries, broker outage), logs/metrics/readiness, query plans on seeded data and the SQL leaderboard, Sentry scrubbing on captured events, OpenAPI schema is current, production, observability, Cloud Run, Kubernetes and QA files, the parity inventory |
| `frontend` (vitest) | 286 | zod schemas for every REST/WS/localStorage shape (types inferred and checked against OpenAPI), the service worker's routing, the host's game and quiz editor and the projector in every phase, reducer and Redux store, clock sync, reconnect, WebSocket client (send queue, dead-socket detection), the team's phone end to end with Testing Library, the host's review panel, screen formats and sounds, WCAG contrast, both languages |
| `frontend/e2e` (Playwright) | 11 | axe on every page and game phase (25 states, 0 violations); cookie sessions, silent refresh, WebSocket tickets, logout; offline shell of the production build; a real game with three phones and the projector to the final and the CSV download; the correct answer hidden from the projector and other teams in every WebSocket frame; a phone going offline and reloading; a late answer refused by the server; sign-in. Written with Page Objects (`e2e/pages`) |
| `qa/postman` (Newman) | 25 requests | the REST contract with a cookie session and automatic CSRF header, negative cases, refresh rotation; every response checked for time, JSON and the error shape |

CI (GitHub Actions) runs on every push and pull request: backend (ruff, mypy, migrations check, pytest
with real PostgreSQL and Redis, where Redis tests may not be skipped); frontend (typecheck, lint,
vitest, build, the generated API types are current); Playwright against the real stack, uploading
screenshots, videos and traces when a test fails, and Allure reports and Newman results on every run; Kubernetes (kubeconform, then a kind cluster and a smoke game); production files (shellcheck, PSScriptAnalyzer, `render.yaml` check, image builds, a smoke game in the image Render runs next to Postgres 18 and Redis, `nginx -t`).

### What the tests found

Test plan and 20 test cases, each pointing at the test that runs it: [docs/qa/TEST_PLAN.md](docs/qa/TEST_PLAN.md).


The browser and load tests found three real bugs, now fixed and covered:
- a phone whose Wi-Fi dropped silently kept a dead socket: there is now a pong timeout and `offline`/`online` handling;
- under ASGI every request thread kept its own Postgres connection until Postgres refused new clients: now a bounded psycopg pool;
- a join held its pooled connection while waiting for the hub, which needed one too: ten joins at once deadlocked;
- under load, answers that reached the server before the deadline were refused as late (judged when their turn for the game lock came): now judged by arrival time (D-66);
- the switch-over scripts found that a fresh `.env` copied from `.env.example` stopped Django (`COOKIE_SECURE=`), and that a settings error printed the tail of a secret into the logs;
- `EXPLAIN ANALYZE` on seeded data found the hourly clean-up reading every answer ever given (100.5 ms); a subquery and an index made it 0.16 ms;
- a Sentry test caught WebSocket tickets leaving in stack-frame variables; local variables are no longer sent;
- preparing Cloud Run and Kubernetes found that platform probes (Host = the pod's IP) got 400, and that a Cloud SQL socket in `DATABASE_URL` was ignored.

## Load test

[Locust](loadtest/locustfile.py) plays real games: every team answers **2 seconds before the
deadline by the server clock**, so all answers arrive in one burst. Measured on **one 2-vCPU VM
running everything** (nginx, the instances, PostgreSQL, Redis and Locust), so the numbers are relative:

Fixed scenario, **3 runs per configuration, median (min–max)**; details and how to
reproduce: [`docs/LOAD_TEST.md`](docs/LOAD_TEST.md).

| Teams | Instances | Answers accepted | Answer ack p95 |
|---|---|---|---|
| 30 | 1 | 90 / 90 (90–90) | 340 ms (310–370) |
| 30 | 2 | 90 / 90 (90–90) | 480 ms (430–580) |
| 150 | 1 | 450 / 450 (450–450) | 2.0 s (2.0–2.4) |
| 150 | 2 | 450 / 450 (450–450) | 1.1 s (1.1–1.5) |
| 300 | 1 | 900 / 900 (900–900) | 4.6 s (3.7–4.7) |
| 300 | 2 | 900 / 900 (900–900) | 2.2 s (2.2–2.5) |

No answer is lost any more. Before `next/01`, 1 117 answers across 18 runs were refused, and
**every one of them had reached the server before the deadline**: they waited for the game
lock and were judged by processing time. Now an answer is judged by when it arrived. What
is left at 300 teams on one instance is a slow *acknowledgement* (p95 4.6 s), not a lost answer.

**Reconnect storm** (audit run) (every team drops and reconnects at once mid-question):
150 / 150 and 300 / 300 teams got their snapshot back, p95 0.39 s (150 teams, 2 instances)
to 1.7 s (300 teams, 1 instance), with no failed reconnects.

One bar's game (30 teams) has plenty of headroom on one instance. Answers of one game are processed
one at a time by design, so the state stays consistent. A second instance pays off once several
games run at once. Details, raw numbers and how to repeat: [docs/LOAD_TEST.md](docs/LOAD_TEST.md).

## Real-time protocol

`wss://<site>/ws/games/{code}?ticket=<one-time host ticket>` | `?team_token=…` | `?screen_token=…`. Messages are
`{"type": "...", "payload": {...}}`. Every message and rule is listed in
[docs/FEATURE_INVENTORY.md](docs/FEATURE_INVENTORY.md); TypeScript types are in `frontend/src/realtime/protocol.ts`.

| Close code | Meaning |
|---|---|
| 4400 | no token / several tokens |
| 4401 | invalid or expired token |
| 4403 | a host, but not the owner of this game; or a page from another site (Origin) |
| 4404 | no game with this code |
| 4409 | this team / screen / host already has its maximum of open connections (2 / 3 / 2); temporary, the client retries |
| 4410 | live state lost for a game started before the game cursor existed (older deployments only) |
| 4429 | too many new connections from this IP in the last minute (120); temporary, the client retries |

A refused message gets `{"type": "error", "payload": {"code", "message"}}` and the connection stays
open (an answer refused by the game rules gets `answer_rejected` with a `reason` instead):

| Error code | When |
|---|---|
| `invalid_json` | the message is not JSON |
| `invalid_message` | JSON, but not `{"type", "payload"}` of the right shape |
| `unknown_type` | no such message type |
| `message_too_large` | over 8 KB |
| `rate_limited` | over 5 messages per second on this connection |
| `internal_error` | a bug or an outage on our side (details in the server log, not in the reply) |
| *game rule codes* | from the engine, e.g. `invalid_transition`, `forbidden`, `unknown_group` (all in `games/engine/errors.py`) |

REST errors have the same shape, `{"error": {"code", "message"}}`. Validation errors (422) use the
code `validation_error` and add `fields: [{"field", "message"}]` (submitted values are never echoed).

**How a host signs in** (S-07, S-08; D-62 – D-65):

```mermaid
sequenceDiagram
    participant B as Browser (app)
    participant S as Server (/api, /ws on the same site)
    B->>S: POST /api/auth/login
    S-->>B: {host} + cookies: qn_access (httpOnly, 15 min), qn_refresh (httpOnly, 14 days, /api/auth/), qn_csrf (readable)
    B->>S: POST /api/quizzes + X-CSRF-Token (= qn_csrf)
    S-->>B: 401 (access expired)
    B->>S: POST /api/auth/refresh (one request for all waiting calls)
    S-->>B: new pair; the old refresh token is blacklisted
    B->>S: POST /api/auth/ws-ticket {game_code}
    S-->>B: {ticket} (30 s, one game, one use)
    B->>S: WSS /ws/games/K7MP4Q?ticket=…
```

- Page scripts never see a host token: an XSS cannot steal the session. Writes need the CSRF header; programs can still send `Authorization: Bearer`.
- Teams and room screens keep per-game tokens in localStorage (validated with zod on read): they are not accounts, open one game only and must survive a phone reload (D-65).
- Every server response is checked with zod at the edge (REST, WebSocket, localStorage); an unexpected shape becomes a clear error, not a crash later (U-03).

**Security notes:**
- Passwords: bcrypt (≤ 72 bytes enforced). Team and screen tokens are 32 random bytes, and only their SHA-256 is stored.
- A host only ever sees their own data: foreign ids answer 404, never 403. The same holds in the admin.
- Tokens and the host's one-time tickets in WebSocket URLs are masked in every log line (`token=***`, `ticket=***`) and in Sentry events. The projector link keeps its token in the URL fragment (`#t=…`).
- Limits:
  - 5 messages/s per connection, 8 KB per message, 200-character answers, 50 teams per game;
  - per-IP limits on login, joining and new WebSockets, shared between instances through Redis;
  - the client IP is read from the right end of `X-Forwarded-For`, so a forged header does not help.
- Team names cannot be invisible or look alike: zero-width and text-direction characters are refused, and «Котики» = «Kотики».

## Deployment and operations

- **Simplest:** one Render Blueprint ([`render.yaml`](render.yaml)): the app, the API and WebSockets in one web service with Key Value and Postgres; without a paid worker the web service builds the reports and cleans up itself (`BACKGROUND_TASKS=inline`, D-71) — [docs/deploy.md](docs/deploy.md). Switching an existing deployment over, with a backup, a rehearsal and a rollback: [docs/DEPLOY_CHECKLIST.md](docs/DEPLOY_CHECKLIST.md).
- **Own server:** [docs/DEPLOY_VPS.md](docs/DEPLOY_VPS.md). Prepared and checked, not yet deployed.
  - `docker-compose.prod.yml`: nginx with HTTPS (Let's Encrypt), two API instances, Celery, Postgres and Redis without public ports.
  - `deploy/setup_server.sh`: Ubuntu hardening — SSH keys only, ufw 22/80/443, a separate user, Docker, fail2ban.
  - `deploy/deploy.sh`: backup, migrations, start, wait for `/ready`, roll back on failure.
- **Google Cloud Run** (prepared, not deployed): [docs/CLOUD_GUIDE.md](docs/CLOUD_GUIDE.md) — `deploy/cloudrun/`, a manual deploy workflow with Workload Identity Federation (no keys), Secret Manager, a cost estimate and a platform comparison.
- **Kubernetes:** [docs/K8S_GUIDE.md](docs/K8S_GUIDE.md) — `k8s/`: 2 web replicas with readiness/liveness probes, worker, Ingress for WebSockets, migrate Job; deployed to kind in CI.
- **Observability:** [docs/OBSERVABILITY.md](docs/OBSERVABILITY.md).
  - JSON logs with `request_id` and `game_code`;
  - `/metrics` for Prometheus: sockets, rooms, answers, latencies, Celery queue, readiness;
  - `docker compose --profile observability up`: Prometheus, five alert rules and a Grafana dashboard;
  - `/health` and `/ready`;
  - Sentry on the server and in the browser, only when a DSN is set, with tokens and personal data scrubbed.

## Repository layout

```
backend/
  config/            settings (base/dev/test/prod), ASGI, URLs, Celery app
  accounts/          host model, JWT (simplejwt), auth views
  quizzes/           quizzes, rounds, questions: models, DRF views, admin
  games/             games, teams, answers, CSV reports, Celery tasks
    engine/          pure game engine (state machine, scoring, snapshots, grouping)
  realtime/          Channels consumer, GameHub, Redis store/locks, channel layer, persistence
  common/            settings, errors, throttling, security, logging, metrics
  tests/             engine · api · ws · realtime · …
frontend/
  src/realtime/      GameSocket (reconnect, clock offset, send queue), protocol types
  src/game/          Redux slice, provider, countdown
  src/zones/         host · play · screen
  e2e/               Playwright tests
loadtest/            Locust scenario
qa/postman/          Postman collection (generated from build_collection.py) for Newman
k8s/                 Kubernetes manifests (base, migrate job, kind overlay + smoke)
deploy/              nginx (scaling demo, production), server and deploy scripts,
                     cloudrun/ (Cloud Run), observability/ (Prometheus, Grafana)
docs/                decisions, guides (SQL, observability, cloud, k8s, stack), QA plan, learning guide
scripts/             seed, wake, backup, load test, scaling proof
```

## Roadmap

- photo and audio questions (no media today; Cloudinary is the likely choice);
- a PDF report next to the CSV one;
- PgBouncer in front of Postgres for many instances;
- automated mutation testing (e.g. mutmut);
- seasons and ratings across games; jokers (double points for one round).

## Learning notes

The project doubles as a learning log in Ukrainian: [docs/LEARNING_GUIDE.md](docs/LEARNING_GUIDE.md)
explains the whole system with diagrams and analogies, from Django and Channels to scaling, Celery and
deployment, and ends with interview questions. The SQL, observability, QA, cloud and Kubernetes layers are explained the same way in
[docs/STACK_GUIDE.md](docs/STACK_GUIDE.md). The notes from the FastAPI period are in
[docs/learning/](docs/learning/README.md). An 8-week algorithms plan tied to this code is in
[docs/ALGORITHMS_PLAN.md](docs/ALGORITHMS_PLAN.md).

## Author

Lada Konovalenko — [GitHub](https://github.com/ladakonovalenko) · [LinkedIn](https://linkedin.com/in/lada-konovalenko-661bb5422)
