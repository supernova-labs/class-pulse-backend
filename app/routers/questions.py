import uuid

from fastapi import APIRouter, Depends

from app.deps import DbSession, require_admin
from app.schemas import ErrorResponse, QuestionModerate, QuestionOut
from app.services import questions as questions_service

router = APIRouter(prefix="/questions")

NOT_FOUND_OR_ENDED = {404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}
ADMIN_RESPONSES = {401: {"model": ErrorResponse}, **NOT_FOUND_OR_ENDED}


@router.put(
    "/{question_id}/vote",
    status_code=204,
    operation_id="vote_question",
    tags=["public"],
    responses=NOT_FOUND_OR_ENDED,
)
async def vote_question(question_id: uuid.UUID, participant_id: uuid.UUID, db: DbSession) -> None:
    await questions_service.vote(db, question_id, participant_id)


@router.delete(
    "/{question_id}/vote",
    status_code=204,
    operation_id="unvote_question",
    tags=["public"],
    responses=NOT_FOUND_OR_ENDED,
)
async def unvote_question(question_id: uuid.UUID, participant_id: uuid.UUID, db: DbSession) -> None:
    await questions_service.unvote(db, question_id, participant_id)


@router.patch(
    "/{question_id}",
    response_model=QuestionOut,
    operation_id="moderate_question",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
    responses=ADMIN_RESPONSES,
)
async def moderate_question(
    question_id: uuid.UUID, payload: QuestionModerate, db: DbSession
) -> QuestionOut:
    return await questions_service.moderate_question(db, question_id, payload.status)


@router.delete(
    "/{question_id}",
    status_code=204,
    operation_id="delete_question",
    tags=["admin"],
    dependencies=[Depends(require_admin)],
    responses=ADMIN_RESPONSES,
)
async def delete_question(question_id: uuid.UUID, db: DbSession) -> None:
    await questions_service.soft_delete_question(db, question_id)
