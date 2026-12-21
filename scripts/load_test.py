"""Load test: N teams answer at the very end of a question.

Scenario
    1. A host, a quiz with one question and a game are created through the REST API.
    2. N teams join and open WebSocket connections (spread over --api URLs, so several
       server instances can be tested: their messages must travel through Redis).
    3. The host starts the question. Every team waits until `--before` seconds are left
       and sends its answer at that moment - the worst realistic burst.
    4. The host closes the question.

Report
    - accepted answers (share of N) and rejection reasons;
    - answer round trip (send -> answer_accepted), p50 / p95 / max;
    - broadcast latency of question_started and question_closed to all N teams
      (host sends -> team receives), p50 / p95 / max.

Usage (servers must allow N joins per minute from one IP):
    $env:REST_JOIN_PER_MINUTE=1000; uvicorn app.main:app --port 8000
    python scripts/load_test.py --teams 30
    python scripts/load_test.py --teams 30 --api http://localhost:8000,http://localhost:8001

Requires: httpx and websockets (in backend/requirements-dev.txt).
"""

import argparse
import asyncio
import json
import math
import sys
import time
import uuid
from dataclasses import dataclass, field

import httpx
import websockets

# ---------- statistics ----------


def percentile(values: list[float], p: float) -> float:
    """Nearest-rank percentile: the smallest value with at least p% of values <= it."""
    if not values:
        return math.nan
    ordered = sorted(values)
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]


def summary(values_ms: list[float]) -> str:
    if not values_ms:
        return "no data"
    return (
        f"p50 {percentile(values_ms, 50):7.1f} ms   p95 {percentile(values_ms, 95):7.1f} ms   "
        f"max {max(values_ms):7.1f} ms   (n={len(values_ms)})"
    )


# ---------- setup through REST ----------


@dataclass
class Setup:
    host_token: str
    code: str
    question_id: int
    teams: list[dict] = field(default_factory=list)


def ws_url(api: str) -> str:
    return api.replace("https://", "wss://").replace("http://", "ws://")


async def setup(api: str, teams: int, question_time: int) -> Setup:
    async with httpx.AsyncClient(base_url=api, timeout=30) as client:
        email = f"load-{uuid.uuid4().hex[:8]}@example.com"
        reg = await client.post(
            "/auth/register",
            json={
                "email": email,
                "password": "load-test-password",
                "display_name": "Load test",
            },
        )
        reg.raise_for_status()
        headers = {"Authorization": f"Bearer {reg.json()['access_token']}"}
        quiz = await client.post(
            "/quizzes",
            json={"title": "Load test", "default_answer_time_sec": question_time},
            headers=headers,
        )
        round_ = await client.post(
            f"/quizzes/{quiz.json()['id']}/rounds", json={"title": "R"}, headers=headers
        )
        question = await client.post(
            f"/rounds/{round_.json()['id']}/questions",
            json={"text": "Хто написав «Каменярів»?", "correct_answer": "Іван Франко"},
            headers=headers,
        )
        game = await client.post("/games", json={"quiz_id": quiz.json()["id"]}, headers=headers)
        game.raise_for_status()

        result = Setup(headers["Authorization"][7:], game.json()["code"], question.json()["id"])
        for i in range(teams):
            joined = await client.post(f"/join/{result.code}", json={"name": f"Команда {i + 1}"})
            if joined.status_code == 429:
                sys.exit("Join rate limit hit: start the server with REST_JOIN_PER_MINUTE=1000")
            joined.raise_for_status()
            result.teams.append(joined.json())
        return result


# ---------- one team ----------


@dataclass
class TeamResult:
    accepted: bool = False
    reason: str | None = None
    answer_rtt_ms: float | None = None
    started_at: float | None = None  # perf_counter when question_started arrived
    closed_at: float | None = None


async def receive(ws, wanted: set[str]) -> tuple[dict, float]:
    while True:
        message = json.loads(await ws.recv())
        if message["type"] in wanted:
            return message, time.perf_counter()


async def play_team(url: str, setup_: Setup, before: float, ready: asyncio.Barrier) -> TeamResult:
    result = TeamResult()
    async with websockets.connect(url, max_queue=None) as ws:
        await receive(ws, {"snapshot"})
        await ready.wait()

        started, result.started_at = await receive(ws, {"question_started"})
        # Answer when `before` seconds are left, counted from the moment the question arrived.
        send_at = result.started_at + started["payload"]["remaining_ms"] / 1000 - before
        await asyncio.sleep(max(0.0, send_at - time.perf_counter()))

        sent = time.perf_counter()
        await ws.send(
            json.dumps(
                {
                    "type": "submit_answer",
                    "payload": {"question_id": setup_.question_id, "text": "Франко"},
                }
            )
        )
        reply, received = await receive(ws, {"answer_accepted", "answer_rejected", "error"})
        result.accepted = reply["type"] == "answer_accepted"
        result.reason = (
            None
            if result.accepted
            else reply["payload"].get("reason") or reply["payload"].get("code")
        )
        result.answer_rtt_ms = (received - sent) * 1000

        _, result.closed_at = await receive(ws, {"question_closed"})
    return result


# ---------- the whole run ----------


async def run(apis: list[str], teams: int, before: float, question_time: int) -> dict:
    s = await setup(apis[0], teams, question_time)
    ready = asyncio.Barrier(teams + 1)

    team_tasks = [
        asyncio.create_task(
            play_team(
                f"{ws_url(apis[i % len(apis)])}/ws/games/{s.code}?team_token={t['team_token']}",
                s,
                before,
                ready,
            )
        )
        for i, t in enumerate(s.teams)
    ]

    async with websockets.connect(
        f"{ws_url(apis[0])}/ws/games/{s.code}?token={s.host_token}", max_queue=None
    ) as host:
        await receive(host, {"snapshot"})
        await ready.wait()  # every team is connected and has its snapshot
        await asyncio.sleep(0.2)

        start_sent = time.perf_counter()
        await host.send(json.dumps({"type": "host:start_game", "payload": {}}))

        # Close shortly after the last answers are due.
        await asyncio.sleep(question_time - before + 1.0)
        close_sent = time.perf_counter()
        await host.send(json.dumps({"type": "host:close_question", "payload": {}}))
        results = await asyncio.gather(*team_tasks)

    rejected: dict[str, int] = {}
    for r in results:
        if not r.accepted:
            rejected[r.reason or "?"] = rejected.get(r.reason or "?", 0) + 1

    return {
        "teams": teams,
        "instances": len(apis),
        "answer_seconds_before_deadline": before,
        "accepted": sum(r.accepted for r in results),
        "rejected": rejected,
        "answer_rtt_ms": [r.answer_rtt_ms for r in results if r.answer_rtt_ms is not None],
        "start_broadcast_ms": [(r.started_at - start_sent) * 1000 for r in results if r.started_at],
        "close_broadcast_ms": [(r.closed_at - close_sent) * 1000 for r in results if r.closed_at],
    }


def print_report(report: dict) -> None:
    n = report["teams"]
    accepted = report["accepted"]
    print()
    print("=" * 78)
    print(f" Load test: {n} teams, {report['instances']} server instance(s), "
          f"answers {report['answer_seconds_before_deadline']} s before the deadline")  # fmt: skip
    print("=" * 78)
    print(f" Accepted answers      {accepted}/{n}  ({accepted / n:.0%})")
    print(f" Rejected              {report['rejected'] or 'none'}")
    print(f" Answer round trip     {summary(report['answer_rtt_ms'])}")
    print(f" question_started fan-out  {summary(report['start_broadcast_ms'])}")
    print(f" question_closed  fan-out  {summary(report['close_broadcast_ms'])}")
    print("=" * 78)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--api", default="http://localhost:8000", help="comma-separated API URLs")
    parser.add_argument("--teams", type=int, default=30)
    parser.add_argument("--before", type=float, default=2.0, help="seconds before the deadline")
    parser.add_argument(
        "--question-time", type=int, default=8, help="answer time in seconds (>= 5)"
    )
    parser.add_argument("--json", help="also write the raw report to this file")
    args = parser.parse_args()

    apis = [a.strip().rstrip("/") for a in args.api.split(",") if a.strip()]
    report = asyncio.run(run(apis, args.teams, args.before, args.question_time))
    print_report(report)
    if args.json:
        with open(args.json, "w", encoding="utf-8") as file:
            json.dump(report, file, ensure_ascii=False, indent=2)


if __name__ == "__main__":
    main()
