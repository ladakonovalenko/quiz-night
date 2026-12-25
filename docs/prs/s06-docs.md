# stack/06-docs — full run and documentation

- Full run on `main` before the merge: backend 1 168 passed / 5 skipped by design
  (coverage 96 %), ruff, mypy; frontend 286 Vitest, tsc, oxlint, build; Playwright 11/11
  on Page Objects with Allure results; Newman 25 requests / 99 assertions; promtool rule
  tests; kubeconform -strict; actionlint, shellcheck, PSScriptAnalyzer, gitleaks.
- Not run here: the Docker image smoke and the kind smoke (container images cannot be
  pulled in this environment); both run in CI (`ops.yml`, `k8s.yml`).
- README: stack, tests, findings, deployment (Cloud Run, Kubernetes), layout.
- LEARNING_GUIDE: §11.1 (the new layers) and §13.6a (the owner's steps).
- New: `docs/STACK_GUIDE.md` (Ukrainian, analogies, Mermaid, 15 interview Q&A).
- `docs/RESUME_NOTES.md` (ignored by git) updated locally.
