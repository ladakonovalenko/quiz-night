# next/05-prod-ready — the switch-over, prepared and rehearsed

## The database: option (b)

A new database, the Django migrations, then `import_legacy` copies every row from the old
one (which is only read). Options (a) migrating the old database in place and (c) starting
empty are compared in `docs/DEPLOY_CHECKLIST.md`.

- `import_legacy --dry-run`: the full import in one transaction, checked, rolled back.
  Every run compares each table with the source and reports unfinished games and hosts
  whose bcrypt hash cannot be checked. `setval` runs only for a real import: Postgres
  sequences are not transactional (a mutation test proves the test notices).
- The source can come from `LEGACY_DATABASE_URL`, so the URL is never on a command line.
- `scripts/rehearse_import.py`: restore a dump into a throw-away database, migrate an
  empty one, dry run, import, `migrate --check`, drop both. On a generated old database
  (20 hosts, 3 000 questions, 300 games, 6 000 teams, 180 000 answers): 23 s, every table
  equal to the source. The real rehearsal on a copy of production is step 1 of the checklist.

Found on the way: the first version of the password check used Django's `identify_hasher`
and reported **every** imported host as broken; the hashes are plain bcrypt (D-25). It now
uses the same bcrypt check as sign-in, and a test asserts 0 for a normal import.

## Render: one Blueprint

`render.yaml`: `quiz-night` (web, root Dockerfile: API + WebSocket + built app, `/ready`),
`quiz-night-worker` (Celery with the beat inside), `quiz-night-kv` (`noeviction`, internal
only), `quiz-night-db` (Postgres 18). Secrets: `generateValue`, `fromService`,
`fromDatabase`, or asked once (`ADMIN_URL`). Plans, region, version and eviction policy
were checked against the enums of Render's official API client (render-oss/cli); Render's
JSON schema and `render blueprints validate` were not reachable from here.

Facts from Render's docs that shaped it: free web services have no pre-deploy command
(migrations run in `start.sh`), workers have no free plan, a workspace has one free
Postgres and one free Key Value, new databases default to PostgreSQL 18.

- `ALLOWED_HOSTS` and `FRONTEND_ORIGIN` default to `RENDER_EXTERNAL_HOSTNAME` on Render.
- `frontend/vercel.json`: `git.deploymentEnabled: false`, so the push does not rebuild the
  old Vercel site a rollback returns to.

## check_env

- `python -m common.env_check` runs in `start.sh` **before** migrations: a bad variable
  stops the start, the Render log lists every problem by name, the running version stays.
- `scripts/check_env.py --blueprint render.yaml`: needed variables per service, no typos
  (a variable the app does not read), no literal secrets, `/ready`, migrations, `noeviction`.

Found on the way:
- **A startup error printed part of a secret.** pydantic appends the input to the message;
  it is shortened in the middle, but the tail of the settings dict (the end of a secret)
  reached the log. `hide_input_in_errors=True`, with a test.
- The production rules stopped at the first problem, so each deploy would show one. All
  are reported at once now.

## backup.py and Postgres 18

pg_dump cannot dump a newer server. Render creates PostgreSQL 18 by default, and the Docker
fallback was `postgres:16-alpine`. Now `postgres:18-alpine` (`PG_IMAGE` to change), and a
local pg_dump that is too old is retried in Docker.

## Smoke game, Docker smoke on every PR

- `scripts/smoke_game.py`: one game through `/api` and `/ws` like the browser (ticket,
  review, reveal, final with 1 point). Passed on a production-like server started by the
  real `start.sh` (prod settings, env check, migrations, built app) and on a dev server.
- `ops.yml`: builds the Render image, checks that bad variables stop it before migrations
  (verified here with the same commands on `start.sh`), and plays the smoke game in it next
  to Postgres 18 and Redis. actionlint (with shellcheck) passes on all workflows; it also
  flagged an unused loop variable in `e2e.yml`, fixed. The Docker steps themselves could not
  run here (Docker Hub is blocked in this environment): they run in CI and in
  `verify_local.ps1`.

## Checks

Backend full suite, ruff, mypy (app and scripts); `check_env.py --blueprint` OK.
