"""Writes what changed between two engine states to Postgres (one transaction).

Comparing old and new state (instead of special-casing each command) means any
command that changes answers or the game lifecycle is saved too. Answers + the game
cursor are enough to rebuild a game in progress (state_loader.build_state).
"""

from datetime import datetime
from typing import Any

from games.engine.state import AnswerState, GameState, Phase
from games.models import Answer, Game, GameStatus
from realtime.state_codec import dump_group, dump_question, dump_standing

ANSWER_KEY = ["game", "question", "team"]
ANSWER_FIELDS = [
    "raw_text",
    "normalized_text",
    "submitted_at",
    "is_correct",
    "points_awarded",
    "judged_at",
]


def changed_answers(old: GameState, new: GameState) -> list[AnswerState]:
    changed = []
    for question_id, by_team in new.answers.items():
        old_by_team = old.answers.get(question_id, {})
        for team_id, answer in by_team.items():
            if old_by_team.get(team_id) != answer:
                changed.append(answer)
    return changed


def upsert_answers(game_id: int, answers: list[AnswerState]) -> None:
    if not answers:
        return
    # INSERT ... ON CONFLICT (game_id, question_id, team_id) DO UPDATE: one statement.
    Answer.objects.bulk_create(
        [
            Answer(
                game_id=game_id,
                question_id=a.question_id,
                team_id=a.team_id,
                raw_text=a.raw_text,
                normalized_text=a.normalized_text,
                submitted_at=a.submitted_at,
                is_correct=a.is_correct,
                points_awarded=a.points_awarded,
                judged_at=a.judged_at,
            )
            for a in answers
        ],
        update_conflicts=True,
        unique_fields=ANSWER_KEY,
        update_fields=ANSWER_FIELDS,
    )


def update_game_status(old: GameState, new: GameState, now: datetime) -> None:
    if old.phase == Phase.LOBBY and new.phase not in (Phase.LOBBY, Phase.FINISHED):
        Game.objects.filter(id=new.game_id).update(status=GameStatus.IN_PROGRESS, started_at=now)
    if old.phase != Phase.FINISHED and new.phase == Phase.FINISHED:
        Game.objects.filter(id=new.game_id).update(status=GameStatus.FINISHED, finished_at=now)
        # Celery builds the results table once this transaction has committed.
        from games.tasks import schedule_report

        schedule_report(new.game_id)


class StaleGameState(Exception):
    """Postgres already has this or a newer version of the game: another writer got there
    first. The whole transaction (answers included) must be rolled back."""


def cursor_values(old: GameState, new: GameState) -> dict[str, Any]:
    """The `games` columns to write for this change. Big JSON fields only when they changed."""
    values: dict[str, Any] = {
        "state_version": new.version,
        "phase": new.phase.value,
        "question_index": new.question_index,
        "question_started_at": new.question_started_at,
        "question_ends_at": new.question_ends_at,
        "question_closed_at": new.question_closed_at,
    }
    if old.phase == Phase.LOBBY and new.phase != Phase.LOBBY:
        values["quiz_snapshot"] = {
            "title": new.quiz_title,
            "similarity_threshold": new.similarity_threshold,
            "questions": [dump_question(q) for q in new.questions],
        }
    if new.groups != old.groups:
        values["groups"] = [dump_group(g) for g in new.groups]
    if new.leaderboard != old.leaderboard:
        values["leaderboard"] = [dump_standing(s) for s in new.leaderboard]
    if new.last_shown_scores != old.last_shown_scores:
        values["last_shown_scores"] = {str(k): v for k, v in new.last_shown_scores.items()}
    return values


def save_cursor(old: GameState, new: GameState) -> None:
    # Fencing: write only if Postgres has an older version than ours.
    updated = Game.objects.filter(id=new.game_id, state_version__lt=new.version).update(
        **cursor_values(old, new)
    )
    if updated == 0:
        raise StaleGameState(f"Game {new.game_id} already has version >= {new.version}")


def persist_changes(old: GameState, new: GameState, now: datetime) -> None:
    """Call inside transaction.atomic()."""
    upsert_answers(new.game_id, changed_answers(old, new))
    update_game_status(old, new, now)
    save_cursor(old, new)
