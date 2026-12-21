"""Builds an engine GameState from the database rows of a game."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.engine.errors import require
from app.engine.scoring import leaderboard_now, team_scores
from app.engine.state import AnswerState, GameState, Phase, QuestionData, TeamState, new_game_state
from app.models import Answer, Game, GameStatus, Quiz, Round, Team
from app.realtime.state_codec import parse_group, parse_question, parse_standing


class GameStateLost(Exception):
    """The game was running, but its live state is gone and cannot be rebuilt.

    Only games started before the game cursor existed (no quiz_snapshot) end up
    here; newer games are rebuilt from Postgres (see build_state).
    """


async def load_questions(session: AsyncSession, quiz: Quiz) -> list[QuestionData]:
    questions: list[QuestionData] = []
    for round_ in quiz.rounds:  # already ordered by position
        for question in round_.questions:
            questions.append(
                QuestionData(
                    id=question.id,
                    round_number=round_.position,
                    round_title=round_.title,
                    number_in_round=question.position,
                    text=question.text,
                    correct_answer=question.correct_answer,
                    accepted_variants=tuple(question.accepted_variants),
                    answer_time_sec=question.answer_time_sec or quiz.default_answer_time_sec,
                    points=question.points,
                    explanation=question.explanation,
                )
            )
    return questions


async def build_state(session: AsyncSession, game: Game) -> GameState:
    """The game's state from Postgres: used when the state store does not have it
    (first load, server restart with the memory store, Redis lost its data)."""
    if game.quiz_snapshot is not None:
        return await _rebuild_from_cursor(session, game)

    # Not started yet (or started before the cursor existed): questions from the quiz.
    quiz = await session.scalar(
        select(Quiz)
        .where(Quiz.id == game.quiz_id)
        .options(selectinload(Quiz.rounds).selectinload(Round.questions))
    )
    quiz = require(quiz, f"quiz {game.quiz_id} of game {game.id}")
    state = new_game_state(
        game_id=game.id,
        code=game.code,
        host_id=game.host_id,
        quiz_title=quiz.title,
        similarity_threshold=quiz.similarity_threshold,
        questions=await load_questions(session, quiz),
        teams=await _load_teams(session, game.id),
    )
    state.version = game.state_version  # teams joining in the lobby move the version too

    if game.status == GameStatus.LOBBY:
        return state
    if game.status == GameStatus.FINISHED:
        return await _finished_state(session, state)
    raise GameStateLost(f"Game {game.id} is in progress but its live state is not available")


async def _load_teams(session: AsyncSession, game_id: int) -> list[TeamState]:
    teams = await session.scalars(
        select(Team).where(Team.game_id == game_id).order_by(Team.joined_at, Team.id)
    )
    return [TeamState(id=t.id, name=t.name) for t in teams]


async def _load_answers(session: AsyncSession, state: GameState) -> None:
    rows = await session.scalars(
        select(Answer).where(Answer.game_id == state.game_id).order_by(Answer.id)
    )
    for row in rows:
        state.answers_for(row.question_id)[row.team_id] = AnswerState(
            team_id=row.team_id,
            question_id=row.question_id,
            raw_text=row.raw_text,
            normalized_text=row.normalized_text,
            submitted_at=row.submitted_at,
            is_correct=row.is_correct,
            points_awarded=row.points_awarded,
            judged_at=row.judged_at,
        )


async def _rebuild_from_cursor(session: AsyncSession, game: Game) -> GameState:
    """A started game: teams and answers from their tables, the rest from the cursor."""
    snapshot = require(game.quiz_snapshot, "quiz snapshot")
    state = new_game_state(
        game_id=game.id,
        code=game.code,
        host_id=game.host_id,
        quiz_title=snapshot["title"],
        similarity_threshold=snapshot["similarity_threshold"],
        questions=[parse_question(q) for q in snapshot["questions"]],
        teams=await _load_teams(session, game.id),
    )
    await _load_answers(session, state)
    state.phase = Phase(game.phase)
    state.question_index = game.question_index
    state.question_started_at = game.question_started_at
    state.question_ends_at = game.question_ends_at
    state.groups = tuple(parse_group(g) for g in game.groups)
    state.leaderboard = tuple(parse_standing(s) for s in game.leaderboard)
    state.last_shown_scores = {int(k): v for k, v in game.last_shown_scores.items()}
    state.version = game.state_version
    return state


async def _finished_state(session: AsyncSession, state: GameState) -> GameState:
    """A game finished before the cursor existed: enough to show the final leaderboard."""
    await _load_answers(session, state)
    state.phase = Phase.FINISHED
    state.question_index = len(state.questions) - 1
    state.leaderboard = leaderboard_now(state)
    state.last_shown_scores = team_scores(state)
    return state
