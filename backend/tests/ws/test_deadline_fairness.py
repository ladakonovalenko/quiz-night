"""An answer is judged by when it REACHED the server, not by when its turn came.

Commands of one game run one at a time (the game lock). Under load an answer that arrived
in time can wait in that queue past the deadline; it must still count. Found by the load
test (docs/LOAD_TEST.md, "Lost answers"): at 150+ teams most rejected answers had reached
the server before the deadline.

The queue is simulated by a lock that lets time pass before it is acquired.
"""

import contextlib
from collections.abc import AsyncIterator
from typing import Any

from starlette.testclient import TestClient

from games.engine import commands as c
from games.engine.clock import FakeClock
from games.engine.commands import Actor
from games.models import Game
from tests.ws.helpers import host_url, receive_until, send, setup_game, snapshot, team_url


class SlowLock:
    """Wraps the game locks: the next `waits` acquisitions first let `seconds` pass, and
    run other commands (the question timer, the host) that win the race for the lock."""

    def __init__(self, hub: Any, clock: FakeClock) -> None:
        self.hub, self.clock, self.inner = hub, clock, hub.locks
        self.seconds = 0.0
        self.before: list[tuple[Actor, c.Command]] = []
        self.waits = 0

    @contextlib.asynccontextmanager
    async def acquire(self, game_id: int) -> AsyncIterator[None]:
        if self.waits:
            self.waits -= 1
            self.clock.advance(seconds=self.seconds)
            jumped, self.before = self.before, []
            for actor, command in jumped:  # these get the lock first
                await self.hub.handle(game_id, actor, command)
        async with self.inner.acquire(game_id):
            yield


def verdict(team: Any) -> dict:
    """The team's next answer_accepted / answer_rejected (other messages are skipped)."""
    for _ in range(20):
        msg = team.receive_json()
        if msg["type"] in ("answer_accepted", "answer_rejected"):
            return msg
    raise AssertionError("no verdict")


def slow_lock(tc: TestClient, clock: FakeClock) -> SlowLock:
    hub = tc.app.state.hub
    lock = SlowLock(hub, clock)
    hub.locks = lock
    return lock


def test_an_answer_that_arrived_in_time_counts_even_if_processed_late(
    tc: TestClient, clock: FakeClock
) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")

        clock.advance(seconds=29.5)  # half a second left when the answer arrives
        lock = slow_lock(tc, clock)
        lock.seconds, lock.waits = 1.0, 1  # ...and it waits a second for its turn
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        result = verdict(team)

    assert result == {"type": "answer_accepted", "payload": result["payload"]}, result
    with tc.websocket_connect(host_url(s)) as host:
        answers = snapshot(host)["host"]["answers"]
    assert [a["text"] for a in answers] == ["Франко"]


def test_an_answer_that_arrived_after_the_deadline_is_still_rejected(
    tc: TestClient, clock: FakeClock
) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")

        clock.advance(seconds=30.1)
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        assert receive_until(team, "answer_rejected")["reason"] == "time_is_up"


def test_an_in_time_answer_counts_even_if_the_timer_closed_the_question_first(
    tc: TestClient, clock: FakeClock
) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")

        clock.advance(seconds=29.5)
        lock = slow_lock(tc, clock)
        # While the answer waits, the timer gets the lock first and closes the question.
        lock.seconds, lock.waits = 1.0, 1
        lock.before = [(Actor.system(), c.Timeout(question_id=s.question_ids[0]))]
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        assert receive_until(team, "question_closed")["reason"] == "timer"
        result = verdict(team)
        assert result["type"] == "answer_accepted", result
        counts = [receive_until(host, "answers_count")["submitted"] for _ in range(2)]
        assert counts[-1] == 1, counts  # the question's start sent 0, the answer 1


def test_after_an_early_close_by_the_host_a_queued_later_answer_is_rejected(
    tc: TestClient, clock: FakeClock
) -> None:
    """The host closed the question at 10 s; an answer that arrived at 12 s is late even
    though the timer's deadline (30 s) is far away."""
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")
        clock.advance(seconds=10)
        send(host, "host:close_question")
        receive_until(team, "question_closed")

        clock.advance(seconds=2)
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        assert receive_until(team, "answer_rejected")["reason"] == "question_closed"


def test_an_answer_that_waited_past_the_review_is_rejected(
    tc: TestClient, clock: FakeClock
) -> None:
    """Once the host opened the review, the answers are fixed: nothing joins them later."""
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as team,
    ):
        snapshot(host)
        snapshot(team)
        send(host, "host:start_game")
        receive_until(team, "question_started")
        clock.advance(seconds=29.5)
        lock = slow_lock(tc, clock)
        lock.seconds, lock.waits = 1.0, 1
        lock.before = [
            (Actor.system(), c.Timeout(question_id=s.question_ids[0])),
            (Actor.host(Game.objects.get(id=s.game_id).host_id), c.OpenReview()),
        ]
        send(team, "submit_answer", {"question_id": s.question_ids[0], "text": "Франко"})
        result = verdict(team)
        assert result["type"] == "answer_rejected", result
        assert result["payload"]["reason"] == "question_closed"
        receive_until(host, "review_ready")
