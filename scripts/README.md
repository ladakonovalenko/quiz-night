# scripts

Both scripts talk to a running API over HTTP/WebSocket, so they work locally and against a deployed server.
Requirements: `pip install -r backend/requirements-dev.txt` (httpx, websockets).

## seed.py

Creates a demo host and a demo quiz: 2 rounds × 5 general-knowledge questions in Ukrainian.
Safe to run twice: it reuses the account and skips an existing quiz.

```powershell
python scripts/seed.py                                    # local API, demo@example.com / demo-password-123
python scripts/seed.py --api https://<api>.onrender.com --email me@example.com --password "…"
```

The logic lives in `seed(api, email, password, name)`, which accepts any `httpx.Client`. `backend/tests/ws/test_seed.py` runs it against the app itself: it checks the quiz (2 rounds × 5 questions, valid fields), that a second run changes nothing, and plays the whole demo quiz over WebSocket with two teams.

## Load testing

Load tests live in `loadtest/` (Locust): N teams answer just before the deadline, with
per-answer outcomes, fan-out and timer-close latencies, reconnect storms and several
instances behind nginx. How to run and the measured results: `docs/LOAD_TEST.md`.

## wake.py

Wakes a sleeping API (a free Render web service sleeps after 15 minutes without traffic) and waits until
`GET /health` says `ok`. Run it 3-5 minutes before a game. Exit code 0 = awake, 1 = no answer in `--timeout`.

```powershell
python scripts/wake.py --api https://<your-service>.onrender.com
```

## backup.py

Backs up PostgreSQL to `backups/quiz-YYYYMMDD-HHMMSS.dump` (pg_dump custom format; `backups/` is git-ignored)
and checks the copy with `pg_restore --list`. The database URL comes from `BACKUP_DATABASE_URL` or is asked
for with hidden input; the password goes to pg_dump through libpq environment variables, never on a command
line. Uses a local `pg_dump` if installed, otherwise Docker (`postgres:18-alpine`, or `PG_IMAGE`; a local pg_dump older than the server falls back to Docker).

```powershell
python scripts/backup.py --keep 8      # keep the 8 newest copies
```

Restore: `docs/AUDIT.md`, section 7.8. Both scripts are tested in `backend/tests/test_ops_scripts.py`.

