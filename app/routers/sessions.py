import asyncio
import uuid
from collections.abc import AsyncGenerator

from fastapi import APIRouter
from fastapi.responses import StreamingResponse

from app.db import async_session_factory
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
from app.services import events
from app.services import questions as questions_service
from app.services.sessions import ensure_active, get_session_or_404

# how long the stream waits before emitting a keepalive comment (seconds);
# keeps proxies/Cloud Run from closing an idle connection
STREAM_KEEPALIVE_SECONDS = 15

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


async def _questions_snapshot(code: str, participant_id: uuid.UUID | None) -> str:
    # short-lived session per snapshot: never hold a DB connection open for the
    # whole stream lifetime
    async with async_session_factory() as db:
        session = await get_session_or_404(db, code)
        questions = await questions_service.list_questions(db, session, participant_id)
        payload = QuestionListOut(session=SessionOut.model_validate(session), questions=questions)
    return payload.model_dump_json()


@router.get(
    "/{code}/stream",
    operation_id="stream_questions",
    responses=NOT_FOUND,
    include_in_schema=False,
)
async def stream_questions(code: str, participant_id: uuid.UUID | None = None) -> StreamingResponse:
    # validate + resolve the canonical code up-front so a bad code 404s before streaming
    async with async_session_factory() as db:
        session = await get_session_or_404(db, code)
        canonical = session.code

    async def event_stream() -> AsyncGenerator[str]:
        queue = events.subscribe(canonical)
        try:
            # push the current state immediately, then only when something changes
            yield f"data: {await _questions_snapshot(canonical, participant_id)}\n\n"
            while True:
                try:
                    await asyncio.wait_for(queue.get(), timeout=STREAM_KEEPALIVE_SECONDS)
                except TimeoutError:
                    yield ": keepalive\n\n"  # comment frame, ignored by EventSource
                    continue
                yield f"data: {await _questions_snapshot(canonical, participant_id)}\n\n"
        finally:
            events.unsubscribe(canonical, queue)

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",  # disable proxy buffering so frames flush live
        },
    )
