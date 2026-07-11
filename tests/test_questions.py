from tests.factories import make_participant, make_question, make_session, make_vote


async def test_create_question(client, db_session):
    session = await make_session(db_session, code="TW-4001")
    participant = await make_participant(db_session, session, display_name="Rafael T.")
    response = await client.post(
        "/sessions/TW-4001/questions",
        json={"body": "Why contracts?", "participant_id": str(participant.id)},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["body"] == "Why contracts?"
    assert data["author_name"] == "Rafael T."
    assert data["votes"] == 0
    assert data["status"] == "open"


async def test_create_question_on_ended_session_409_but_get_works(client, db_session):
    session = await make_session(db_session, code="TW-4002", status="ended")
    participant = await make_participant(db_session, session)
    await make_question(db_session, session, participant, body="Frozen question")

    create = await client.post(
        "/sessions/TW-4002/questions",
        json={"body": "New?", "participant_id": str(participant.id)},
    )
    assert create.status_code == 409

    listing = await client.get("/sessions/TW-4002/questions")
    assert listing.status_code == 200
    assert listing.json()["session"]["status"] == "ended"
    assert [q["body"] for q in listing.json()["questions"]] == ["Frozen question"]


async def test_participant_from_other_session_rejected(client, db_session):
    await make_session(db_session, code="TW-4003", status="ended")
    other_participant_session = await make_session(db_session, code="TW-4004", status="ended")
    session = await make_session(db_session, code="TW-4005")
    stranger = await make_participant(db_session, other_participant_session)
    del other_participant_session

    response = await client.post(
        "/sessions/TW-4005/questions",
        json={"body": "Hi?", "participant_id": str(stranger.id)},
    )
    assert response.status_code == 404
    assert session.code == "TW-4005"


async def test_questions_ordering(client, db_session):
    session = await make_session(db_session, code="TW-4006")
    author = await make_participant(db_session, session)
    voters = [await make_participant(db_session, session) for _ in range(3)]

    await make_question(db_session, session, author, body="low", created_offset_s=0)
    q_high_late = await make_question(
        db_session, session, author, body="high-late", created_offset_s=2
    )
    q_high_early = await make_question(
        db_session, session, author, body="high-early", created_offset_s=1
    )
    q_answered = await make_question(
        db_session, session, author, body="answered", status="answered", created_offset_s=3
    )
    for voter in voters:
        await make_vote(db_session, q_answered, voter)
    for voter in voters[:2]:
        await make_vote(db_session, q_high_late, voter)
        await make_vote(db_session, q_high_early, voter)

    response = await client.get("/sessions/TW-4006/questions")
    bodies = [q["body"] for q in response.json()["questions"]]
    assert bodies == ["high-early", "high-late", "low", "answered"]


async def test_voted_by_me_flag(client, db_session):
    session = await make_session(db_session, code="TW-4007")
    alice = await make_participant(db_session, session, display_name="Alice")
    bob = await make_participant(db_session, session, display_name="Bob")
    question = await make_question(db_session, session, alice)
    await make_vote(db_session, question, alice)

    as_alice = await client.get(f"/sessions/TW-4007/questions?participant_id={alice.id}")
    as_bob = await client.get(f"/sessions/TW-4007/questions?participant_id={bob.id}")
    anonymous = await client.get("/sessions/TW-4007/questions")

    assert as_alice.json()["questions"][0]["voted_by_me"] is True
    assert as_bob.json()["questions"][0]["voted_by_me"] is False
    assert anonymous.json()["questions"][0]["voted_by_me"] is False
    assert all(r.json()["questions"][0]["votes"] == 1 for r in (as_alice, as_bob, anonymous))


async def test_mark_answered_and_undo(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-4008")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    answered = await client.patch(
        f"/questions/{question.id}", json={"status": "answered"}, headers=admin_headers
    )
    assert answered.status_code == 200
    assert answered.json()["status"] == "answered"
    assert answered.json()["answered_at"] is not None

    reopened = await client.patch(
        f"/questions/{question.id}", json={"status": "open"}, headers=admin_headers
    )
    assert reopened.json()["status"] == "open"
    assert reopened.json()["answered_at"] is None


async def test_moderation_requires_admin(client, db_session):
    session = await make_session(db_session, code="TW-4009")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    response = await client.patch(f"/questions/{question.id}", json={"status": "answered"})
    assert response.status_code == 401


async def test_soft_delete(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-4010")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    response = await client.delete(f"/questions/{question.id}", headers=admin_headers)
    assert response.status_code == 204

    listing = await client.get("/sessions/TW-4010/questions")
    assert listing.json()["questions"] == []
    await db_session.refresh(question)
    assert question.deleted_at is not None

    again = await client.delete(f"/questions/{question.id}", headers=admin_headers)
    assert again.status_code == 404


async def test_moderation_on_ended_session_409(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-4011", status="ended")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    patch = await client.patch(
        f"/questions/{question.id}", json={"status": "answered"}, headers=admin_headers
    )
    delete = await client.delete(f"/questions/{question.id}", headers=admin_headers)
    assert patch.status_code == 409
    assert delete.status_code == 409


async def test_openapi_smoke(client):
    response = await client.get("/openapi.json")
    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/sessions/{code}/questions" in paths
