# docs/quickstart — Quiz Night from a fresh Windows, step by step

- `docs/QUICKSTART_WINDOWS.md` (Ukrainian): requirements, tools via winget (or the sites)
  with a version check after each, getting the code (zip, bundle + `setup_local.ps1`,
  GitHub), `.env`, Path 1 (everything in Docker), Path 2 (development), a game with phones
  on the Wi-Fi (IP, `.env`, firewall, QR), tests, troubleshooting, a cheat sheet, and the
  list of steps not verified on Windows.
- `scripts/bootstrap_windows.ps1`: checks Git, Python 3.12, Node 22.22+, WSL, Docker,
  Compose 2.24+; offers winget per package; stops when a new terminal or a reboot is
  needed; `.env`; compose up; waits for `/ready` and the app; migrates; host + demo quiz
  with a hidden password; addresses. Idempotent; `-CheckOnly`, `-Lan`, `-NoSeed`, `-NoInstall`.
- `scripts/make_env.py` (+11 tests): fresh secrets, never printed; completes an existing
  `.env` without changing the database password; `--lan-ip`.
- `docker-compose.yml`: profile `web` runs the Vite app in Docker.
- `seed.py`: `SEED_PASSWORD` before the local demo password (test first).
- `setup_local.ps1`: `.env` via `make_env.py` instead of a copy of the example.
- **Bug found by the clean-clone run:** with `ALLOWED_HOSTS=localhost,127.0.0.1` in `.env`
  every API test failed 400 → the test settings accept any host (regression test runs an
  API test with that value). D-77.
- **Verified (Linux, PowerShell 7.4):** fresh clone from the bundle via `setup_local.ps1`;
  Path 2 end to end with a smoke game through the Vite proxy, also with a LAN Origin; the
  full backend suite and 11 E2E with the generated `.env`; `verify_local.ps1 -SkipDocker`;
  the `frontend` service command (volume install, restart without reinstall, healthcheck);
  `bootstrap_windows.ps1` from a fresh zip with a Docker test double (first run, second run,
  wrong password, missing tool). **Not verified:** anything that needs Windows or Docker
  images (listed at the end of the guide).
