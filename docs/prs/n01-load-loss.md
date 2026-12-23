# next/01-load-loss — no answer lost under load

## Problem

The audit's load test accepted 423/450 (150 teams, 1 instance), 592/900 (300/1) and
889/900 (300/2) answers. The cause was not known.

## What was measured first (no behaviour change)

- `quiz_answer_rejections_total{reason, arrived}`: the server classifies every rejected answer by
  reason and by whether it reached the server **before or after the deadline**.
- `quiz_game_lock_wait_seconds`: how long commands wait for their game's lock.
- Locust ends every answer it should send in exactly one outcome (`accepted`, `rejected:<reason>`,
  `server error:<code>`, `connection lost`, `no reply`, `send failed`, `not sent`) and adds the
  server's counters from each instance's `/metrics`.
- `loadtest/run_matrix.py`: a fixed scenario (3 questions × 10 s, answers 2 s before the deadline,
  fixed jitter seed), 3 runs per configuration, median and min–max, hardware in the report.
  `loadtest/serve_local.sh` + `loadtest/nginx-local.conf` start the servers without Docker.

Result over 18 runs: 1 117 rejected, **all 1 117 reached the server before the deadline**, 0 after
it, 0 server errors / lost connections / unsent. The earliest a client sent was 1 948 ms before the
deadline. The answers waited for the game lock and were judged by processing time.

## Fixes (each with a test that failed first)

1. `fix(engine)`: the consumer stamps `received_at` before any waiting; the engine checks the
   deadline against it (never trusting a value later than "now"); an answer that arrived before
   `min(ends_at, closed_at)` is accepted in `QUESTION_CLOSED` until the review opens.
2. `fix(games)`: `question_closed_at` is kept in Postgres too (migration 0004), caught by
   `test_postgres_can_rebuild_the_game_after_every_command`.
3. `fix(realtime)`: across instances the Redis lock is not first come, first served, so the host's
   `open_review` overtook queued answers (0–21 of 900). Answers in flight are counted per game
   (Redis, TTL 30 s); `open_review` waits for them, at most 5 s.
4. `fix(realtime)`: the counter added Redis traffic and redis-py 8's pool (100 connections) raised
   "Too many connections": 51 `server error:internal_error` in one 300/1 run, found by the new
   classification. Now a `BlockingConnectionPool` (`REDIS_MAX_CONNECTIONS`).

## Numbers (3 runs each, median (min–max))

| Teams | Inst. | Before | After | Ack p95 after |
|---|---|---|---|---|
| 150 | 1 | 434 (424–439) | 450 (450–450) | 2.0 s |
| 150 | 2 | 439 (426–450) | 450 (450–450) | 1.1 s |
| 300 | 1 | 576 (530–598) | 900 (900–900) | 4.6 s |
| 300 | 2 | 885 (882–900) | 900 (900–900) | 2.2 s |

30 teams: 90/90 before and after. Full tables: `docs/LOAD_TEST.md`.

## Not done / limits

- The acknowledgement at 300 teams on one 2-vCPU instance is slow (p95 4.6 s): capacity, not loss.
- Everything runs on one VM; absolute milliseconds vary between sessions (see the history section).

## Checks

Backend 1 010 passed / 5 skipped; frontend 200 passed; ruff, mypy clean.
