import secrets
import unicodedata
import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Question, Session, Vote
from app.services import events

CODE_ATTEMPTS = 5


def generate_session_code(name: str) -> str:
    normalized = unicodedata.normalize("NFKD", name)
    initials = "".join(
        word[0] for word in normalized.split() if word[0].isascii() and word[0].isalpha()
    )
    prefix = initials.upper()[:4] or "CP"
    return f"{prefix}-{secrets.randbelow(10000):04d}"


async def get_session_or_404(db: AsyncSession, code: str, *, for_update: bool = False) -> Session:
    # for_update serializes writers against end_session, making the
    # active-status check race-free (ended sessions are truly read-only)
    stmt = select(Session).where(Session.code == code)
    if for_update:
        stmt = stmt.with_for_update()
    session = await db.scalar(stmt)
    if session is None:
        raise HTTPException(404, "Session not found")
    return session


def ensure_active(session: Session) -> None:
    if session.status != "active":
        raise HTTPException(409, "Session has ended")


async def create_session(db: AsyncSession, name: str) -> Session:
    for _ in range(CODE_ATTEMPTS):
        session = Session(name=name, code=generate_session_code(name))
        db.add(session)
        try:
            await db.commit()
        except IntegrityError as exc:
            await db.rollback()
            if "uq_sessions_one_active" in str(exc.orig):
                raise HTTPException(409, "An active session already exists") from exc
            continue  # code collision, retry with fresh digits
        return session
    raise HTTPException(500, "Could not generate a unique session code")


async def end_session(db: AsyncSession, session_id: uuid.UUID) -> Session:
    session = await db.get(Session, session_id, with_for_update=True)
    if session is None:
        raise HTTPException(404, "Session not found")
    ensure_active(session)
    session.status = "ended"
    session.ended_at = datetime.now(UTC)
    await db.commit()
    events.publish(session.code)
    return session


async def list_sessions_with_counts(db: AsyncSession) -> list[tuple[Session, int, int]]:
    question_count = (
        select(func.count())
        .where(Question.session_id == Session.id, Question.deleted_at.is_(None))
        .scalar_subquery()
    )
    vote_count = (
        select(func.count())
        .select_from(Vote)
        .join(Question, Question.id == Vote.question_id)
        .where(Question.session_id == Session.id, Question.deleted_at.is_(None))
        .scalar_subquery()
    )
    stmt = select(Session, question_count, vote_count).order_by(Session.created_at.desc())
    result = await db.execute(stmt)
    return [(row[0], row[1], row[2]) for row in result.all()]
