import uuid
from datetime import UTC, datetime

from fastapi import HTTPException
from sqlalchemy import case, delete, false, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Participant, Question, Session, Vote
from app.schemas import QuestionOut
from app.services import events
from app.services.sessions import ensure_active


async def get_participant_in_session(
    db: AsyncSession, participant_id: uuid.UUID, session_id: uuid.UUID
) -> Participant:
    participant = await db.get(Participant, participant_id)
    if participant is None or participant.session_id != session_id:
        raise HTTPException(404, "Participant not found in this session")
    return participant


async def join_session(db: AsyncSession, session: Session, display_name: str | None) -> Participant:
    name = (display_name or "").strip()
    if not name:
        count = await db.scalar(
            select(func.count())
            .select_from(Participant)
            .where(Participant.session_id == session.id)
        )
        name = f"Guest {count + 1:02d}"
    participant = Participant(session_id=session.id, display_name=name)
    db.add(participant)
    await db.commit()
    return participant


async def list_questions(
    db: AsyncSession, session: Session, participant_id: uuid.UUID | None
) -> list[QuestionOut]:
    votes = func.count(Vote.participant_id)
    if participant_id is not None:
        voted_by_me = func.coalesce(func.bool_or(Vote.participant_id == participant_id), false())
    else:
        voted_by_me = false()
    stmt = (
        select(Question, Participant.display_name, votes, voted_by_me)
        .join(Participant, Participant.id == Question.participant_id)
        .outerjoin(Vote, Vote.question_id == Question.id)
        .where(Question.session_id == session.id, Question.deleted_at.is_(None))
        .group_by(Question.id, Participant.display_name)
        .order_by(
            case((Question.status == "answered", 1), else_=0),
            votes.desc(),
            Question.created_at.asc(),
        )
    )
    result = await db.execute(stmt)
    return [
        _question_out(question, author_name, vote_count, voted)
        for question, author_name, vote_count, voted in result.all()
    ]


def _question_out(
    question: Question, author_name: str | None, votes: int, voted_by_me: bool
) -> QuestionOut:
    return QuestionOut(
        id=question.id,
        body=question.body,
        status=question.status,
        votes=votes,
        voted_by_me=voted_by_me,
        author_name=author_name or "Guest",
        answered_at=question.answered_at,
        created_at=question.created_at,
    )


async def create_question(
    db: AsyncSession, session: Session, participant_id: uuid.UUID, body: str
) -> QuestionOut:
    ensure_active(session)
    participant = await get_participant_in_session(db, participant_id, session.id)
    question = Question(session_id=session.id, participant_id=participant.id, body=body)
    db.add(question)
    await db.commit()
    events.publish(session.code)
    return _question_out(question, participant.display_name, votes=0, voted_by_me=False)


async def get_question_with_session(
    db: AsyncSession, question_id: uuid.UUID
) -> tuple[Question, Session]:
    # locks the session row so writes serialize against end_session
    row = (
        await db.execute(
            select(Question, Session)
            .join(Session, Session.id == Question.session_id)
            .where(Question.id == question_id, Question.deleted_at.is_(None))
            .with_for_update(of=Session)
        )
    ).first()
    if row is None:
        raise HTTPException(404, "Question not found")
    return row[0], row[1]


async def vote(db: AsyncSession, question_id: uuid.UUID, participant_id: uuid.UUID) -> None:
    question, session = await get_question_with_session(db, question_id)
    ensure_active(session)
    await get_participant_in_session(db, participant_id, session.id)
    db.add(Vote(question_id=question.id, participant_id=participant_id))
    # read the code before the rollback below expires the identity map
    code = session.code
    try:
        await db.commit()
    except IntegrityError:
        await db.rollback()  # already voted: idempotent no-op, nothing to publish
    else:
        events.publish(code)


async def unvote(db: AsyncSession, question_id: uuid.UUID, participant_id: uuid.UUID) -> None:
    question, session = await get_question_with_session(db, question_id)
    ensure_active(session)
    await get_participant_in_session(db, participant_id, session.id)
    result = await db.execute(
        delete(Vote).where(Vote.question_id == question.id, Vote.participant_id == participant_id)
    )
    await db.commit()
    if result.rowcount:  # no vote to remove: idempotent no-op, nothing to publish
        events.publish(session.code)


async def moderate_question(db: AsyncSession, question_id: uuid.UUID, status: str) -> QuestionOut:
    question, session = await get_question_with_session(db, question_id)
    ensure_active(session)
    question.status = status
    question.answered_at = datetime.now(UTC) if status == "answered" else None
    await db.commit()
    events.publish(session.code)
    return await _reload_question_out(db, question)


async def soft_delete_question(db: AsyncSession, question_id: uuid.UUID) -> None:
    question, session = await get_question_with_session(db, question_id)
    ensure_active(session)
    question.deleted_at = datetime.now(UTC)
    await db.commit()
    events.publish(session.code)


async def _reload_question_out(db: AsyncSession, question: Question) -> QuestionOut:
    votes = await db.scalar(
        select(func.count()).select_from(Vote).where(Vote.question_id == question.id)
    )
    author_name = await db.scalar(
        select(Participant.display_name).where(Participant.id == question.participant_id)
    )
    return _question_out(question, author_name, votes or 0, voted_by_me=False)
