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
        tc.websocket_connect(host_url(s, tc)) as host,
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
    with tc.websocket_connect(host_url(s, tc)) as host:
        answers = snapshot(host)["host"]["answers"]
    assert [a["text"] for a in answers] == ["Франко"]


def test_an_answer_that_arrived_after_the_deadline_is_still_rejected(
    tc: TestClient, clock: FakeClock
) -> None:
    s = setup_game(tc)
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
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
        tc.websocket_connect(host_url(s, tc)) as host,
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
        tc.websocket_connect(host_url(s, tc)) as host,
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
        tc.websocket_connect(host_url(s, tc)) as host,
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


# ---------- the review waits for answers that are still on their way (2 instances) ----------


def test_opening_the_review_waits_for_answers_still_in_flight(
    tc: TestClient, clock: FakeClock
) -> None:
    """Across instances the game lock is not first-come-first-served: the host's
    open_review could overtake an answer that arrived in time and is still waiting for
    the lock. The hub counts answers in flight per game; the review waits for them."""
    import asyncio
    from datetime import timedelta

    s = setup_game(tc)
    hub = tc.app.state.hub
    host = Actor.host(Game.objects.get(id=s.game_id).host_id)
    team = Actor.team(s.team_ids["Котики"])
    question = s.question_ids[0]

    async def scenario() -> list[str]:
        await hub.handle(s.game_id, host, c.StartGame())
        arrived = clock.now() + timedelta(seconds=29.5)
        clock.advance(seconds=30.2)
        await hub.handle(s.game_id, Actor.system(), c.Timeout(question_id=question))

        await hub.answer_arrived(s.game_id)  # read from a socket, not processed yet
        review = asyncio.create_task(hub.handle(s.game_id, host, c.OpenReview()))
        await asyncio.sleep(0.2)
        assert not review.done()  # waits for the answer instead of overtaking it

        answer = c.SubmitAnswer(question, "Франко", received_at=arrived)
        await hub.handle(s.game_id, team, answer)
        await hub.answer_done(s.game_id)
        await asyncio.wait_for(review, 5)
        state = await hub.store.get(s.game_id)
        return [g.representative for g in state.groups]

    assert tc.portal.call(scenario) == ["Франко"]


def test_the_review_does_not_wait_forever_for_a_lost_answer(
    tc: TestClient, clock: FakeClock, monkeypatch
) -> None:
    """A crashed instance never reports its answer done: the review opens after the cap."""
    import asyncio

    import realtime.hub as hub_module

    monkeypatch.setattr(hub_module, "REVIEW_WAITS_FOR_ANSWERS_S", 0.3)
    s = setup_game(tc)
    hub = tc.app.state.hub
    host = Actor.host(Game.objects.get(id=s.game_id).host_id)

    async def scenario() -> str:
        await hub.handle(s.game_id, host, c.StartGame())
        await hub.handle(s.game_id, host, c.CloseQuestion())
        await hub.answer_arrived(s.game_id)  # and never done
        await asyncio.wait_for(hub.handle(s.game_id, host, c.OpenReview()), 5)
        state = await hub.store.get(s.game_id)
        return state.phase.value

    assert tc.portal.call(scenario) == "review"
