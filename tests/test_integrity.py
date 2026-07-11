import pytest
from sqlalchemy.exc import IntegrityError

from app.models import Question
from tests.factories import make_participant, make_session


async def test_question_author_must_belong_to_session(db_session):
    session_a = await make_session(db_session, code="TW-6001", status="ended")
    session_b = await make_session(db_session, code="TW-6002")
    stranger = await make_participant(db_session, session_a)

    db_session.add(
        Question(session_id=session_b.id, participant_id=stranger.id, body="Cross-session?")
    )
    with pytest.raises(IntegrityError):
        await db_session.flush()
