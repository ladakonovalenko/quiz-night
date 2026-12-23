"""The full state of a game as one role is allowed to see it.

Sent on every (re)connect. This is the ONLY place that decides who sees what:
- host:   everything;
- team:   its own answer only; correct answer and own score only after the reveal;
- screen: no answer texts at all, only counts; correct answer only after the reveal.
"""

from datetime import datetime
from typing import Any

from games.engine.clock import to_ms
from games.engine.commands import Actor
from games.engine.errors import require
from games.engine.messages import (
    answers_count,
    current_public_question,
    groups_payload,
    standings_payload,
    timer_payload,
)
from games.engine.scoring import revealed_scores, team_scores
from games.engine.state import REVEALED_PHASES, GameState, Phase, Role


def _reveal(state: GameState) -> dict[str, Any] | None:
    question = state.current_question
    if question is None or state.phase not in REVEALED_PHASES:
        return None
    return {"correct_answer": question.correct_answer, "explanation": question.explanation}


def _common(state: GameState, viewer: Actor, now: datetime) -> dict[str, Any]:
    show_leaderboard = state.phase in {Phase.LEADERBOARD, Phase.FINISHED}
    return {
        "role": viewer.role.value,
        "server_now": to_ms(now),
        "game": {
            "id": state.game_id,
            "code": state.code,
            "quiz_title": state.quiz_title,
            "phase": state.phase.value,
            "version": state.version,
            "question_count": len(state.questions),
        },
        "teams": [{"id": t.id, "name": t.name} for t in state.teams.values()],
        "question": current_public_question(state),
        "timer": timer_payload(state, now) if state.phase == Phase.QUESTION_ACTIVE else None,
        "reveal": _reveal(state),
        "leaderboard": standings_payload(state.leaderboard) if show_leaderboard else None,
    }


def _host_part(state: GameState) -> dict[str, Any]:
    question = state.current_question
    answers = state.answers.get(question.id, {}) if question else {}
    return {
        "question_index": state.question_index,
        "answers_count": answers_count(state),
        "correct_answer": question.correct_answer if question else None,
        "accepted_variants": list(question.accepted_variants) if question else [],
        "explanation": question.explanation if question else None,
        "answers": [
            {
                "team_id": a.team_id,
                "team_name": state.teams[a.team_id].name,
                "text": a.raw_text,
                "is_correct": a.is_correct,
                "points_awarded": a.points_awarded,
            }
            for a in answers.values()
        ],
        "groups": groups_payload(state) if state.groups else [],
        "scores": [
            {"team_id": team_id, "score": score} for team_id, score in team_scores(state).items()
        ],
    }


def _team_part(state: GameState, team_id: int) -> dict[str, Any]:
    team = state.teams.get(team_id)
    question = state.current_question
    answer = state.answers.get(question.id, {}).get(team_id) if question else None
    revealed = state.phase in REVEALED_PHASES

    my_answer = None
    if answer is not None:
        my_answer = {
            "question_id": answer.question_id,
            "text": answer.raw_text,
            # Verdict and points stay hidden until the reveal.
            "is_correct": answer.is_correct if revealed else None,
            "points_awarded": answer.points_awarded if revealed else None,
        }
    return {
        "team_id": team_id,
        "name": team.name if team else None,
        "score": revealed_scores(state).get(team_id, 0),
        "answer": my_answer,
    }


def _screen_part(state: GameState) -> dict[str, Any]:
    return {"answers_count": answers_count(state)}


def build_snapshot(state: GameState, viewer: Actor, now: datetime) -> dict[str, Any]:
    snapshot = _common(state, viewer, now)
    if viewer.role == Role.HOST:
        snapshot["host"] = _host_part(state)
    elif viewer.role == Role.TEAM:
        snapshot["me"] = _team_part(state, require(viewer.team_id, "team id of a team viewer"))
    elif viewer.role == Role.SCREEN:
        snapshot["screen"] = _screen_part(state)
    return snapshot
