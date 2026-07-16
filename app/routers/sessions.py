import asyncio
import uuid
from contextlib import suppress

from fastapi import APIRouter, HTTPException, WebSocket, WebSocketDisconnect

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


@router.websocket("/{code}/events")
async def session_events(websocket: WebSocket, code: str, db: DbSession) -> None:
    """Invalidation-only stream: signals that the question list changed, never the data.

    Ended sessions are accepted on purpose — the client needs the signal to notice
    the end. See ADR 0008.
    """
    try:
        await get_session_or_404(db, code)
    except HTTPException:
        await websocket.close(code=4004)
        return
    finally:
        # nothing here touches the database again: release the pooled connection
        # instead of pinning it for the lifetime of the socket
        await db.close()

    # subscribe before accepting: a commit landing between accept and subscribe would
    # be lost for good. Registering first only touches memory, and the context manager
    # still cleans up if the accept below fails.
    async with events.subscribe(code) as queue:
        await websocket.accept()
        # invalidate on connect: reconciles state after a reconnect, which the Cloud
        # Run 60-minute cap makes a normal path (ADR 0008)
        await websocket.send_json({"type": "changed"})
        forwarder = asyncio.create_task(_forward_signals(websocket, queue))
        try:
            await _wait_for_disconnect(websocket)
        finally:
            forwarder.cancel()
            with suppress(asyncio.CancelledError):
                await forwarder


async def _forward_signals(websocket: WebSocket, queue: asyncio.Queue[None]) -> None:
    with suppress(WebSocketDisconnect):
        while True:
            await queue.get()
            await websocket.send_json({"type": "changed"})


async def _wait_for_disconnect(websocket: WebSocket) -> None:
    # the client is not expected to send anything; reading anyway drops an idle
    # subscriber as soon as it goes away instead of at the next publish
    while True:
        message = await websocket.receive()
        if message["type"] == "websocket.disconnect":
            return
