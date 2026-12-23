"""Failures after a change is committed, and timers that must not give up (hardening).

Each test reproduces one accident: Redis failing between the commit and the save,
a stale copy in the store, a dead instance holding the timer claim, a failing close.
"""

import pytest
from redis import Redis as SyncRedis
from starlette.testclient import TestClient

from common.app_settings import AppSettings as Settings
from games.engine.clock import FakeClock
from realtime.redis_store import game_key
from tests.conftest import TEST_REDIS_URL
from tests.ws.conftest import ManualSleeper
from tests.ws.helpers import (
    host_url,
    load_state_from_db,
    receive_until,
    screen_url,
    send,
    setup_game,
    snapshot,
    team_url,
)
from tests.ws.test_cursor import assert_db_matches_live


def live_phase(tc: TestClient, game_id: int) -> str:
    state = tc.portal.call(tc.app.state.hub.store.get, game_id)  # type: ignore[attr-defined]
    return state.phase.value if state else "not loaded"


@pytest.mark.parametrize("backend", ["memory"], indirect=True)
def test_a_save_that_fails_after_the_commit_loses_nothing(
    tc: TestClient, settings: Settings
) -> None:
    s = setup_game(tc)
    q1 = s.question_ids[0]
    store = tc.app.state.hub.store  # type: ignore[attr-defined]
    real_save, failures = store.save, []

    async def save_fails_once(state):
        if not failures:
            failures.append(state.version)
            raise ConnectionError("Redis went away for a moment")
        await real_save(state)

    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(screen_url(s)) as screen,
        tc.websocket_connect(team_url(s, "Котики")) as cats,
        tc.websocket_connect(team_url(s, "Сови")) as owls,
    ):
        for ws in (host, screen, cats, owls):
            snapshot(ws)
        send(host, "host:start_game")
        receive_until(screen, "answers_count")

        store.save = save_fails_once
        send(cats, "submit_answer", {"question_id": q1, "text": "Франко"})
        # Postgres has the answer, so the team is told so and the room sees the count.
        assert receive_until(cats, "answer_accepted")["text"] == "Франко"
        assert receive_until(screen, "answers_count")["submitted"] == 1
        assert failures, "the failing save was not reached"

        # The store dropped its old copy; the next command rebuilds from Postgres.
        send(owls, "submit_answer", {"question_id": q1, "text": "Шевченко"})
        receive_until(owls, "answer_accepted")
        assert receive_until(screen, "answers_count")["submitted"] == 2
        assert_db_matches_live(tc, settings, s, "after a failed save")


@pytest.mark.parametrize("backend", ["memory"], indirect=True)
def test_a_store_behind_postgres_is_replaced_instead_of_blocking_the_game(
    tc: TestClient, settings: Settings
) -> None:
    """Without recovery the version check would refuse every command from now on."""
    s = setup_game(tc)
    q1 = s.question_ids[0]
    store = tc.app.state.hub.store  # type: ignore[attr-defined]
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as cats,
        tc.websocket_connect(team_url(s, "Сови")) as owls,
    ):
        for ws in (host, cats, owls):
            snapshot(ws)
        send(host, "host:start_game")
        receive_until(cats, "question_started")
        stale = tc.portal.call(store.get, s.game_id)

        send(cats, "submit_answer", {"question_id": q1, "text": "Франко"})
        receive_until(cats, "answer_accepted")
        tc.portal.call(store.save, stale)  # the store now has an older copy than Postgres

        send(owls, "submit_answer", {"question_id": q1, "text": "Шевченко"})
        assert receive_until(owls, "answer_accepted")["text"] == "Шевченко"

    rebuilt = load_state_from_db(settings, s.game_id)
    texts = {a.raw_text for a in rebuilt.answers[q1].values()}
    assert texts == {"Франко", "Шевченко"}  # the first answer was not lost either
    assert_db_matches_live(tc, settings, s, "after replacing the stale copy")


@pytest.mark.parametrize("backend", ["memory"], indirect=True)
def test_a_timer_that_fails_to_close_tries_again(
    tc: TestClient, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    s = setup_game(tc)
    hub = tc.app.state.hub  # type: ignore[attr-defined]
    real_handle, failures = hub.handle, []

    async def first_timeout_fails(game_id, actor, command):
        if type(command).__name__ == "Timeout" and not failures:
            failures.append(command)
            raise ConnectionError("database hiccup")
        await real_handle(game_id, actor, command)

    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")
        hub.handle = first_timeout_fails

        clock.advance(seconds=30)
        sleeper.release()  # deadline: the close fails
        sleeper.wait_for_sleepers()  # the timer waits TIMER_RETRY_SECONDS
        sleeper.release()  # ...and tries again
        assert receive_until(host, "question_closed")["reason"] == "timer"
    assert len(failures) == 1


@pytest.mark.parametrize("backend", ["redis"], indirect=True)
def test_a_question_closes_even_if_the_instance_that_claimed_it_died(
    tc: TestClient, backend, clock: FakeClock, sleeper: ManualSleeper
) -> None:
    """Before: the claim lived 10 minutes and the other instances gave up, so the
    question stayed open until the host closed it by hand."""
    s = setup_game(tc)
    q1 = s.question_ids[0]
    redis = SyncRedis.from_url(TEST_REDIS_URL)
    claim = game_key(backend["redis_prefix"], s.game_id, f"timeout:{q1}")
    try:
        with (
            tc.websocket_connect(screen_url(s)) as screen,
            tc.websocket_connect(host_url(s, tc)) as host,
        ):
            snapshot(screen)
            snapshot(host)
            send(host, "host:start_game")
            receive_until(screen, "question_started")

            redis.set(claim, "1")  # another instance claimed the close... and died
            clock.advance(seconds=30)
            sleeper.release()
            sleeper.wait_for_sleepers()  # our timer looked, saw the claim, went to sleep
            assert live_phase(tc, s.game_id) == "question_active"

            redis.delete(claim)  # the dead instance's claim expired
            sleeper.release()
            assert receive_until(screen, "question_closed")["reason"] == "timer"
    finally:
        redis.close()


@pytest.mark.parametrize("backend", ["redis"], indirect=True)
def test_timer_claim_expires_within_seconds(tc: TestClient, backend) -> None:
    from realtime.redis_store import TIMER_CLAIM_TTL_MS, RedisTimerClaims

    redis = SyncRedis.from_url(TEST_REDIS_URL)
    try:
        claims = RedisTimerClaims(tc.app.state.redis, backend["redis_prefix"])  # type: ignore[attr-defined]
        assert tc.portal.call(claims.claim, 1, 2) is True
        assert tc.portal.call(claims.claim, 1, 2) is False  # one closer at a time
        ttl = redis.pttl(game_key(backend["redis_prefix"], 1, "timeout:2"))
        assert 0 < ttl <= TIMER_CLAIM_TTL_MS <= 10_000
    finally:
        redis.close()


# ---------- edge cases checked by hand in the re-audit, now tests ----------


def test_two_tabs_of_one_team_answering_at_once_keep_one_answer(
    tc: TestClient, settings: Settings
) -> None:
    """Both tabs send at the same moment: the game lock runs them one after another,
    the database keeps one row (the last answer), and both tabs hear about both."""
    s = setup_game(tc)
    q1 = s.question_ids[0]
    with (
        tc.websocket_connect(host_url(s, tc)) as host,
        tc.websocket_connect(team_url(s, "Котики")) as phone,
        tc.websocket_connect(team_url(s, "Котики")) as tablet,
    ):
        for ws in (host, phone, tablet):
            snapshot(ws)
        send(host, "host:start_game")
        receive_until(phone, "question_started")
        receive_until(tablet, "question_started")

        send(phone, "submit_answer", {"question_id": q1, "text": "Франко"})
        send(tablet, "submit_answer", {"question_id": q1, "text": "Шевченко"})

        acks = [receive_until(phone, "answer_accepted") for _ in range(2)]
        assert [a["text"] for a in acks] == [
            receive_until(tablet, "answer_accepted")["text"] for _ in range(2)
        ]  # both tabs saw the same two acks, in the same order

    stored = load_state_from_db(settings, s.game_id).answers[q1]
    assert len(stored) == 1
    assert stored[s.team_ids["Котики"]].raw_text == acks[-1]["text"]  # the last one wins
    assert acks[-1]["updated"] is True


def test_closing_a_question_by_hand_stops_its_timer(tc: TestClient) -> None:
    s = setup_game(tc)
    timers = tc.app.state.hub._timers  # type: ignore[attr-defined]
    with tc.websocket_connect(host_url(s, tc)) as host:
        snapshot(host)
        send(host, "host:start_game")
        receive_until(host, "question_started")
        _, task = timers[s.game_id]

        send(host, "host:close_question")
        receive_until(host, "question_closed")

        assert s.game_id not in timers
        assert task.cancelling() or task.cancelled()  # asked to stop (or already stopped)
