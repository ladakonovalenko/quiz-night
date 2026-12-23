# next/06-docs-scripts — documentation and the person's own steps as scripts

- `scripts/setup_local.ps1`, `verify_local.ps1`, `predeploy.ps1` (+ `_common.ps1`,
  `PSScriptAnalyzerSettings.psd1`): Windows PowerShell 5.1 compatible, UTF-8 with BOM, run
  in CI by PSScriptAnalyzer. Run here with PowerShell 7.4 on Linux: setup on a fresh bundle
  clone with the full install; verify with -SkipDocker (all green except Docker, which
  cannot pull images here); predeploy backup and -Import on a generated old database
  (180 000 answers); the smoke game then signed in as an imported host with the old password.
- Found by these runs and fixed with tests first: an empty `COOKIE_SECURE=` from
  `.env.example` stopped Django on a fresh checkout; `git bundle verify` needs a repository
  (now after the clone); a one-item array returned from a PowerShell function became a
  string; `Read-Host -AsSecureString` ends pwsh when input is piped (now read from stdin).
- `scripts/seed.py`: the demo password only for a local API; otherwise `SEED_PASSWORD` or a
  hidden prompt, never printed.
- Docs: DECISIONS D-61 – D-70, AUDIT_REPORT statuses, AUDIT_GUIDE section 9,
  LEARNING_GUIDE (load table, scripts, no URL typed into a command), README (sign-in
  diagram, test numbers), deploy.md (one Blueprint), OBSERVABILITY (new metrics),
  NEXT_GUIDE (new, Ukrainian).
