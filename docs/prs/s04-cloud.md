# stack/04-cloud — Cloud Run prepared (not deployed), keyless deploy workflow

- `deploy/cloudrun/service.yaml`: WebSocket-ready (timeout 3600 s, session affinity),
  instance-based billing for timers and inline background work, 0–3 instances,
  `/ready` startup and `/health` liveness probes, Cloud SQL socket, secrets as Secret
  Manager references only.
- `deploy/cloudrun/migrate-job.yaml`: migrations as a Cloud Run job before the service update.
- `deploy/cloudrun/setup.sh` (shellcheck clean, run by the owner): APIs, Artifact
  Registry, Cloud SQL db-f1-micro, two least-privilege service accounts, secrets typed
  hidden or generated, WIF pool/provider limited to `<repo>` + `refs/heads/main`.
- `.github/workflows/deploy-cloudrun.yml`: `workflow_dispatch` only, `id-token: write`,
  build → push → migrate → replace → smoke (explains the one-time 403).
- **App fixes found while preparing (tests first):** probes by IP got 400 from Django's
  host check → `common/probes.py`; `?host=/cloudsql/...` was ignored → `database_config`.
- `tests/test_cloud_files.py`: placeholders come from the workflow, secrets only via
  `secretKeyRef`, env names are the app's, no keys in the workflow, WIF condition.
- `docs/CLOUD_GUIDE.md`: architecture, cost estimate with the arithmetic, Render vs
  Cloud Run vs App Runner vs ECS vs VPS, IAM and WIF, VPC/Storage, "your part". D-75.
