# scripts

The Python scripts that talk to a running API over HTTP/WebSocket work locally and against a deployed
server. Requirements: `pip install -r backend/requirements-dev.txt` (httpx, websockets). PowerShell
scripts (`*.ps1`) run in Windows PowerShell 5.1 and PowerShell 7.

## bootstrap_windows.ps1

From a fresh Windows to a running Quiz Night: checks Git, Python 3.12, Node.js 22.22+, WSL, Docker
Desktop and Compose 2.24+ (offers `winget` for what is missing, asking first), writes `.env`
(`make_env.py`), runs `docker compose --profile web up -d --build`, waits for `/ready` and the app,
migrates, asks for the host's e-mail and password (hidden) and creates the demo quiz. Safe to run again.
`-Lan` adds this computer's Wi-Fi address for phones, `-CheckOnly` only reports, `-NoSeed` skips the
host. Step by step: `docs/QUICKSTART_WINDOWS.md`.

## make_env.py

Creates `.env` from `.env.example` with new random `JWT_SECRET`, `DJANGO_SECRET_KEY` and
`POSTGRES_PASSWORD` (used in `DATABASE_URL` too) and local http settings; nothing secret is printed.
Run again, it keeps every value and only replaces the example's placeholder secrets and adds new keys.
`--lan-ip 192.168.1.23` adds that address to `ALLOWED_HOSTS` and `FRONTEND_ORIGIN`. Standard library
only. Tests: `backend/tests/test_make_env.py`.

```powershell
py -3.12 scripts/make_env.py
py -3.12 scripts/make_env.py --lan-ip 192.168.1.23
```

## seed.py

Creates a demo host and a demo quiz: 2 rounds × 5 general-knowledge questions in Ukrainian.
The password: `--password`, else `SEED_PASSWORD`, else the demo password for a local API, else a hidden prompt.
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

