# Quiz Night — Test Plan

| | |
|---|---|
| Product | Quiz Night: a real-time pub quiz (host laptop, team phones, room screen) |
| Version under test | `main` after `stack/03-qa` (backend 0.2.0) |
| Author | Lada Konovalenko |
| Status | Living document: updated with every feature branch |

## 1. Purpose and scope

The plan says what is tested, how, by which tool, and when a build may ship. It covers
the web app as players see it and the API it talks to.

**In scope**
- REST API: host accounts and session (cookies, CSRF, refresh, logout), quiz editor,
  games, joining, results.
- Real-time game over WebSocket: questions, answers, deadlines, review, reveal, scores,
  reconnects; several server instances (Redis).
- The three web zones: host, team phone, room screen; English and Ukrainian.
- Non-functional: security of tokens and answers, accessibility (WCAG 2.1 A/AA),
  offline behaviour (PWA), load at the end of a question, observability (no data leaks
  to Sentry, metrics, alerts).

**Out of scope**
- Third-party services themselves (Render, Sentry, Grafana) and real production data.
- Browsers other than Chromium in automation (Firefox/Safari: manual smoke before an event).
- Native mobile apps (there are none: phones use the web app).

## 2. Risks that drive the testing

| Risk | Impact | Covered by |
|---|---|---|
| The correct answer reaches phones or the screen before the reveal | the game is ruined | e2e frame check, WS tests (TC-12) |
| An answer sent in time is rejected at the deadline burst | unfair scores | WS tests, Locust (TC-15, TC-19) |
| A phone drops Wi-Fi mid-question | the team loses the answer | e2e offline test (TC-14) |
| Session tokens readable by scripts or replayable | account takeover | cookie/CSRF tests, e2e (TC-01, TC-03, TC-05, TC-16) |
| A projector without a token shows the game | answers leak | TC-13 |
| Secrets in error reports or logs | data leak | Sentry and log tests (TC-20) |

## 3. Levels and tools

| Level | Tool | Where | Size today |
|---|---|---|---|
| Unit + integration (backend) | pytest, pytest-django, Channels test client | `backend/tests` | 1 143 tests, coverage gate 95 % |
| Unit (frontend) | Vitest + Testing Library | `frontend/src/**/*.test.ts(x)` | 286 tests |
| API contract | Postman collection, Newman | `qa/postman` | 25 requests, 99 assertions |
| End-to-end | Playwright + Page Object Model | `frontend/e2e` | 11 scenarios |
| Accessibility | axe-core in Playwright | `e2e/a11y.spec.ts` | 25 page states |
| Load | Locust | `loadtest/` | manual, before releases |
| Static | ruff, mypy, tsc strict, oxlint, actionlint, PSScriptAnalyzer, gitleaks, promtool | CI | every push |

Reports: Allure for pytest and Playwright (steps, screenshots, WebSocket frames, the list
of API calls of a failed test), Newman JUnit; all uploaded as CI artifacts.

## 4. Environments and data

- **Local:** Postgres 16, Redis 7, Django under uvicorn, Celery worker, Vite dev server
  (`docs/LEARNING_GUIDE.md`). Postman environment `local` → `http://localhost:8000/api`.
- **CI:** GitHub Actions with Postgres and Redis service containers.
- **Data:** every test creates its own host (unique e-mail), quiz and game through the
  API; nothing depends on existing data. Load and query-plan tests use generated data
  (`bench_seed`, Locust).
- **Secrets:** CI-only random values; no real keys anywhere.

## 5. Entry and exit criteria

**Entry:** the branch builds; migrations are up to date; unit tests pass locally.

**Exit (merge to `main`):**
- all CI jobs green: backend (tests, coverage ≥ 95 %, ruff, mypy), frontend (tsc, lint,
  Vitest, build), e2e (Newman + Playwright), ops;
- no open defect of severity Critical or Major in the changed area;
- every behaviour fix has a test that failed before the fix.

**Before a real quiz night (release):** additionally a Locust run with the expected
number of teams and the manual smoke from a phone over mobile data
(`docs/DEPLOY_CHECKLIST.md`).

## 6. Defects

| Severity | Meaning | Example |
|---|---|---|
| Critical | a game cannot be played or data leaks | answer visible before reveal |
| Major | a feature is wrong, a workaround exists | CSV download fails |
| Minor | cosmetic or rare | a misaligned label |

Each defect: steps, expected vs actual, environment, evidence (Allure attachment, log
line with request id). Found defects and their fixes are listed in `docs/AUDIT_REPORT.md`
and the PR notes in `docs/prs/`.

## 7. Test cases

20 cases in [TEST_CASES.md](TEST_CASES.md); each names the automated test that runs it.
