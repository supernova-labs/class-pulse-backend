from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Participant, Question, Session, Vote


async def make_session(db: AsyncSession, *, name="Test Workshop", code=None, status="active"):
    session = Session(
        name=name,
        code=code or f"TW-{abs(hash(name)) % 10000:04d}",
        status=status,
        ended_at=datetime.now(UTC) if status == "ended" else None,
    )
    db.add(session)
    await db.flush()
    return session


async def make_participant(db: AsyncSession, session, *, display_name="Tester"):
    participant = Participant(session_id=session.id, display_name=display_name)
    db.add(participant)
    await db.flush()
    return participant


async def make_question(
    db: AsyncSession,
    session,
    participant,
    *,
    body="A question?",
    status="open",
    created_offset_s=0,
):
    question = Question(
        session_id=session.id,
        participant_id=participant.id,
        body=body,
        status=status,
        answered_at=datetime.now(UTC) if status == "answered" else None,
        created_at=datetime.now(UTC) + timedelta(seconds=created_offset_s),
    )
    db.add(question)
    await db.flush()
    return question


async def make_vote(db: AsyncSession, question, participant):
    vote = Vote(question_id=question.id, participant_id=participant.id)
    db.add(vote)
    await db.flush()
    return vote
