from tests.factories import make_participant, make_question, make_session


async def test_vote_idempotent(client, db_session):
    session = await make_session(db_session, code="TW-5001")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    for _ in range(2):
        response = await client.put(
            f"/questions/{question.id}/vote?participant_id={participant.id}"
        )
        assert response.status_code == 204

    listing = await client.get("/sessions/TW-5001/questions")
    assert listing.json()["questions"][0]["votes"] == 1


async def test_unvote_and_idempotent(client, db_session):
    session = await make_session(db_session, code="TW-5002")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)
    await client.put(f"/questions/{question.id}/vote?participant_id={participant.id}")

    for _ in range(2):
        response = await client.delete(
            f"/questions/{question.id}/vote?participant_id={participant.id}"
        )
        assert response.status_code == 204

    listing = await client.get("/sessions/TW-5002/questions")
    assert listing.json()["questions"][0]["votes"] == 0


async def test_vote_on_ended_session_409(client, db_session):
    session = await make_session(db_session, code="TW-5003", status="ended")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    response = await client.put(f"/questions/{question.id}/vote?participant_id={participant.id}")
    assert response.status_code == 409


async def test_vote_on_deleted_question_404(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-5004")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)
    await client.delete(f"/questions/{question.id}", headers=admin_headers)

    response = await client.put(f"/questions/{question.id}/vote?participant_id={participant.id}")
    assert response.status_code == 404


async def test_vote_participant_from_other_session_404(client, db_session):
    session_a = await make_session(db_session, code="TW-5005", status="ended")
    session_b = await make_session(db_session, code="TW-5006")
    stranger = await make_participant(db_session, session_a)
    author = await make_participant(db_session, session_b)
    question = await make_question(db_session, session_b, author)

    response = await client.put(f"/questions/{question.id}/vote?participant_id={stranger.id}")
    assert response.status_code == 404
