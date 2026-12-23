"""Submitting answers: the deadline boundary, validation, re-submission."""

import dataclasses
from datetime import timedelta

import pytest

from games.engine import commands as c
from games.engine.commands import Actor
from games.engine.errors import EngineError, ErrorCode
from games.engine.state import Phase
from tests.engine.helpers import SYSTEM, TEAM_A, TEAM_B, Game, question

# ---------- the deadline ----------


@pytest.fixture
def active() -> Game:
    """Question 11 is active, 30 seconds to answer."""
    return Game().drive_to(Phase.QUESTION_ACTIVE)


def test_deadline_is_start_plus_answer_time(active: Game) -> None:
    assert active.state.question_started_at == active.clock.now()
    assert (active.state.question_ends_at - active.state.question_started_at).total_seconds() == 30


def test_answer_one_millisecond_before_deadline_is_accepted(active: Game) -> None:
    active.clock.advance(seconds=30, milliseconds=-1)

    result = active.answer(TEAM_A, "Франко")

    assert result.messages[0].type == "answer_accepted"
    assert TEAM_A in active.state.answers[11]


def test_answer_exactly_at_deadline_is_rejected(active: Game) -> None:
    active.clock.advance(seconds=30)

    with pytest.raises(EngineError) as error:
        active.answer(TEAM_A, "Франко")

    assert error.value.code == ErrorCode.TIME_IS_UP


def test_answer_one_millisecond_after_deadline_is_rejected_even_before_timer_fires(
    active: Game,
) -> None:
    active.clock.advance(seconds=30, milliseconds=1)
    # The phase is still QUESTION_ACTIVE: the timer task has not run yet.
    assert active.state.phase == Phase.QUESTION_ACTIVE

    with pytest.raises(EngineError) as error:
        active.answer(TEAM_A, "Франко")

    assert error.value.code == ErrorCode.TIME_IS_UP
    assert active.state.answers[11] == {}


def test_answer_after_close_is_rejected(active: Game) -> None:
    active.send(c.CloseQuestion())

    with pytest.raises(EngineError) as error:
        active.answer(TEAM_A, "Франко")

    assert error.value.code == ErrorCode.QUESTION_CLOSED


# ---------- judged by arrival time (an answer may wait for its turn) ----------


def _queued(game: Game, team_id: int, arrived_s: float) -> c.SubmitAnswer:
    """An answer that reached the server `arrived_s` seconds after the question started."""
    question = game.state.current_question
    assert question is not None and game.state.question_started_at is not None
    arrived = game.state.question_started_at + timedelta(seconds=arrived_s)
    return c.SubmitAnswer(question.id, "Франко", received_at=arrived)


def test_answer_that_arrived_in_time_but_got_its_turn_late_is_accepted(active: Game) -> None:
    command = _queued(active, TEAM_A, arrived_s=29.5)
    active.clock.advance(seconds=31)

    result = active.send(command, Actor.team(TEAM_A))

    assert result.messages[0].type == "answer_accepted"
    assert active.state.answers[11][TEAM_A].submitted_at == command.received_at


def test_answer_that_arrived_after_the_deadline_is_rejected_whatever_its_turn(
    active: Game,
) -> None:
    command = _queued(active, TEAM_A, arrived_s=30)
    active.clock.advance(seconds=30)

    with pytest.raises(EngineError) as error:
        active.send(command, Actor.team(TEAM_A))

    assert error.value.code == ErrorCode.TIME_IS_UP


def test_arrival_time_after_now_is_not_trusted(active: Game) -> None:
    """received_at is stamped by the server; a value from the future is clamped to now."""
    command = _queued(active, TEAM_A, arrived_s=10)
    active.clock.advance(seconds=31)  # now is past the deadline; "arrived" can't be later
    future = dataclasses.replace(command, received_at=active.clock.now() + timedelta(hours=1))

    with pytest.raises(EngineError) as error:
        active.send(future, Actor.team(TEAM_A))

    assert error.value.code == ErrorCode.TIME_IS_UP


def test_timer_closed_while_the_answer_waited_it_still_counts(active: Game) -> None:
    command = _queued(active, TEAM_A, arrived_s=29.9)
    active.clock.advance(seconds=30.2)
    active.send(c.Timeout(11), SYSTEM)  # the timer got the lock first

    result = active.send(command, Actor.team(TEAM_A))

    assert active.state.phase == Phase.QUESTION_CLOSED
    assert result.messages[0].type == "answer_accepted"


def test_host_closed_early_an_answer_that_arrived_after_the_close_is_rejected(
    active: Game,
) -> None:
    active.clock.advance(seconds=10)
    active.send(c.CloseQuestion())
    command = _queued(active, TEAM_A, arrived_s=10.5)  # before ends_at, after the close

    with pytest.raises(EngineError) as error:
        active.send(command, Actor.team(TEAM_A))

    assert error.value.code == ErrorCode.QUESTION_CLOSED


def test_host_closed_early_an_answer_that_arrived_before_the_close_counts(
    active: Game,
) -> None:
    command = _queued(active, TEAM_A, arrived_s=9.5)
    active.clock.advance(seconds=10)
    active.send(c.CloseQuestion())

    assert active.send(command, Actor.team(TEAM_A)).messages[0].type == "answer_accepted"


def test_after_the_review_opened_nothing_joins_the_answers(active: Game) -> None:
    command = _queued(active, TEAM_A, arrived_s=29.9)
    active.clock.advance(seconds=30.2)
    active.send(c.Timeout(11), SYSTEM)
    active.send(c.OpenReview())

    with pytest.raises(EngineError) as error:
        active.send(command, Actor.team(TEAM_A))

    assert error.value.code == ErrorCode.QUESTION_CLOSED


def test_close_time_unknown_after_a_rebuild_refuses_queued_answers(active: Game) -> None:
    """A game rebuilt from Postgres after the close does not know when it closed."""
    command = _queued(active, TEAM_A, arrived_s=29.9)
    active.clock.advance(seconds=30.2)
    active.send(c.Timeout(11), SYSTEM)
    active.state.question_closed_at = None

    with pytest.raises(EngineError) as error:
        active.send(command, Actor.team(TEAM_A))

    assert error.value.code == ErrorCode.QUESTION_CLOSED


# ---------- the timer ----------


def test_timer_closes_the_question(active: Game) -> None:
    active.clock.advance(seconds=30)

    result = active.send(c.Timeout(11), SYSTEM)

    assert active.state.phase == Phase.QUESTION_CLOSED
    assert [m.type for m in result.messages] == ["question_closed"]
    assert result.messages[0].payload == {"question_id": 11, "reason": "timer"}


def test_timer_that_fires_too_early_changes_nothing(active: Game) -> None:
    active.clock.advance(seconds=29)
    version = active.state.version

    result = active.send(c.Timeout(11), SYSTEM)

    assert active.state.phase == Phase.QUESTION_ACTIVE
    assert result.messages == ()
    assert active.state.version == version


def test_stale_timer_of_previous_question_does_not_close_the_next_one() -> None:
    game = Game().drive_to(Phase.ANSWER_REVEALED)
    game.send(c.Next())  # question 12 is active now
    game.clock.advance(seconds=60)  # long after question 11 would have ended

    result = game.send(c.Timeout(11), SYSTEM)  # the old timer finally fires

    assert game.state.phase == Phase.QUESTION_ACTIVE
    assert game.state.current_question.id == 12
    assert result.messages == ()


def test_timer_after_host_closed_early_is_ignored(active: Game) -> None:
    active.send(c.CloseQuestion())
    active.clock.advance(seconds=30)

    result = active.send(c.Timeout(11), SYSTEM)

    assert active.state.phase == Phase.QUESTION_CLOSED
    assert result.messages == ()


# ---------- validation ----------


@pytest.mark.parametrize(
    ("text", "code"),
    [
        ("", ErrorCode.EMPTY_ANSWER),
        ("   \n\t ", ErrorCode.EMPTY_ANSWER),
        ("я" * 201, ErrorCode.ANSWER_TOO_LONG),
    ],
    ids=["empty", "whitespace", "too-long"],
)
def test_invalid_answer_text(active: Game, text: str, code: ErrorCode) -> None:
    with pytest.raises(EngineError) as error:
        active.answer(TEAM_A, text)

    assert error.value.code == code


def test_answer_of_exactly_200_chars_is_fine(active: Game) -> None:
    active.answer(TEAM_A, "я" * 200)

    assert len(active.state.answers[11][TEAM_A].raw_text) == 200


def test_empty_answer_keeps_the_previous_one(active: Game) -> None:
    active.answer(TEAM_A, "Франко")

    with pytest.raises(EngineError):
        active.answer(TEAM_A, "   ")

    assert active.state.answers[11][TEAM_A].raw_text == "Франко"


def test_answer_for_another_question_is_rejected(active: Game) -> None:
    with pytest.raises(EngineError) as error:
        active.send(c.SubmitAnswer(12, "Франко"), Actor.team(TEAM_A))

    assert error.value.code == ErrorCode.WRONG_QUESTION


def test_unknown_team_cannot_answer(active: Game) -> None:
    with pytest.raises(EngineError) as error:
        active.send(c.SubmitAnswer(11, "Франко"), Actor.team(999))

    assert error.value.code == ErrorCode.UNKNOWN_TEAM


# ---------- storing ----------


def test_answer_is_stored_trimmed_and_normalized(active: Game) -> None:
    active.answer(TEAM_A, "  І.   Франко!  ")

    stored = active.state.answers[11][TEAM_A]
    # raw keeps what the team typed (only spaces are tidied); normalized is for comparing.
    assert stored.raw_text == "І. Франко!"
    assert stored.normalized_text == "і франко"
    assert stored.submitted_at == active.clock.now()
    assert stored.is_correct is None


def test_resubmission_replaces_the_answer_and_does_not_double_count(active: Game) -> None:
    first = active.answer(TEAM_A, "Шевченко")
    active.clock.advance(seconds=5)
    second = active.answer(TEAM_A, "Франко")

    assert active.state.answers[11][TEAM_A].raw_text == "Франко"
    assert len(active.state.answers[11]) == 1
    assert [m.type for m in first.messages] == ["answer_accepted", "answers_count"]
    # A changed answer does not move the counter, so no answers_count message.
    assert [m.type for m in second.messages] == ["answer_accepted"]
    assert second.messages[0].payload["updated"] is True


def test_answers_count_goes_to_host_and_screen_only(active: Game) -> None:
    result = active.answer(TEAM_A, "Франко")

    accepted, count = result.messages
    assert accepted.audience.team_id == TEAM_A
    assert count.payload == {"submitted": 1, "total": 2}
    assert {r.value for r in count.audience.roles} == {"host", "screen"}


def test_answer_time_comes_from_the_question() -> None:
    from tests.engine.helpers import make_state

    game = Game(make_state(questions=[question(11, seconds=7)]))
    game.send(c.StartGame())

    result = game.last
    started = result.messages[0]
    assert started.payload["remaining_ms"] == 7000
    assert started.payload["ends_at"] - started.payload["server_now"] == 7000


def test_question_started_never_contains_the_correct_answer(active: Game) -> None:
    game = Game()
    result = game.send(c.StartGame())

    started = next(m for m in result.messages if m.type == "question_started")
    assert "correct_answer" not in str(started.payload)
    assert "Секретна" not in str(started.payload)
    assert set(started.payload["question"]) == {
        "id", "number", "total", "round", "number_in_round", "text", "points", "answer_time_sec",
    }  # fmt: skip


def test_two_teams_answer_independently(active: Game) -> None:
    active.answer(TEAM_A, "Франко")
    active.answer(TEAM_B, "Шевченко")

    assert {tid: a.raw_text for tid, a in active.state.answers[11].items()} == {
        TEAM_A: "Франко",
        TEAM_B: "Шевченко",
    }
