"""GameState <-> JSON, for keeping live games in Redis.

Written by hand (not pickle): JSON is readable in redis-cli, safe to load
(pickle can execute code) and does not break when a Python class is renamed.
Every field is listed explicitly, so forgetting one fails the round-trip test.
"""

import json
from datetime import datetime
from typing import Any

from games.engine.state import (
    AnswerGroup,
    AnswerState,
    GameState,
    GroupVariant,
    Phase,
    QuestionData,
    Standing,
    TeamState,
)

FORMAT_VERSION = 1


def _dt(value: datetime | None) -> str | None:
    return value.isoformat() if value is not None else None


def _parse_dt(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value is not None else None


# ---------- encode ----------


def dump_question(q: QuestionData) -> dict[str, Any]:
    return {
        "id": q.id,
        "round_number": q.round_number,
        "round_title": q.round_title,
        "number_in_round": q.number_in_round,
        "text": q.text,
        "correct_answer": q.correct_answer,
        "accepted_variants": list(q.accepted_variants),
        "answer_time_sec": q.answer_time_sec,
        "points": q.points,
        "explanation": q.explanation,
    }


def _answer(a: AnswerState) -> dict[str, Any]:
    return {
        "team_id": a.team_id,
        "question_id": a.question_id,
        "raw_text": a.raw_text,
        "normalized_text": a.normalized_text,
        "submitted_at": _dt(a.submitted_at),
        "is_correct": a.is_correct,
        "points_awarded": a.points_awarded,
        "judged_at": _dt(a.judged_at),
    }


def dump_group(g: AnswerGroup) -> dict[str, Any]:
    return {
        "id": g.id,
        "match_score": g.match_score,
        "likely_correct": g.likely_correct,
        "variants": [
            {"text": v.text, "normalized": v.normalized, "team_ids": list(v.team_ids)}
            for v in g.variants
        ],
    }


def dump_standing(s: Standing) -> dict[str, Any]:
    return {
        "team_id": s.team_id,
        "name": s.name,
        "score": s.score,
        "delta": s.delta,
        "place": s.place,
    }


def encode_state(state: GameState) -> str:
    data = {
        "format": FORMAT_VERSION,
        "game_id": state.game_id,
        "code": state.code,
        "host_id": state.host_id,
        "quiz_title": state.quiz_title,
        "similarity_threshold": state.similarity_threshold,
        "questions": [dump_question(q) for q in state.questions],
        "phase": state.phase.value,
        "question_index": state.question_index,
        "question_started_at": _dt(state.question_started_at),
        "question_closed_at": _dt(state.question_closed_at),
        "question_ends_at": _dt(state.question_ends_at),
        "teams": [{"id": t.id, "name": t.name} for t in state.teams.values()],
        # JSON object keys are strings, so answers are stored as a flat list.
        "answers": [_answer(a) for by_team in state.answers.values() for a in by_team.values()],
        "answered_question_ids": list(state.answers),
        "groups": [dump_group(g) for g in state.groups],
        "leaderboard": [dump_standing(s) for s in state.leaderboard],
        "last_shown_scores": [[tid, score] for tid, score in state.last_shown_scores.items()],
        "version": state.version,
    }
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))


# ---------- decode ----------


def parse_question(q: dict[str, Any]) -> QuestionData:
    return QuestionData(**{**q, "accepted_variants": tuple(q["accepted_variants"])})


def parse_group(g: dict[str, Any]) -> AnswerGroup:
    return AnswerGroup(
        id=g["id"],
        match_score=g["match_score"],
        likely_correct=g["likely_correct"],
        variants=tuple(
            GroupVariant(text=v["text"], normalized=v["normalized"], team_ids=tuple(v["team_ids"]))
            for v in g["variants"]
        ),
    )


def parse_standing(s: dict[str, Any]) -> Standing:
    return Standing(**s)


def decode_state(raw: str | bytes) -> GameState:
    data = json.loads(raw)
    if data.get("format") != FORMAT_VERSION:
        raise ValueError(f"Unsupported game state format: {data.get('format')}")

    # Keep the order of question ids (even with no answers yet), then fill answers in.
    answers: dict[int, dict[int, AnswerState]] = {qid: {} for qid in data["answered_question_ids"]}
    for a in data["answers"]:
        answers.setdefault(a["question_id"], {})[a["team_id"]] = AnswerState(
            team_id=a["team_id"],
            question_id=a["question_id"],
            raw_text=a["raw_text"],
            normalized_text=a["normalized_text"],
            submitted_at=_parse_dt(a["submitted_at"]),  # type: ignore[arg-type]
            is_correct=a["is_correct"],
            points_awarded=a["points_awarded"],
            judged_at=_parse_dt(a["judged_at"]),
        )

    return GameState(
        game_id=data["game_id"],
        code=data["code"],
        host_id=data["host_id"],
        quiz_title=data["quiz_title"],
        similarity_threshold=data["similarity_threshold"],
        questions=tuple(parse_question(q) for q in data["questions"]),
        phase=Phase(data["phase"]),
        question_index=data["question_index"],
        question_started_at=_parse_dt(data["question_started_at"]),
        # .get: states stored by an older version have no such key
        question_closed_at=_parse_dt(data.get("question_closed_at")),
        question_ends_at=_parse_dt(data["question_ends_at"]),
        teams={t["id"]: TeamState(id=t["id"], name=t["name"]) for t in data["teams"]},
        answers=answers,
        groups=tuple(parse_group(g) for g in data["groups"]),
        leaderboard=tuple(parse_standing(s) for s in data["leaderboard"]),
        last_shown_scores={tid: score for tid, score in data["last_shown_scores"]},
        version=data["version"],
    )
