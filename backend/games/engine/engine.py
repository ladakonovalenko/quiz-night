"""The game engine: (state, command, actor, now) -> (new state, messages).

Pure Python: no FastAPI, no database, no Redis, no clock of its own.
The input state is never modified; a rejected command raises EngineError.
"""

import copy
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta

from common import limits
from games.engine import commands as c
from games.engine.commands import Actor
from games.engine.errors import EngineError, ErrorCode, expect_type, require
from games.engine.grouping import AnswerInput, group_answers
from games.engine.messages import (
    Audience,
    Outgoing,
    answers_count,
    current_public_question,
    groups_payload,
    standings_payload,
    timer_payload,
)
from games.engine.normalize import normalize_answer
from games.engine.scoring import leaderboard_now, revealed_scores, team_scores
from games.engine.state import AnswerState, GameState, Phase, QuestionData, Role, TeamState
from games.engine.transitions import RULES


@dataclass(frozen=True)
class Result:
    state: GameState
    messages: tuple[Outgoing, ...]


Handler = Callable[[GameState, object, Actor, datetime], list[Outgoing]]


# ---------- entry point ----------


def apply(state: GameState, command: c.Command, actor: Actor, now: datetime) -> Result:
    _check_allowed(state, command, actor)

    # Work on a copy: if a handler raises halfway, the original is untouched.
    new_state = copy.deepcopy(state)
    handler = HANDLERS[type(command)]
    messages = handler(new_state, command, actor, now)

    if new_state == state:  # e.g. a stale timer: nothing happened
        return Result(state, tuple(messages))
    new_state.version = state.version + 1
    return Result(new_state, tuple(messages))


def _check_allowed(state: GameState, command: c.Command, actor: Actor) -> None:
    rule = RULES[type(command)]
    name = type(command).__name__

    if actor.role not in rule.roles:
        raise EngineError(ErrorCode.FORBIDDEN, f"Role '{actor.role}' cannot send {name}")
    if actor.role == Role.HOST and actor.host_id != state.host_id:
        raise EngineError(ErrorCode.NOT_OWNER, "Only the host of this game can control it")
    if state.phase not in rule.phases:
        raise EngineError(rule.wrong_phase, f"{name} is not allowed in phase '{state.phase}'")


# ---------- helpers ----------


def _current(state: GameState) -> QuestionData:
    # Phase rules guarantee a current question here.
    return require(state.current_question, "current question")


def _start_question(state: GameState, index: int, now: datetime) -> list[Outgoing]:
    state.question_index = index
    question = _current(state)
    state.phase = Phase.QUESTION_ACTIVE
    state.question_started_at = now
    state.question_ends_at = now + timedelta(seconds=question.answer_time_sec)
    state.question_closed_at = None
    state.groups = ()
    state.answers_for(question.id)

    return [
        Outgoing(
            Audience.everyone(),
            "question_started",
            {"question": current_public_question(state), **timer_payload(state, now)},
        ),
        Outgoing(Audience.host_and_screen(), "answers_count", answers_count(state)),
    ]


def _close_question(state: GameState, reason: str, now: datetime) -> list[Outgoing]:
    state.phase = Phase.QUESTION_CLOSED
    state.question_closed_at = now
    return [
        Outgoing(
            Audience.everyone(),
            "question_closed",
            {"question_id": _current(state).id, "reason": reason},
        )
    ]


def _finish(state: GameState) -> list[Outgoing]:
    state.leaderboard = leaderboard_now(state)
    state.last_shown_scores = team_scores(state)
    state.phase = Phase.FINISHED
    return [
        Outgoing(
            Audience.everyone(),
            "game_finished",
            {"leaderboard": standings_payload(state.leaderboard)},
        )
    ]


# ---------- host commands ----------


def _start_game(state: GameState, _cmd: object, _actor: Actor, now: datetime) -> list[Outgoing]:
    if not state.teams:
        raise EngineError(ErrorCode.NO_TEAMS, "Wait for at least one team to join")
    return _start_question(state, 0, now)


def _close(state: GameState, _cmd: object, _actor: Actor, now: datetime) -> list[Outgoing]:
    return _close_question(state, reason="host", now=now)


def _open_review(state: GameState, _cmd: object, _actor: Actor, _now: datetime) -> list[Outgoing]:
    question = _current(state)
    answers = [
        AnswerInput(a.team_id, a.raw_text, a.normalized_text)
        for a in state.answers_for(question.id).values()
    ]
    state.groups = group_answers(
        answers,
        threshold=state.similarity_threshold,
        correct_forms=[question.correct_answer, *question.accepted_variants],
    )
    state.phase = Phase.REVIEW
    return [_review_message(state)]


def _review_message(state: GameState) -> Outgoing:
    return Outgoing(
        Audience.host(),
        "review_ready",
        {"question_id": _current(state).id, "groups": groups_payload(state)},
    )


def _judge(state: GameState, cmd: object, _actor: Actor, now: datetime) -> list[Outgoing]:
    cmd = expect_type(cmd, c.Judge)
    question = _current(state)
    answers = state.answers_for(question.id)

    if (cmd.group_id is None) == (cmd.team_ids is None):
        raise EngineError(ErrorCode.INVALID_PAYLOAD, "Send either group_id or team_ids")

    if cmd.group_id is not None:
        group = next((g for g in state.groups if g.id == cmd.group_id), None)
        if group is None:
            raise EngineError(ErrorCode.UNKNOWN_GROUP, f"No group '{cmd.group_id}'")
        team_ids = group.team_ids
    else:
        team_ids = tuple(cmd.team_ids or ())
        if not team_ids:
            raise EngineError(ErrorCode.INVALID_PAYLOAD, "team_ids must not be empty")
        missing = [tid for tid in team_ids if tid not in answers]
        if missing:
            raise EngineError(ErrorCode.UNKNOWN_ANSWER, f"No answers from teams {missing}")

    for team_id in team_ids:
        answer = answers[team_id]
        answer.is_correct = cmd.is_correct
        answer.points_awarded = question.points if cmd.is_correct else 0
        answer.judged_at = now

    # Only the groups this verdict touched (N-02): the host already has the rest from
    # review_ready, and a reconnect gets every group in the snapshot.
    judged = set(team_ids)
    touched = frozenset(g.id for g in state.groups if judged.intersection(g.team_ids))
    return [
        Outgoing(
            Audience.host(),
            "review_groups_updated",
            {"question_id": question.id, "groups": groups_payload(state, only=touched)},
        )
    ]


def _reveal(state: GameState, _cmd: object, _actor: Actor, _now: datetime) -> list[Outgoing]:
    question = _current(state)
    answers = state.answers_for(question.id)
    unjudged = [a for a in answers.values() if a.is_correct is None]
    if unjudged:
        raise EngineError(
            ErrorCode.UNJUDGED_ANSWERS, f"{len(unjudged)} answer(s) are not judged yet"
        )

    state.phase = Phase.ANSWER_REVEALED
    base = {
        "question_id": question.id,
        "correct_answer": question.correct_answer,
        "explanation": question.explanation,
    }
    correct_count = sum(1 for a in answers.values() if a.is_correct)
    messages = [
        Outgoing(
            Audience.host_and_screen(),
            "answer_revealed",
            {**base, "correct_count": correct_count, "answered_count": len(answers)},
        )
    ]
    # Each team additionally learns its own result.
    scores = revealed_scores(state)
    for team_id in state.teams:
        answer = answers.get(team_id)
        your_answer = (
            None
            if answer is None
            else {
                "text": answer.raw_text,
                "is_correct": answer.is_correct,
                "points_awarded": answer.points_awarded,
            }
        )
        messages.append(
            Outgoing(
                Audience.team(team_id),
                "answer_revealed",
                {**base, "your_answer": your_answer, "your_score": scores[team_id]},
            )
        )
    return messages


def _show_leaderboard(state: GameState, _cmd: object, _actor: Actor, _now: datetime):
    state.leaderboard = leaderboard_now(state)
    state.last_shown_scores = team_scores(state)
    state.phase = Phase.LEADERBOARD
    return [
        Outgoing(
            Audience.everyone(),
            "leaderboard",
            {"teams": standings_payload(state.leaderboard)},
        )
    ]


def _next(state: GameState, _cmd: object, _actor: Actor, now: datetime) -> list[Outgoing]:
    if state.is_last_question:
        return _finish(state)
    return _start_question(state, state.question_index + 1, now)


def _finish_cmd(state: GameState, _cmd: object, _actor: Actor, _now: datetime):
    return _finish(state)


# ---------- team commands ----------


def _submit(state: GameState, cmd: object, actor: Actor, now: datetime) -> list[Outgoing]:
    cmd = expect_type(cmd, c.SubmitAnswer)
    team_id = actor.team_id
    if team_id is None or team_id not in state.teams:
        raise EngineError(ErrorCode.UNKNOWN_TEAM, "This team is not part of the game")

    question = _current(state)
    if cmd.question_id != question.id:
        raise EngineError(ErrorCode.WRONG_QUESTION, "This question is no longer active")

    # Judged by when the answer REACHED the server: commands of one game wait for each
    # other, so under load an answer that came in time may get its turn after the
    # deadline. received_at is stamped by the server; never trusted beyond "now".
    arrived = now if cmd.received_at is None else min(cmd.received_at, now)
    ends_at = require(state.question_ends_at, "question deadline")
    if state.phase == Phase.QUESTION_CLOSED:
        # Closed while this answer waited: it counts only if it arrived before the close
        # (and the deadline). Unknown close time (rebuilt from Postgres): refuse.
        closed_at = state.question_closed_at
        if closed_at is None or arrived >= min(ends_at, closed_at):
            raise EngineError(ErrorCode.QUESTION_CLOSED, "The question is closed")
    # The timer task may fire a bit late, but an answer that arrived at or after
    # ends_at is never accepted.
    if arrived >= ends_at:
        raise EngineError(ErrorCode.TIME_IS_UP, "Time is up")

    text = " ".join(cmd.text.split())
    if not text:
        raise EngineError(ErrorCode.EMPTY_ANSWER, "The answer is empty")
    if len(text) > limits.ANSWER_MAX_LENGTH:
        raise EngineError(ErrorCode.ANSWER_TOO_LONG, f"Max {limits.ANSWER_MAX_LENGTH} characters")

    answers = state.answers_for(question.id)
    is_update = team_id in answers
    answers[team_id] = AnswerState(
        team_id=team_id,
        question_id=question.id,
        raw_text=text,
        normalized_text=normalize_answer(text),
        submitted_at=arrived,
    )

    messages = [
        Outgoing(
            Audience.team(team_id),
            "answer_accepted",
            {"question_id": question.id, "text": text, "updated": is_update},
        )
    ]
    if not is_update:  # the counter changes only for a first answer
        messages.append(Outgoing(Audience.host_and_screen(), "answers_count", answers_count(state)))
    return messages


# ---------- system commands ----------


def _timeout(state: GameState, cmd: object, _actor: Actor, now: datetime) -> list[Outgoing]:
    cmd = expect_type(cmd, c.Timeout)
    question = state.current_question
    is_current = (
        state.phase == Phase.QUESTION_ACTIVE
        and question is not None
        and question.id == cmd.question_id
    )
    # Stale timer (question already closed or another question) or fired too early: ignore.
    if not is_current or state.question_ends_at is None or now < state.question_ends_at:
        return []
    return _close_question(state, reason="timer", now=now)


def _team_joined(state: GameState, cmd: object, _actor: Actor, _now: datetime) -> list[Outgoing]:
    cmd = expect_type(cmd, c.TeamJoined)
    if cmd.team_id in state.teams:
        return []  # already known: joining twice changes nothing
    state.teams[cmd.team_id] = TeamState(id=cmd.team_id, name=cmd.name)

    messages = [
        Outgoing(
            Audience.host_and_screen(),
            "team_joined",
            {"team": {"id": cmd.team_id, "name": cmd.name}, "team_count": len(state.teams)},
        )
    ]
    if state.phase == Phase.QUESTION_ACTIVE:
        messages.append(Outgoing(Audience.host_and_screen(), "answers_count", answers_count(state)))
    return messages


HANDLERS: dict[type, Handler] = {
    c.StartGame: _start_game,
    c.CloseQuestion: _close,
    c.OpenReview: _open_review,
    c.Judge: _judge,
    c.RevealAnswer: _reveal,
    c.ShowLeaderboard: _show_leaderboard,
    c.Next: _next,
    c.Finish: _finish_cmd,
    c.SubmitAnswer: _submit,
    c.Timeout: _timeout,
    c.TeamJoined: _team_joined,
}
