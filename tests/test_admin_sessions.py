from tests.factories import make_participant, make_question, make_session, make_vote


async def test_create_session(client, admin_headers):
    response = await client.post(
        "/admin/sessions", json={"name": "Product On Rails"}, headers=admin_headers
    )
    assert response.status_code == 201
    data = response.json()
    assert data["status"] == "active"
    assert data["code"].startswith("POR-")


async def test_single_active_session_enforced(client, admin_headers):
    first = await client.post("/admin/sessions", json={"name": "One"}, headers=admin_headers)
    assert first.status_code == 201
    second = await client.post("/admin/sessions", json={"name": "Two"}, headers=admin_headers)
    assert second.status_code == 409


async def test_end_session_then_create_new(client, admin_headers):
    created = await client.post("/admin/sessions", json={"name": "One"}, headers=admin_headers)
    session_id = created.json()["id"]

    ended = await client.post(f"/admin/sessions/{session_id}/end", headers=admin_headers)
    assert ended.status_code == 200
    assert ended.json()["status"] == "ended"
    assert ended.json()["ended_at"] is not None

    again = await client.post(f"/admin/sessions/{session_id}/end", headers=admin_headers)
    assert again.status_code == 409

    new = await client.post("/admin/sessions", json={"name": "Two"}, headers=admin_headers)
    assert new.status_code == 201


async def test_list_sessions_with_counts(client, db_session, admin_headers):
    session = await make_session(db_session, name="Counted", status="ended")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)
    await make_vote(db_session, question, participant)
    deleted = await make_question(db_session, session, participant, body="Deleted one")
    deleted.deleted_at = question.created_at
    await db_session.flush()

    response = await client.get("/admin/sessions", headers=admin_headers)
    assert response.status_code == 200
    row = next(s for s in response.json() if s["name"] == "Counted")
    assert row["question_count"] == 1
    assert row["vote_count"] == 1
