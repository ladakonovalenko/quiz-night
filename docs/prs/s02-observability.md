# stack/02-observability — Sentry on both sides, Prometheus + Grafana profile, alerts

- **Sentry, backend:** Django, Celery (beat monitors), ERROR logs (Channels consumer errors
  arrive through `logger.exception`); release and environment. Scrubbing: no bodies,
  cookies, env, user, local variables; header allowlist; tokens/tickets masked in URLs,
  messages, breadcrumbs. **Found by the test:** frame locals sent `ticket=...` (the default
  scrubber works by variable name) → `include_local_variables=False`.
- **Sentry, browser:** `SENTRY_FRONTEND_DSN` → `<meta name="quiz-sentry">` in `index.html`
  + DSN host in CSP `connect-src`; `@sentry/react` lazy-loaded only then; scrub functions
  unit-tested; markup in the DSN cannot inject HTML (escaped, tested). `npm audit`: 0.
- **Metrics:** `quiz_ready{check}` (the `/ready` checks); readiness code moved to
  `common/readiness.py`; the collector no longer queries at import.
- **Profile `observability`:** Prometheus 3.17 (DNS discovery, token file from `.env`),
  rules: `QuizInstanceDown`, `QuizNotReady`, `QuizErrorSpike`, `QuizSlowRequests`,
  `QuizCeleryBacklog` + 2 recording rules; `promtool test rules` (7 cases) in CI (ops).
  Grafana 13.4.1 with provisioned datasource and "Quiz Night" dashboard (14 panels).
- **Tests on the files:** every dashboard and rule query names a metric the app exports
  (checked to fail on a typo), datasource uid matches, ports local, no secrets.
- **Verified here:** real Prometheus + two prod-mode instances + Locust: all 19 dashboard
  queries return live data; screenshots `docs/img/prometheus-*.png`. Not verified here:
  Grafana itself and the Docker images (Docker Hub and dl.grafana.com are blocked) →
  `scripts/observability_demo.ps1` for the user.
- **Observed under load (not changed here):** `join` p95 ≈ 1.7 s for 150 joins at 50/s;
  `submit_answer` waits on the game lock in the end-of-question burst (p95 ≈ 3 s, all
  accepted). Recorded in `docs/OBSERVABILITY.md`.
- **Found, not fixed here (removed in a follow-up commit):** the old asyncio load script still expected the FastAPI `access_token`
  response and fails on the Django API; Locust (`loadtest/`) is the working tool.
- D-73.
