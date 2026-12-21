"""Quiz editor: quizzes, rounds and questions, always scoped to their owner.

Ownership rule: an item that belongs to another host is reported as "not found" (404),
not "forbidden" (403), so nobody can probe which ids exist.
"""

from sqlalchemy import exists, func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.engine.errors import require
from app.errors import conflict, not_found
from app.models import Answer, Game, Host, Question, Quiz, Round
from app.schemas.quiz import (
    QuestionCreate,
    QuestionUpdate,
    QuizCreate,
    QuizSummary,
    QuizUpdate,
    RoundCreate,
    RoundUpdate,
    clean_variants,
)
from app.services.positions import apply_order, renumber

# ---------- loading with ownership checks ----------


def _quiz_with_content():
    return selectinload(Quiz.rounds).selectinload(Round.questions)


async def get_owned_quiz(session: AsyncSession, host: Host, quiz_id: int) -> Quiz:
    quiz = await session.scalar(
        select(Quiz)
        .where(Quiz.id == quiz_id, Quiz.host_id == host.id)
        .options(_quiz_with_content())
    )
    if quiz is None:
        raise not_found("quiz_not_found", "Quiz not found")
    return quiz


async def get_owned_round(session: AsyncSession, host: Host, round_id: int) -> Round:
    round_ = await session.scalar(
        select(Round)
        .join(Quiz)
        .where(Round.id == round_id, Quiz.host_id == host.id)
        .options(selectinload(Round.questions))
    )
    if round_ is None:
        raise not_found("round_not_found", "Round not found")
    return round_


async def get_owned_question(session: AsyncSession, host: Host, question_id: int) -> Question:
    question = await session.scalar(
        select(Question)
        .join(Round)
        .join(Quiz)
        .where(Question.id == question_id, Quiz.host_id == host.id)
    )
    if question is None:
        raise not_found("question_not_found", "Question not found")
    return question


async def _touch_quiz(session: AsyncSession, quiz_id: int) -> None:
    """Bumps quizzes.updated_at when a round or question inside it changes."""
    quiz = await session.get(Quiz, quiz_id)
    if quiz is not None:
        quiz.updated_at = func.now()


# ---------- quizzes ----------


async def list_quizzes(session: AsyncSession, host: Host) -> list[QuizSummary]:
    quizzes = await session.scalars(
        select(Quiz)
        .where(Quiz.host_id == host.id)
        .options(_quiz_with_content())
        .order_by(Quiz.updated_at.desc())
    )
    return [
        QuizSummary(
            id=quiz.id,
            title=quiz.title,
            description=quiz.description,
            round_count=len(quiz.rounds),
            question_count=sum(len(r.questions) for r in quiz.rounds),
            created_at=quiz.created_at,
            updated_at=quiz.updated_at,
        )
        for quiz in quizzes
    ]


async def create_quiz(session: AsyncSession, host: Host, data: QuizCreate) -> Quiz:
    quiz = Quiz(host_id=host.id, **data.model_dump())
    session.add(quiz)
    await session.commit()
    return await get_owned_quiz(session, host, quiz.id)


async def update_quiz(session: AsyncSession, host: Host, quiz_id: int, data: QuizUpdate) -> Quiz:
    quiz = await get_owned_quiz(session, host, quiz_id)
    for field, value in data.changes().items():
        setattr(quiz, field, value)
    await session.commit()
    session.expunge_all()  # reload fresh values (updated_at is set by the DB)
    return await get_owned_quiz(session, host, quiz_id)


async def delete_quiz(session: AsyncSession, host: Host, quiz_id: int) -> None:
    quiz = await get_owned_quiz(session, host, quiz_id)
    has_games = await session.scalar(select(exists().where(Game.quiz_id == quiz.id)))
    if has_games:
        raise conflict("quiz_has_games", "This quiz was used in a game and cannot be deleted")
    await session.delete(quiz)
    await session.commit()


# ---------- rounds ----------


async def create_round(session: AsyncSession, host: Host, quiz_id: int, data: RoundCreate) -> Round:
    quiz = await get_owned_quiz(session, host, quiz_id)
    round_ = Round(quiz_id=quiz.id, title=data.title, position=len(quiz.rounds) + 1)
    session.add(round_)
    await _touch_quiz(session, quiz.id)
    await session.commit()
    return await get_owned_round(session, host, round_.id)


async def update_round(
    session: AsyncSession, host: Host, round_id: int, data: RoundUpdate
) -> Round:
    round_ = await get_owned_round(session, host, round_id)
    for field, value in data.changes().items():
        setattr(round_, field, value)
    await _touch_quiz(session, round_.quiz_id)
    await session.commit()
    return round_


async def _round_has_answers(session: AsyncSession, round_id: int) -> bool:
    query = select(exists().where(Answer.question_id == Question.id, Question.round_id == round_id))
    return bool(await session.scalar(query))


async def delete_round(session: AsyncSession, host: Host, round_id: int) -> None:
    round_ = await get_owned_round(session, host, round_id)
    if await _round_has_answers(session, round_.id):
        raise conflict("round_has_answers", "Teams already answered questions in this round")

    quiz = await get_owned_quiz(session, host, round_.quiz_id)
    await session.delete(round_)
    renumber([r for r in quiz.rounds if r.id != round_.id])
    await _touch_quiz(session, quiz.id)
    await session.commit()


async def reorder_rounds(session: AsyncSession, host: Host, quiz_id: int, ids: list[int]) -> Quiz:
    quiz = await get_owned_quiz(session, host, quiz_id)
    apply_order(quiz.rounds, ids)
    await _touch_quiz(session, quiz.id)
    await session.commit()
    session.expunge_all()
    return await get_owned_quiz(session, host, quiz_id)


# ---------- questions ----------


async def create_question(
    session: AsyncSession, host: Host, round_id: int, data: QuestionCreate
) -> Question:
    round_ = await get_owned_round(session, host, round_id)
    question = Question(round_id=round_.id, position=len(round_.questions) + 1, **data.model_dump())
    session.add(question)
    await _touch_quiz(session, round_.quiz_id)
    await session.commit()
    return question


async def update_question(
    session: AsyncSession, host: Host, question_id: int, data: QuestionUpdate
) -> Question:
    question = await get_owned_question(session, host, question_id)
    for field, value in data.changes().items():
        setattr(question, field, value)
    # Re-check variants against the (possibly new) correct answer.
    question.accepted_variants = clean_variants(question.accepted_variants, question.correct_answer)

    round_ = require(await session.get(Round, question.round_id), "round of the question")
    await _touch_quiz(session, round_.quiz_id)
    await session.commit()
    return question


async def delete_question(session: AsyncSession, host: Host, question_id: int) -> None:
    question = await get_owned_question(session, host, question_id)
    has_answers = await session.scalar(select(exists().where(Answer.question_id == question.id)))
    if has_answers:
        raise conflict("question_has_answers", "Teams already answered this question")

    round_ = await get_owned_round(session, host, question.round_id)
    await session.delete(question)
    renumber([q for q in round_.questions if q.id != question.id])
    await _touch_quiz(session, round_.quiz_id)
    await session.commit()


async def reorder_questions(
    session: AsyncSession, host: Host, round_id: int, ids: list[int]
) -> Round:
    round_ = await get_owned_round(session, host, round_id)
    apply_order(round_.questions, ids)
    await _touch_quiz(session, round_.quiz_id)
    await session.commit()
    session.expunge_all()
    return await get_owned_round(session, host, round_id)
