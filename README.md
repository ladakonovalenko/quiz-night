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

> Screenshots come from an automated end-to-end run in headless Chrome (host, projector and a
> phone playing against five WebSocket bots). Design concept "Neon & Lion": dark bar theme, amber
> neon accent, a lion mascot; every decision with reasons and alternatives is in
> [docs/DECISIONS.md](docs/DECISIONS.md). All colors and fonts live in `frontend/src/theme/theme.css`.

## Features

- **Host:** sign up and log in; a quiz editor (rounds, free-text questions, accepted variants, time,
  points, explanation, ordering); a game lobby with room code, QR and projector link (with the screen
  format); a control panel with timer, answer counter, a question progress strip and **grouped review**:
  accept or reject a group, or single teams, with the mouse or the keyboard (Y / N / ↑↓, any layout).
- **Teams (mobile-first):** join by code or QR, no registration, controls in the thumb zone, change the
  answer until the time is up, see the result and place. They reconnect automatically after Wi-Fi drops,
  and an answer sent while offline waits in a queue and goes out after reconnecting.
- **Projector:** lobby with QR, question with a big countdown and "answered 9 / 12", the correct answer
  lighting up, leaderboard with **FLIP** reorder animation and ▲▼ place changes, podium; formats
  Projector / TV / Hall (F), synthesized sounds that can be muted (M).
- **Languages and accessibility:** Ukrainian and English (UK · EN switch, L on the projector); WCAG 2.2 AA
  contrast checked by a test, a visible focus ring, targets ≥ 44 px, "reduce motion" respected.
- **Reliability:** the same countdown on every device (clock offset via ping/pong); games survive
  a server restart; several server instances can share a game (Redis).

## Architecture

```mermaid
flowchart LR
    subgraph Clients["React app (Vite + TS)"]
        H["/host<br/>laptop"]
        P["/play<br/>phone"]
        S["/screen<br/>projector"]
    end

    subgraph API["FastAPI (1..N instances)"]
        REST["REST<br/>auth · quizzes · games · join"]
        WS["WebSocket<br/>/ws/games/{code}"]
        HUB["GameHub<br/>lock → engine → DB → state → publish"]
        ENG["Game engine<br/>pure Python, no I/O"]
    end

    PG[("PostgreSQL<br/>hosts, quizzes, teams,<br/>every answer")]
    R[("Redis<br/>live game state · per-game lock<br/>pub/sub between instances")]

    H & P & S -- HTTPS --> REST
    H & P & S <-- "WSS: snapshot + events" --> WS
    WS --> HUB --> ENG
    REST --> PG
    HUB --> PG
    HUB <--> R
```

A command such as "submit answer" flows through one path: the WebSocket layer validates it (size,
rate limit, JSON, Pydantic). Then, **under a per-game lock**, the hub loads the state, asks the
**pure engine** whether the command is allowed, commits the answer to **PostgreSQL**, saves the new
state and publishes the messages. Each message carries an audience (host / screen / all teams / one
team), and only those connections receive it.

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

The full transition table (command × role × phase) lives in `backend/app/engine/transitions.py`
and is checked by tests for all 308 combinations.

## Key decisions

**The server is the single source of truth.** Clients only send intentions (`submit_answer`,
`host:next`). The server checks each one against the state machine and the sender's role. A team
token can never trigger a host command, and an answer arriving after the deadline is rejected even
if the timer task fires late. Clients render whatever the server says.

**A pure game engine with the clock as a dependency.** `app/engine` has no FastAPI, database,
Redis or `time.time()`: it is `apply(state, command, actor, now) -> (new_state, messages)`. Tests
use a `FakeClock`, so "an answer 1 ms before the deadline is accepted, exactly at the deadline it is
rejected" is checked instantly and deterministically. 531 engine tests run in under a second, and a
test parses the engine's imports to keep it pure.

**Role-filtered snapshots.** One function builds the state each role may see. Before the reveal the
correct answer never reaches teams or the projector, the projector never sees answer texts, and a
team sees only its own answer (its score does not move while the host is judging). Tests serialize
every snapshot to JSON and search it for secret strings.

**Answer grouping tuned on real Ukrainian.** Text is normalized first: case, punctuation, every kind
of apostrophe, and Latin look-alikes inside Cyrillic words. Then similarity =
`max(ratio, token_set_ratio, ratio of stems)` (rapidfuzz), with greedy clustering around the most
common spelling. The third measure was added after measuring that the spec's own example
`Франко`/`Франка` scored 83.3, below the default threshold of 85. Known limits (`Київ`/`Києва`) are
documented in tests, and the host always decides.

**PostgreSQL can rebuild any running game.** With every change, in the same transaction as the
answers, the server writes the game's *cursor* to `games`: phase, question index, deadline, state
version, groups, leaderboard, and a snapshot of the quiz taken at start (the quiz may be edited during
the game). A test plays a whole game and checks after **every** command that the state rebuilt from
PostgreSQL alone equals the live one. So a restart, a deploy or Redis losing its data does not end
the game. The version matters too: clients ignore events older than their snapshot, so a rebuilt game
must not start counting from 0 again. The cursor update only moves forward (`WHERE state_version <
new`), which also stops a second writer if two instances ever ran the same command at once. If the
store ever falls behind PostgreSQL (a save that failed after the commit), the next command notices
it through that check, drops the stale copy and runs again on the game rebuilt from PostgreSQL, so
the check never blocks a game.

**Why Redis, then?** For a single instance, memory + PostgreSQL is enough. Redis is the fast store for
live state and is needed for **horizontal scaling**:

| `STATE_STORE` | Use when | What you get |
|---|---|---|
| `memory` | one API process | simplest setup; after a restart games are rebuilt from PostgreSQL |
| `redis` | several processes | live state in Redis (versioned, saved only if newer), a per-game distributed lock (`SET NX PX` + token, extended by a watchdog while held), pub/sub delivery to sockets on every instance, timers resume after a restart |

**Reconnecting is normal.** Every connection starts with a full snapshot. Teams keep their token in
`localStorage`, and the client reconnects with exponential backoff and jitter. The client also
throttles its own messages below the server's 5 msg/s limit: an end-to-end browser run showed a
fast-clicking host hitting that limit.

## Deviations from the original spec

The project was built from a written spec. These four changes were proposed during development,
discussed and approved before they were implemented:

| Spec said | Built | Why |
|---|---|---|
| `REVIEW → LEADERBOARD` | `REVIEW → ANSWER_REVEALED → [LEADERBOARD]`, new command `host:reveal_answer` | The host decides when the room sees the correct answer; showing the leaderboard after every question is optional, so a quiz night keeps its pace |
| `host:judge { answer_ids[] }` | `host:judge { team_ids[] \| group_id, is_correct }` | Within the current question a team has exactly one answer, so the team id identifies it; the engine needs no database ids |
| similarity = `max(ratio, token_set_ratio)` | adds a third measure: `ratio` of word stems (common Ukrainian case endings cut off) | With the spec's formula its own example «Франко» / «Франка» scored 83.3 < 85 and was not grouped; with stems it scores 100, while «Франко» / «Франція» stays at 73 |
| (no such message) | `team_joined { team, team_count }` to host and screen | The lobby shows teams as they join without a full snapshot |

## Tech stack

| Layer | Tech |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2.0 (async) + asyncpg, Alembic, PostgreSQL 16, Redis 7 (redis-py asyncio), bcrypt, PyJWT, rapidfuzz |
| Frontend | React 19, Vite, TypeScript, Tailwind CSS v4, React Router, `useReducer` + Context, qrcode.react |
| Tests | pytest, pytest-asyncio, httpx, Starlette TestClient (WebSocket), vitest |
| Tooling | ruff, oxlint, Docker Compose, GitHub Actions |

## Quick start (Windows, PowerShell)

Requirements: Docker Desktop, Python 3.12, Node.js ≥ 22.22.

```powershell
Copy-Item .env.example .env
docker compose up --build            # API (migrations run automatically) + Postgres + Redis

# second terminal
cd frontend
npm install
npm run dev                          # http://localhost:5173

# third terminal: a demo quiz (10 Ukrainian general-knowledge questions)
python scripts/seed.py               # log in as demo@example.com / demo-password-123
```

| URL | What |
|---|---|
| http://localhost:5173/host | host |
| http://localhost:5173/play | teams (or scan the QR in the lobby) |
| "Open screen" button in the lobby | projector |
| http://localhost:8000/docs | REST API (Swagger) |

To play from real phones on the same Wi-Fi, see the end of [docs/deploy.md](docs/deploy.md).

## Tests

```powershell
docker compose up -d postgres redis
cd backend
pip install -r requirements-dev.txt
ruff check . ../scripts; mypy app ../scripts
pytest                                     # 859 tests (5 skip by design: memory-only / Redis-only)
pytest --cov=app                           # the same + coverage report, fails below 95 %

cd ../frontend
npm run typecheck; npm run lint; npm test; npm run build   # 186 tests
npm run test:coverage                                      # the same + coverage report
```

| Suite | Tests | What it covers |
|---|---|---|
| `backend/tests/engine` | 559 | every command × role × phase, the deadline at ±1 ms, timers, scoring and places, role filtering, normalization and grouping (Ukrainian cases), team-name rules — pure, < 1 s |
| `backend/tests/ws` | 113 | WebSocket scenarios, most of them run on both the **memory and Redis** backends: full game, auth close codes, reconnects, permissions, timers, late teams, protocol errors, rate limits, server restart, Redis losing its data mid-question, two instances, connection limits, accidents after a commit (a failed save, a stale store, a dead timer claimer, a failed close), two tabs of one team answering at once; **the state rebuilt from PostgreSQL equals the live state after every command**; plus the demo quiz from `scripts/seed.py` played through all 10 questions |
| `backend/tests/api` + others | 187 | REST (ownership: 15 foreign requests → 404), one error format, look-alike and invisible team names, security, config, migrations ≡ models, Redis lock (with watchdog)/store/pub-sub, codec, 30 simultaneous answers, a client leaving mid-snapshot |
| `frontend` (vitest) | 186 | reducer, clock sync, reconnect backoff, WebSocket client with fake socket and timers (send queue), URL helpers, HTTP error mapping, the countdown hook, length counted like the server (emoji); **the team's phone end to end** with Testing Library (join → wait → answer → change → result → place, reconnect, expired token, offline answer queue) over a fake WebSocket; the host's review panel (clicks and keyboard); screen formats, sounds (fake Web Audio), scoreboard place changes; WCAG contrast of the palette; both languages have the same keys and parameters |

Checked **manually during development** (no scripts for these in the repo yet, see [Roadmap](#roadmap)):
- **Mutation checks:** critical lines were broken by hand (deadline `>=` → `>`, ownership filter,
  audience filter, game lock…) to confirm the tests fail.
- **End-to-end runs** in headless Chrome (host, projector and phone contexts plus WebSocket bots), in both languages.
- **A production smoke test** of `start.sh` with `APP_ENV=prod`.

CI (GitHub Actions) runs everything on every push and pull request, with real PostgreSQL and Redis
services, plus `mypy` type checking of the backend. Backend coverage is about 98 % (lines and branches); CI fails below 95 %. In CI the Redis
tests cannot be skipped (`REQUIRE_REDIS=1`): if Redis is missing they fail instead of silently passing.
Frontend coverage is about 60 % of lines: the game logic, the socket client, the team's screens and the
host's review panel are tested; most projector views and the quiz editor are not yet (no threshold in CI for now).

## Load test

`scripts/load_test.py`: N teams connect over WebSocket and **all answer 2 seconds before the deadline**.
Measured on one 2-vCPU machine running the API instance(s), PostgreSQL, Redis and the test client
(no real network latency):

| Setup | Teams | Accepted | Answer ack p50 / p95 | `question_started` fan-out p50 / p95 | `question_closed` fan-out p50 / p95 |
|---|---|---|---|---|---|
| 1 instance, memory | 30 | 30/30 | 64 / 112 ms | 10 / 12 ms | 4 / 4 ms |
| 1 instance, memory, with the Postgres cursor | 30 | 30/30 | 78–79 / 144–150 ms | 7–9 / 7–10 ms | 6–7 / 7–8 ms |
| 2 instances, Redis | 30 | 30/30 | 77 / 147 ms | 8 / 11 ms | 5 / 7 ms |
| 2 instances, Redis | 50 (game max) | 50/50 | 115 / 275 ms | 13 / 13 ms | 7 / 8 ms |

Answers of one game are processed one at a time on purpose: each one is committed to PostgreSQL
before it is acknowledged. So acknowledgement time grows with the number of simultaneous answers.
The last row (two runs) was measured after adding the game cursor: one more `UPDATE games` per
command costs about 15 ms at p50. The Redis rows were not re-measured after that change.

```powershell
$env:REST_JOIN_PER_MINUTE="1000"; uvicorn app.main:app --port 8000      # in backend/
python scripts/load_test.py --teams 30
python scripts/load_test.py --teams 50 --api http://localhost:8000,http://localhost:8001
```

## Real-time protocol

`wss://<api>/ws/games/{code}?token=<host JWT>` | `?team_token=…` | `?screen_token=…`. Messages are
`{"type": "...", "payload": {...}}`. Full tables are in `docs/learning/04-websocket-layer.md`.

| Close code | Meaning |
|---|---|
| 4400 | no token / several tokens |
| 4401 | invalid or expired token |
| 4403 | a host, but not the owner of this game |
| 4404 | no game with this code |
| 4410 | live state lost for a game started before the game cursor existed (older deployments only) |
| 4409 | this team / screen / host already has its maximum of open connections (2 / 3 / 2); temporary, the client retries |
| 4429 | too many new connections from this IP in the last minute (120); temporary, the client retries |

A refused message gets `{"type": "error", "payload": {"code", "message"}}` and the connection stays
open (an answer refused by the game rules gets `answer_rejected` with a `reason` instead):

| Error code | When |
|---|---|
| `invalid_json` | the message is not JSON |
| `invalid_message` | JSON, but not `{"type", "payload"}` of the right shape (e.g. a missing field) |
| `unknown_type` | no such message type |
| `message_too_large` | over 8 KB |
| `rate_limited` | over 5 messages per second on this connection |
| `internal_error` | a bug or an outage on our side (the details are in the server log, not in the reply) |
| *game rule codes* | from the engine, e.g. `invalid_transition`, `forbidden`, `unknown_group` (all in `app/engine/errors.py`) |

REST errors have the same shape, `{"error": {"code", "message"}}`; validation errors (422) use the
code `validation_error` and add `fields: [{"field", "message"}]` (the submitted values are never echoed).

**Security notes:**
- Passwords are hashed with bcrypt (≤ 72 bytes enforced). Team and screen tokens are 32 random bytes,
  and only their SHA-256 is stored.
- A host only ever sees their own data: foreign ids answer 404, never 403.
- Browsers cannot set headers on WebSockets, so tokens travel in the query string; the server redacts
  them in logs (`token=***`). The projector link keeps its token in the URL fragment (`#t=…`), which
  browsers never send to the frontend host.
- Limits: 5 messages/s per connection, 8 KB per message, 200-character answers, 50 teams per game,
  per-IP limits on login, registration and joining. Lengths are counted in characters (code points)
  on both sides: the browser's `maxLength` would count 🐱 as two.
- Team names cannot be invisible or play tricks: zero-width characters and text-direction controls
  (U+202E turns the text around) are refused; the emoji joiner inside 👨‍👩‍👧 is allowed. Names that
  only look alike are one name: «Team» = «Теаm» (Cyrillic), «Котики» = «Kотики» (Latin K).
- Opening more tabs does not multiply the message limit: each team may have at most 2 open connections
  (screen 3, host 2). New WebSocket connections are limited to 120 per IP per minute, checked before
  the token, so guessing tokens costs no database queries. The whole venue often shares one IP, hence
  the generous number. Connection counts are kept per server instance.

## Deployment

Backend on **Render** (Docker web service + Postgres + Key Value), frontend on **Vercel**. Vercel does
not keep WebSocket connections open, so the API needs a persistent process. Step-by-step guide with
environment variables, free-tier caveats and troubleshooting: **[docs/deploy.md](docs/deploy.md)**.

## Repository layout

```
backend/
  app/engine/        pure game engine (state machine, scoring, snapshots, grouping)
  app/realtime/      WebSocket hub, connections, Redis store/locks/pub-sub, persistence
  app/api/           REST + WebSocket endpoints
  app/models/ …      SQLAlchemy models, Alembic migrations (alembic/)
  tests/             engine · api · ws · unit
frontend/src/
  realtime/          GameSocket (reconnect, clock offset, send queue), protocol types
  game/              reducer, provider, countdown
  zones/             host · play · screen
docs/                deploy guide, learning notes (Ukrainian), screenshots, progress log
scripts/             seed.py, load_test.py
```

## Roadmap

Engineering:
- an end-to-end test script (Playwright) in the repo and in CI, instead of manual runs;
- automated mutation testing (e.g. mutmut) instead of manual mutation checks;
- tests for the projector views and the quiz editor (the team's phone and the host's review are covered);
- `mypy --strict` (today: every function is checked, but not every type is required);
- a frontend service in `docker-compose`, so the whole stack starts with one command;
- a way for clients on other instances to catch up if Redis is down for longer than a publish
  retry (today they get the change with their next snapshot).

Not in the MVP, planned:
- photo and audio questions (Cloudinary);
- seasons and ratings across games;
- corporate mode;
- charity games;
- payments;
- music rounds;
- jokers (double points for one round).

## Learning notes

The project doubles as a learning log: every stage has a detailed write-up in Ukrainian, with diagrams,
"why, not just what" code walkthroughs, pitfalls and interview questions. Start with
[docs/learning/00-overview.md](docs/learning/00-overview.md). The fixes after the project audit
(game cursor in PostgreSQL, fencing, connection limits, guard tests, UI tests, and how coverage
numbers can mislead) are in [docs/learning/08-post-audit-fixes.md](docs/learning/08-post-audit-fixes.md);
the hardening after the second audit (look-alike team names, recovery after a failed save, timers that
cannot get lost) is in [docs/learning/09-hardening.md](docs/learning/09-hardening.md); the redesign
(offline answer queue, keyboard review, screen formats, sounds without files, live language switch) is in
[docs/learning/10-redesign.md](docs/learning/10-redesign.md).

## Author

Lada Konovalenko — [GitHub](https://github.com/ladakonovalenko) · [LinkedIn](https://linkedin.com/in/lada-konovalenko-661bb5422)
