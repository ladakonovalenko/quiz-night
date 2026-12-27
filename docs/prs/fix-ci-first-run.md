# fix/ci-first-run — CI green on GitHub's first run

The first push to GitHub (commit `e1d47d5`) ran the workflows there for the first time.
Frontend, E2E and Ops passed; Backend and Kubernetes (kind) failed.

## Backend: 5 failed, 1188 passed

| Test | Cause | Fix |
|---|---|---|
| `test_config.py::test_prod_rejects_default_secret`, `test_settings.py::test_prod_refuses_default_secrets` | They expect "JWT_SECRET must be set", but `backend.yml` sets `JWT_SECRET` in the job env and AppSettings reads it | New fixture `no_app_env` (tests/conftest.py) clears the app's variables for these two tests |
| `test_restore_dump.py` (2), `test_rehearse_import.py` (1) | The runner's `pg_restore` is 17+ and sends `SET transaction_timeout`; the `postgres:16-alpine` service does not know it | The service is `postgres:18-alpine`, as on Render (`render.yaml`); a new step prints the client and server versions |

The first cause was reproduced here by running the suite with backend.yml's variables
(red), then fixed (green). The second could not be reproduced here: this sandbox has only
PostgreSQL 16 and no Docker daemon. **Not verified until the next GitHub run.**

## Kubernetes (kind)

`chmod: changing permissions of '/usr/local/bin/kind': Operation not permitted`: the runner
image ships its own `kind` there, owned by root. The binary now goes to `$RUNNER_TEMP` and
is installed with `sudo install -m 0755`. The later steps (kubeconform, the cluster, the
smoke game) have never run on GitHub: **not verified until the next run.**

## Checks here

- Backend, with backend.yml's env: `1195 passed, 5 skipped`; ruff check and format clean.
- Both workflow files parse as YAML.
- gitleaks: no leaks.
