"""Proves that two server instances behind a load balancer share one game.

    docker compose --profile scaling up --build      (web1 + web2 + nginx on :8080)
    python scripts/prove_scaling.py --api http://localhost:8080

The script opens the projector and a team phone through the load balancer until they
land on DIFFERENT instances (the X-Quiz-Instance header of the WebSocket handshake),
then the team answers. The projector must see the new answer count, although its own
instance never received the answer: the event went instance A -> Redis -> instance B.

Exit code 0 = proven, 1 = not proven (the reason is printed).
"""

import argparse
import asyncio
import json
import sys
import time
import uuid
from typing import Any

import httpx
import websockets

TRIES = 8  # round-robin alternates, so two different instances come up quickly


def ws_url(api: str, path: str) -> str:
    return api.replace("https://", "wss://").replace("http://", "ws://") + path


async def open_socket(api: str, path: str) -> tuple[Any, str]:
    ws = await websockets.connect(ws_url(api, path), open_timeout=10)
    response = ws.response
    instance = response.headers.get("x-quiz-instance", "?") if response else "?"
    return ws, instance


async def next_message(ws: Any, type_: str, wait_s: float = 5.0) -> dict[str, Any]:
    deadline = time.monotonic() + wait_s
    while time.monotonic() < deadline:
        raw = await asyncio.wait_for(ws.recv(), deadline - time.monotonic())
        data = json.loads(raw)
        if data["type"] == type_:
            payload: dict[str, Any] = data["payload"]
            return payload
    raise TimeoutError(type_)


def setup_game(api: str) -> tuple[str, str, str, str]:
    """A host, a one-question quiz, a game and one team: code, screen, team and host tokens."""
    with httpx.Client(base_url=api, timeout=15) as client:
        email = f"scaling-{uuid.uuid4().hex[:8]}@example.com"
        reg = client.post(
            "/auth/register",
            json={"email": email, "password": "scaling-demo-1", "display_name": "Scaling"},
        )
        reg.raise_for_status()
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        quiz = client.post("/quizzes", json={"title": "Scaling demo"}, headers=headers).json()
        round_ = client.post(
            f"/quizzes/{quiz['id']}/rounds", json={"title": "R1"}, headers=headers
        ).json()
        client.post(
            f"/rounds/{round_['id']}/questions",
            json={"text": "2 + 2?", "correct_answer": "4", "answer_time_sec": 60},
            headers=headers,
        ).raise_for_status()
        game = client.post("/games", json={"quiz_id": quiz["id"]}, headers=headers).json()
        team = client.post(f"/join/{game['code']}", json={"name": "Котики"}).json()
        token = headers["Authorization"].split()[1]
    return game["code"], game["screen_token"], team["team_token"], token


async def prove(api: str) -> bool:
    code, screen_token, team_token, host_token = setup_game(api)
    screen, screen_at = await open_socket(api, f"/ws/games/{code}?screen_token={screen_token}")
    await next_message(screen, "snapshot")
    phone = None
    phone_at = screen_at
    for _ in range(TRIES):
        candidate, phone_at = await open_socket(api, f"/ws/games/{code}?team_token={team_token}")
        if phone_at != screen_at:
            phone = candidate
            break
        await candidate.close()
    if phone is None:
        print(f"FAIL: every connection landed on {screen_at!r}; is there a second instance?")
        return False
    await next_message(phone, "snapshot")
    print(f"projector on {screen_at}, team phone on {phone_at}")

    host, _host_at = await open_socket(api, f"/ws/games/{code}?token={host_token}")
    await next_message(host, "snapshot")
    await host.send(json.dumps({"type": "host:start_game", "payload": {}}))
    question = (await next_message(phone, "question_started"))["question"]
    await next_message(screen, "answers_count")  # 0 of 1, at the start

    await phone.send(
        json.dumps(
            {"type": "submit_answer", "payload": {"question_id": question["id"], "text": "4"}}
        )
    )
    accepted = await next_message(phone, "answer_accepted")
    count = await next_message(screen, "answers_count")
    for ws in (screen, phone, host):
        await ws.close()

    ok = accepted["text"] == "4" and count == {"submitted": 1, "total": 1}
    print(
        f"answer sent to {phone_at}; the projector on {screen_at} shows {count} -> "
        + ("PROVEN" if ok else "NOT PROVEN")
    )
    return ok


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--api", default="http://localhost:8080", help="load balancer URL")
    args = parser.parse_args()
    try:
        return 0 if asyncio.run(prove(args.api.rstrip("/"))) else 1
    except (httpx.HTTPError, OSError, TimeoutError) as error:
        print(f"FAIL: {type(error).__name__}: {error}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
