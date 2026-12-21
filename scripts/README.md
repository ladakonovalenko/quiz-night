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

## load_test.py

N teams connect over WebSocket and all answer 2 seconds before the deadline. The script reports:
- the share of accepted answers;
- the answer round trip (p50 / p95 / max);
- broadcast latency of `question_started` and `question_closed` to all teams.

Pass several `--api` URLs to spread teams over several server instances (needs `STATE_STORE=redis`).

```powershell
# the server must allow many joins from one IP:
$env:REST_JOIN_PER_MINUTE="1000"; uvicorn app.main:app --port 8000     # in backend/
python scripts/load_test.py --teams 30
python scripts/load_test.py --teams 50 --api http://localhost:8000,http://localhost:8001 --json report.json
```

Results measured during development: see the "Load test" section of the main README.
