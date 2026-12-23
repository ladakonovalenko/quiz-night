"""Outgoing messages: what the engine wants to tell whom.

The engine only describes messages. Sending them over WebSocket is the job
of the realtime layer (stage 4). Payloads contain only JSON-friendly values.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from games.engine.clock import ms_between, to_ms
from games.engine.errors import require
from games.engine.state import AnswerGroup, GameState, QuestionData, Role, Standing


@dataclass(frozen=True)
class Audience:
    roles: frozenset[Role]
    team_id: int | None = None  # set = only this one team

    @classmethod
    def everyone(cls) -> "Audience":
        return cls(frozenset({Role.HOST, Role.TEAM, Role.SCREEN}))

    @classmethod
    def host(cls) -> "Audience":
        return cls(frozenset({Role.HOST}))

    @classmethod
    def host_and_screen(cls) -> "Audience":
        return cls(frozenset({Role.HOST, Role.SCREEN}))

    @classmethod
    def team(cls, team_id: int) -> "Audience":
        return cls(frozenset({Role.TEAM}), team_id=team_id)

    def includes(self, role: Role, team_id: int | None = None) -> bool:
        if role not in self.roles:
            return False
        return self.team_id is None or self.team_id == team_id


@dataclass(frozen=True)
class Outgoing:
    audience: Audience
    type: str
    payload: dict[str, Any]


# ---------- payload pieces (also used by snapshots) ----------


def public_question(question: QuestionData, number: int, total: int) -> dict[str, Any]:
    """A question WITHOUT the correct answer: safe for everyone."""
    return {
        "id": question.id,
        "number": number,
        "total": total,
        "round": {"number": question.round_number, "title": question.round_title},
        "number_in_round": question.number_in_round,
        "text": question.text,
        "points": question.points,
        "answer_time_sec": question.answer_time_sec,
    }


def current_public_question(state: GameState) -> dict[str, Any] | None:
    question = state.current_question
    if question is None:
        return None
    return public_question(question, state.question_index + 1, len(state.questions))


def timer_payload(state: GameState, now: datetime) -> dict[str, int]:
    ends_at = require(state.question_ends_at, "question deadline")
    return {
        "ends_at": to_ms(ends_at),
        "server_now": to_ms(now),
        "remaining_ms": max(0, ms_between(now, ends_at)),
    }


def answers_count(state: GameState) -> dict[str, int]:
    question = state.current_question
    submitted = len(state.answers.get(question.id, {})) if question else 0
    return {"submitted": submitted, "total": len(state.teams)}


def group_verdict(state: GameState, group: AnswerGroup) -> str:
    question = require(state.current_question, "current question")
    verdicts = {state.answers[question.id][tid].is_correct for tid in group.team_ids}
    if verdicts == {True}:
        return "correct"
    if verdicts == {False}:
        return "incorrect"
    if None in verdicts:
        return "pending"
    return "mixed"


def groups_payload(state: GameState, only: frozenset[str] | None = None) -> list[dict[str, Any]]:
    """Every group, or only the groups whose ids are in `only` (a review delta)."""
    return [
        {
            "id": group.id,
            "representative": group.representative,
            "count": len(group.team_ids),
            "team_ids": list(group.team_ids),
            "variants": [
                {"text": v.text, "count": v.count, "team_ids": list(v.team_ids)}
                for v in group.variants
            ],
            "likely_correct": group.likely_correct,
            "match_score": group.match_score,
            "verdict": group_verdict(state, group),
        }
        for group in state.groups
        if only is None or group.id in only
    ]


def standings_payload(standings: tuple[Standing, ...]) -> list[dict[str, Any]]:
    return [
        {
            "team_id": s.team_id,
            "name": s.name,
            "score": s.score,
            "delta": s.delta,
            "place": s.place,
        }
        for s in standings
    ]
