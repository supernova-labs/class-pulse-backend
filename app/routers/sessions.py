import uuid

from fastapi import APIRouter

from app.deps import DbSession
from app.schemas import (
    ErrorResponse,
    ParticipantJoin,
    ParticipantOut,
    QuestionCreate,
    QuestionListOut,
    QuestionOut,
    SessionOut,
)
from app.services import questions as questions_service
from app.services.sessions import ensure_active, get_session_or_404

router = APIRouter(prefix="/sessions", tags=["public"])

NOT_FOUND = {404: {"model": ErrorResponse}}
NOT_FOUND_OR_ENDED = {404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}}


@router.post(
    "/{code}/participants",
    status_code=201,
    response_model=ParticipantOut,
    operation_id="join_session",
    responses=NOT_FOUND_OR_ENDED,
)
async def join_session(code: str, payload: ParticipantJoin, db: DbSession) -> ParticipantOut:
    session = await get_session_or_404(db, code, for_update=True)
    ensure_active(session)
    participant = await questions_service.join_session(db, session, payload.display_name)
    return ParticipantOut(
        participant_id=participant.id,
        display_name=participant.display_name,
        session=SessionOut.model_validate(session),
    )


@router.get(
    "/{code}/questions",
    response_model=QuestionListOut,
    operation_id="list_questions",
    responses=NOT_FOUND,
)
async def list_questions(
    code: str, db: DbSession, participant_id: uuid.UUID | None = None
) -> QuestionListOut:
    session = await get_session_or_404(db, code)
    questions = await questions_service.list_questions(db, session, participant_id)
    return QuestionListOut(session=SessionOut.model_validate(session), questions=questions)


@router.post(
    "/{code}/questions",
    status_code=201,
    response_model=QuestionOut,
    operation_id="create_question",
    responses=NOT_FOUND_OR_ENDED,
)
async def create_question(code: str, payload: QuestionCreate, db: DbSession) -> QuestionOut:
    session = await get_session_or_404(db, code, for_update=True)
    return await questions_service.create_question(
        db, session, payload.participant_id, payload.body
    )
