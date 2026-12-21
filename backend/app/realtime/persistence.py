"""Writes what changed between two engine states to Postgres.

Comparing old and new state (instead of special-casing each command) means
any future command that changes answers or the game lifecycle is saved too.

Together, the answers and the game cursor are enough to rebuild a game in
progress (state_loader.build_state) if the state store loses it.
"""

from typing import Any

from sqlalchemy import update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.engine.state import AnswerState, GameState, Phase
from app.models import Answer, Game, GameStatus
from app.realtime.state_codec import dump_group, dump_question, dump_standing


def changed_answers(old: GameState, new: GameState) -> list[AnswerState]:
    changed = []
    for question_id, by_team in new.answers.items():
        old_by_team = old.answers.get(question_id, {})
        for team_id, answer in by_team.items():
            if old_by_team.get(team_id) != answer:
                changed.append(answer)
    return changed


async def upsert_answers(session: AsyncSession, game_id: int, answers: list[AnswerState]) -> None:
    for answer in answers:
        values = {
            "game_id": game_id,
            "question_id": answer.question_id,
            "team_id": answer.team_id,
            "raw_text": answer.raw_text,
            "normalized_text": answer.normalized_text,
            "submitted_at": answer.submitted_at,
            "is_correct": answer.is_correct,
            "points_awarded": answer.points_awarded,
            "judged_at": answer.judged_at,
        }
        # INSERT ... ON CONFLICT DO UPDATE: a changed answer updates the same row.
        statement = insert(Answer).values(**values)
        statement = statement.on_conflict_do_update(
            constraint="uq_answers_game_question_team",
            set_={
                k: statement.excluded[k]
                for k in values
                if k not in ("game_id", "question_id", "team_id")
            },
        )
        await session.execute(statement)


async def update_game_status(session: AsyncSession, old: GameState, new: GameState, now) -> None:
    if old.phase == Phase.LOBBY and new.phase not in (Phase.LOBBY, Phase.FINISHED):
        await session.execute(
            update(Game)
            .where(Game.id == new.game_id)
            .values(status=GameStatus.IN_PROGRESS, started_at=now)
        )
    if old.phase != Phase.FINISHED and new.phase == Phase.FINISHED:
        await session.execute(
            update(Game)
            .where(Game.id == new.game_id)
            .values(status=GameStatus.FINISHED, finished_at=now)
        )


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
    }
    if old.phase == Phase.LOBBY and new.phase != Phase.LOBBY:
        # The game starts: freeze what the engine uses from the quiz (it may be edited later).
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


async def save_cursor(session: AsyncSession, old: GameState, new: GameState) -> None:
    # Fencing: only move forward. If two server instances ever ran the same command
    # at once (a lock expired during a long pause), the second write matches no row.
    updated = await session.scalar(
        update(Game)
        .where(Game.id == new.game_id, Game.state_version < new.version)
        .values(**cursor_values(old, new))
        .returning(Game.id)
    )
    if updated is None:
        raise StaleGameState(f"Game {new.game_id} already has version >= {new.version}")


async def persist_changes(session: AsyncSession, old: GameState, new: GameState, now) -> None:
    await upsert_answers(session, new.game_id, changed_answers(old, new))
    await update_game_status(session, old, new, now)
    await save_cursor(session, old, new)
