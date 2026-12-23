# next/07-free-plan — everything on Render's free plan

- **No worker (D-71).** `BACKGROUND_TASKS=inline`: the report is built in the web process
  after the commit; the clean-up of stale games runs in the web process every
  `CLEANUP_INTERVAL_SECONDS`, once per interval across instances (Redis `SET NX EX`), and
  survives a failed run. `celery` stays the default. Tests for both modes (report after
  the commit and not before, a failing report does not break the game, the broker is not
  touched inline, celery still queues, one run per interval for two instances, the loop
  goes on after an error, only inline starts a loop). Checked on a production-like
  server with no worker: the report was built 0.27 s before the CSV was requested.
- `render.yaml`: web runs inline; the worker block is commented between markers with how
  to turn it on (a test uncomments it and checks the result); `check_env` refuses `celery`
  without a worker.
- **Import from a dump** (plan A: the old free database is deleted after the backup):
  `scripts/restore_dump.py` + `predeploy.ps1 -Import -Dump latest`. **Rollback of plan A**:
  `restore_dump.py --into-env` + `predeploy.ps1 -Restore` (only into an empty database).
  Both run end to end here on a generated old database (180 000 answers).
- **Found:** uvicorn logged the host's one-time WebSocket ticket in clear (`?ticket=…`);
  now masked like the tokens.
- The smoke game also downloads the results table.
- `DEPLOY_CHECKLIST.md`: plans A and B with their rollbacks, the sleeping free plan
  (`wake.py` before a game), own domain on Render (CNAME / ALIAS / A 216.24.57.1, CAA,
  Cloudflare, automatic TLS, `ALLOWED_HOSTS` and `FRONTEND_ORIGIN`). NEXT_GUIDE, deploy.md,
  LEARNING_GUIDE, README, DECISIONS (D-71) updated.
