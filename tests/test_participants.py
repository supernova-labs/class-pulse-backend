from tests.factories import make_session


async def test_join_with_name(client, db_session):
    await make_session(db_session, code="TW-1111")
    response = await client.post(
        "/sessions/TW-1111/participants", json={"display_name": "Marina C."}
    )
    assert response.status_code == 201
    data = response.json()
    assert data["display_name"] == "Marina C."
    assert data["session"]["code"] == "TW-1111"
    assert data["participant_id"]


async def test_join_without_name_gets_guest_number(client, db_session):
    await make_session(db_session, code="TW-2222")
    first = await client.post("/sessions/TW-2222/participants", json={})
    second = await client.post("/sessions/TW-2222/participants", json={"display_name": "  "})
    assert first.json()["display_name"] == "Guest 01"
    assert second.json()["display_name"] == "Guest 02"


async def test_join_unknown_code_404(client):
    response = await client.post("/sessions/XX-0000/participants", json={})
    assert response.status_code == 404


async def test_join_ended_session_409(client, db_session):
    await make_session(db_session, code="TW-3333", status="ended")
    response = await client.post("/sessions/TW-3333/participants", json={})
    assert response.status_code == 409
