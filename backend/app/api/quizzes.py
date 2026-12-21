"""Quiz editor endpoints. Every route requires a host token and checks ownership."""

from fastapi import APIRouter, Response, status

from app.deps import CurrentHost, DbSession
from app.schemas.quiz import (
    QuestionCreate,
    QuestionOut,
    QuestionUpdate,
    QuizCreate,
    QuizDetail,
    QuizSummary,
    QuizUpdate,
    ReorderRequest,
    RoundCreate,
    RoundOut,
    RoundUpdate,
)
from app.services import quiz_service

router = APIRouter(tags=["quiz editor"])


# ---------- quizzes ----------


@router.get("/quizzes", response_model=list[QuizSummary])
async def list_quizzes(host: CurrentHost, session: DbSession):
    return await quiz_service.list_quizzes(session, host)


@router.post("/quizzes", response_model=QuizDetail, status_code=status.HTTP_201_CREATED)
async def create_quiz(data: QuizCreate, host: CurrentHost, session: DbSession):
    return await quiz_service.create_quiz(session, host, data)


@router.get("/quizzes/{quiz_id}", response_model=QuizDetail)
async def get_quiz(quiz_id: int, host: CurrentHost, session: DbSession):
    return await quiz_service.get_owned_quiz(session, host, quiz_id)


@router.patch("/quizzes/{quiz_id}", response_model=QuizDetail)
async def update_quiz(quiz_id: int, data: QuizUpdate, host: CurrentHost, session: DbSession):
    return await quiz_service.update_quiz(session, host, quiz_id, data)


@router.delete("/quizzes/{quiz_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_quiz(quiz_id: int, host: CurrentHost, session: DbSession):
    await quiz_service.delete_quiz(session, host, quiz_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- rounds ----------


@router.post(
    "/quizzes/{quiz_id}/rounds", response_model=RoundOut, status_code=status.HTTP_201_CREATED
)
async def create_round(quiz_id: int, data: RoundCreate, host: CurrentHost, session: DbSession):
    return await quiz_service.create_round(session, host, quiz_id, data)


@router.put("/quizzes/{quiz_id}/rounds/order", response_model=QuizDetail)
async def reorder_rounds(quiz_id: int, data: ReorderRequest, host: CurrentHost, session: DbSession):
    return await quiz_service.reorder_rounds(session, host, quiz_id, data.ids)


@router.patch("/rounds/{round_id}", response_model=RoundOut)
async def update_round(round_id: int, data: RoundUpdate, host: CurrentHost, session: DbSession):
    return await quiz_service.update_round(session, host, round_id, data)


@router.delete("/rounds/{round_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_round(round_id: int, host: CurrentHost, session: DbSession):
    await quiz_service.delete_round(session, host, round_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---------- questions ----------


@router.post(
    "/rounds/{round_id}/questions",
    response_model=QuestionOut,
    status_code=status.HTTP_201_CREATED,
)
async def create_question(
    round_id: int, data: QuestionCreate, host: CurrentHost, session: DbSession
):
    return await quiz_service.create_question(session, host, round_id, data)


@router.put("/rounds/{round_id}/questions/order", response_model=RoundOut)
async def reorder_questions(
    round_id: int, data: ReorderRequest, host: CurrentHost, session: DbSession
):
    return await quiz_service.reorder_questions(session, host, round_id, data.ids)


@router.patch("/questions/{question_id}", response_model=QuestionOut)
async def update_question(
    question_id: int, data: QuestionUpdate, host: CurrentHost, session: DbSession
):
    return await quiz_service.update_question(session, host, question_id, data)


@router.delete("/questions/{question_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_question(question_id: int, host: CurrentHost, session: DbSession):
    await quiz_service.delete_question(session, host, question_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
