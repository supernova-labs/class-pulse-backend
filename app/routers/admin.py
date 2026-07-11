import uuid

from fastapi import APIRouter, Depends, HTTPException

from app.deps import DbSession, require_admin
from app.schemas import (
    AdminSessionOut,
    ErrorResponse,
    LoginRequest,
    SessionCreate,
    SessionOut,
    TokenResponse,
)
from app.security import admin_token, verify_password
from app.services import sessions as sessions_service

router = APIRouter(prefix="/admin", tags=["admin"])

ADMIN_401 = {401: {"model": ErrorResponse}}


@router.post(
    "/login",
    response_model=TokenResponse,
    operation_id="admin_login",
    responses=ADMIN_401,
)
async def admin_login(payload: LoginRequest) -> TokenResponse:
    if not verify_password(payload.password):
        raise HTTPException(401, "Invalid password")
    return TokenResponse(token=admin_token())


@router.post(
    "/sessions",
    status_code=201,
    response_model=SessionOut,
    operation_id="create_session",
    dependencies=[Depends(require_admin)],
    responses={**ADMIN_401, 409: {"model": ErrorResponse}},
)
async def create_session(payload: SessionCreate, db: DbSession) -> SessionOut:
    session = await sessions_service.create_session(db, payload.name)
    return SessionOut.model_validate(session)


@router.post(
    "/sessions/{session_id}/end",
    response_model=SessionOut,
    operation_id="end_session",
    dependencies=[Depends(require_admin)],
    responses={**ADMIN_401, 404: {"model": ErrorResponse}, 409: {"model": ErrorResponse}},
)
async def end_session(session_id: uuid.UUID, db: DbSession) -> SessionOut:
    session = await sessions_service.end_session(db, session_id)
    return SessionOut.model_validate(session)


@router.get(
    "/sessions",
    response_model=list[AdminSessionOut],
    operation_id="list_sessions",
    dependencies=[Depends(require_admin)],
    responses=ADMIN_401,
)
async def list_sessions(db: DbSession) -> list[AdminSessionOut]:
    rows = await sessions_service.list_sessions_with_counts(db)
    return [
        AdminSessionOut(
            **SessionOut.model_validate(session).model_dump(),
            question_count=question_count,
            vote_count=vote_count,
        )
        for session, question_count, vote_count in rows
    ]
