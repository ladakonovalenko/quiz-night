# next/02-resilience — fast clear errors (R-02) and review deltas (N-02)

## R-02: storage that does not answer fails in ~3 s with a code the app understands

- `DB_TIMEOUT_SECONDS` (default 3): the psycopg pool's wait for a connection (was 10 s) and
  libpq `connect_timeout` (was none: a host that drops packets hung forever).
- `REDIS_TIMEOUT_SECONDS` (default 3): socket and connect timeouts of the hub's Redis client
  (were none).
- WebSocket commands answer `error {code: "service_unavailable"}`; REST answers
  `503 {"error": {"code": "service_unavailable"}}` with `Retry-After: 3`. A real bug stays
  `internal_error` / 500. The app translates the code (UA/EN).
- Waiting for the game lock under load is NOT limited by these (that is queueing, see next/01).

Measured on a live server (a fresh process each time, 2 runs each, same results):

| Storage problem | before (main) | after |
|---|---|---|
| Postgres stopped | 10.01 s, `internal_error` | 3.01 s, `service_unavailable` |
| Redis hangs (`CLIENT PAUSE`) | 5.0 s, `internal_error` | 3.0 s, `service_unavailable` |

Tests: `tests/ws/test_outages.py` (Redis timeout, pool timeout, lock timeout → service_unavailable;
a bug → internal_error), `tests/api/test_unavailable.py`, `tests/test_settings.py`.

## N-02: after a verdict the host gets only the groups it touched

- New message `review_groups_updated {question_id, groups[touched]}` after `host:judge`;
  `review_ready` (opening the review) and the snapshot (reconnect) stay full.
- The frontend merges by group id; outside the review a delta is ignored (stale).
- 50 teams / 28 groups (`scripts/measure_review_size.py`): **6 211 B → 291 B per verdict**,
  judging every group **173 908 B → 8 155 B**.
- Contract: an intentional protocol change, marked ⚠️ in FEATURE_INVENTORY (W-26).

## Checks

Backend 1 028 passed / 5 skipped; frontend 202; tsc, oxlint, ruff, mypy clean.
