"""Plays one short game against a running server, the way the browser does, and says OK.

    python scripts/smoke_game.py --base http://localhost:8000 --register      # local, CI
    python scripts/smoke_game.py --base https://quiz-night-xxxx.onrender.com  # production

What it checks, in order: /health and /ready; the built app at / and its service worker;
a host signs in (--register: a throw-away host; otherwise your own account, the email and
password are asked for and never shown); a quiz with one question and a game; a team
joins and connects; the host connects with a one-time ticket, starts, closes, reviews,
accepts the answer, reveals it and finishes; the team ends with 1 point; the results
table downloads.

The API is called under /api and the WebSocket at /ws/, the same addresses the app uses.
--behind-proxy adds the headers Render's proxy adds (X-Forwarded-Proto: https), for a
production container reached over plain HTTP (the Docker smoke in CI). For the development
compose (API only, the app comes from Vite): --no-app --origin http://localhost:5173.

On production the quiz "Smoke test <time>" stays in your account; delete it in the app.
Exit code 0 and "SMOKE OK" only when every step passed.
Requires httpx and websockets (backend/requirements-dev.txt).
"""

import argparse
import getpass
import json
import os
import secrets
import sys
import time
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlsplit

import httpx
from websockets.sync.client import ClientConnection, connect
from websockets.typing import Origin

CORRECT = "Kyiv"


class SmokeFailed(Exception):
    pass


def check(condition: bool, message: str) -> None:
    if not condition:
        raise SmokeFailed(message)


def step(title: str) -> None:
    print(f"  ok  {title}")


class Socket:
    """A WebSocket that returns parsed messages and fails after `timeout` seconds."""

    def __init__(self, url: str, origin: str, headers: dict[str, str]) -> None:
        self._connection = connect(
            url,
            origin=Origin(origin),
            additional_headers=headers,
            open_timeout=20,
        )
        self.ws: ClientConnection = self._connection.__enter__()

    def send(self, type_: str, payload: dict[str, Any] | None = None) -> None:
        self.ws.send(json.dumps({"type": type_, "payload": payload or {}}))
        time.sleep(0.25)  # the host's own limit is 5 messages a second

    def wait_for(self, type_: str, timeout: float = 20) -> dict[str, Any]:
        deadline = time.monotonic() + timeout
        while (left := deadline - time.monotonic()) > 0:
            try:
                message = json.loads(self.ws.recv(timeout=left))
            except TimeoutError:
                break
            if message["type"] == "error":
                raise SmokeFailed(f"the server answered an error: {message['payload']['code']}")
            if message["type"] == type_:
                return dict(message["payload"])
        raise SmokeFailed(f"no {type_} within {timeout:.0f} s")

    def close(self) -> None:
        self._connection.__exit__(None, None, None)


def sign_in(api: httpx.Client, register: bool) -> str:
    """The host's access token (from the httpOnly cookie, sent back as Bearer)."""
    if register:
        email = f"smoke-{secrets.token_hex(4)}@example.com"
        password = secrets.token_urlsafe(18)
        response = api.post(
            "/auth/register",
            json={"email": email, "password": password, "display_name": "Smoke test"},
        )
    else:
        email = os.environ.get("SMOKE_EMAIL") or input("Host email: ").strip()
        password = os.environ.get("SMOKE_PASSWORD") or getpass.getpass("Password (hidden): ")
        response = api.post("/auth/login", json={"email": email, "password": password})
    check(response.status_code in {200, 201}, f"sign-in answered {response.status_code}")
    token = response.cookies.get("qn_access")
    check(bool(token), "sign-in set no qn_access cookie")
    api.cookies.clear()  # Bearer from here on: no CSRF token needed, no Secure-cookie issue
    return str(token)


def run(
    base: str, register: bool, behind_proxy: bool, origin: str | None = None, app: bool = True
) -> None:
    base = base.rstrip("/")
    parts = urlsplit(base)
    ws_base = ("wss" if parts.scheme == "https" else "ws") + f"://{parts.netloc}"
    proxy = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "203.0.113.7"}
    headers = proxy if behind_proxy else {}
    # The app's own origin: the server accepts sockets only from FRONTEND_ORIGIN.
    origin = origin or (f"https://{parts.netloc}" if behind_proxy else base)

    with httpx.Client(base_url=base, headers=headers, timeout=30) as site:
        for path in ("/health", "/ready"):
            response = site.get(path)
            check(response.status_code == 200, f"{path} answered {response.status_code}")
        step("/health and /ready answer 200")
        if app:
            page = site.get("/")
            check(page.status_code == 200, f"/ answered {page.status_code}")
            check('id="root"' in page.text, "/ is not the built app")
            worker = site.get("/sw.js")
            check(worker.status_code == 200, f"/sw.js answered {worker.status_code}")
            placeholders = ("self.__SHELL__", "'__VERSION__'")
            check(
                not any(p in worker.text for p in placeholders),
                "/sw.js was not filled by the build",
            )
            step("the built app and its service worker are served")
        else:
            print("  --  the built app is not checked (--no-app)")

    with httpx.Client(base_url=f"{base}/api", headers=headers, timeout=30) as api:
        token = sign_in(api, register)
        auth = {"Authorization": f"Bearer {token}"}
        step("the host signed in")

        title = f"Smoke test {datetime.now(UTC):%Y-%m-%d %H:%M} UTC"
        quiz = api.post("/quizzes", json={"title": title}, headers=auth).json()
        round_ = api.post(f"/quizzes/{quiz['id']}/rounds", json={"title": "Smoke"}, headers=auth)
        question = api.post(
            f"/rounds/{round_.json()['id']}/questions",
            json={"text": "Capital of Ukraine?", "correct_answer": CORRECT, "answer_time_sec": 60},
            headers=auth,
        )
        check(question.status_code == 201, f"creating the question answered {question.status_code}")
        game = api.post("/games", json={"quiz_id": quiz["id"]}, headers=auth)
        check(game.status_code == 201, f"creating the game answered {game.status_code}")
        code = game.json()["code"]
        game_id = game.json()["id"]
        step(f"quiz '{title}' and game {code} created")

        joined = api.post(f"/join/{code}", json={"name": "Smoke team"})
        check(joined.status_code == 201, f"joining answered {joined.status_code}")
        team = Socket(
            f"{ws_base}/ws/games/{code}?team_token={joined.json()['team_token']}", origin, headers
        )
        team.wait_for("snapshot")
        step("a team joined and connected")

        ticket = api.post("/auth/ws-ticket", json={"game_code": code}, headers=auth)
        check(ticket.status_code == 201, f"the WebSocket ticket answered {ticket.status_code}")
        host_url = f"{ws_base}/ws/games/{code}?ticket={ticket.json()['ticket']}"
        host = Socket(host_url, origin, headers)
        host.wait_for("snapshot")
        step("the host connected with a one-time ticket")

    try:
        host.send("host:start_game")
        started = team.wait_for("question_started")
        team.send("submit_answer", {"question_id": started["question"]["id"], "text": "kyiv"})
        team.wait_for("answer_accepted")
        step("the question started and the team's answer was accepted")
        host.send("host:close_question")
        host.wait_for("question_closed")
        host.send("host:open_review")
        review = host.wait_for("review_ready")
        check(len(review["groups"]) == 1, f"expected 1 answer group, got {len(review['groups'])}")
        host.send("host:judge", {"group_id": review["groups"][0]["id"], "is_correct": True})
        host.send("host:reveal_answer")
        revealed = team.wait_for("answer_revealed")
        check(revealed["correct_answer"] == CORRECT, "the revealed answer is wrong")
        check((revealed.get("your_answer") or {}).get("is_correct") is True, "not marked correct")
        step("reviewed, accepted and revealed")
        host.send("host:next")  # after the last question: the final
        final = team.wait_for("game_finished")
        scores = [row["score"] for row in final["leaderboard"]]
        check(scores == [1], f"final scores {scores}, expected [1]")
        step("the game finished with 1 point for the team")
    finally:
        team.close()
        host.close()

    with httpx.Client(base_url=f"{base}/api", headers=headers, timeout=30) as api:
        report = api.get(f"/games/{game_id}/report.csv", headers=auth)
        check(report.status_code == 200, f"the results table answered {report.status_code}")
        check("Smoke team" in report.text, "the results table has no row for the team")
        step("the results table (CSV) downloads")


def main() -> int:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--base", required=True, help="the site, e.g. http://localhost:8000")
    parser.add_argument("--register", action="store_true", help="use a throw-away host")
    parser.add_argument("--behind-proxy", action="store_true", help="add Render's proxy headers")
    parser.add_argument("--origin", help="the app's origin, if not the site itself")
    parser.add_argument("--no-app", action="store_true", help="an API-only server (dev compose)")
    args = parser.parse_args()
    print(f"Smoke game on {args.base}")
    try:
        run(args.base, args.register, args.behind_proxy, args.origin, app=not args.no_app)
    except (SmokeFailed, httpx.HTTPError, OSError, KeyError, ValueError) as error:
        print(f"SMOKE FAILED: {type(error).__name__}: {error}")
        return 1
    print("SMOKE OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
