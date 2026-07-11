import re

from app.services import sessions as sessions_service
from app.services.sessions import generate_session_code
from tests.factories import make_session


def test_code_format_from_initials():
    assert re.fullmatch(r"POR-\d{4}", generate_session_code("Product On Rails"))


def test_code_strips_accents():
    assert re.fullmatch(r"PQD-\d{4}", generate_session_code("Princípios Que Duram"))


def test_code_caps_at_four_initials():
    assert re.fullmatch(r"ABCD-\d{4}", generate_session_code("A B C D E F"))


def test_code_fallback_for_non_alpha():
    assert re.fullmatch(r"CP-\d{4}", generate_session_code("123 456"))


async def test_code_collision_retries(client, db_session, admin_headers, monkeypatch):
    await make_session(db_session, name="Test Workshop", code="TW-0001", status="ended")
    # commit fixture data: the service rolls back on collision, which would wipe
    # anything still pending in the current savepoint
    await db_session.commit()
    values = iter([1, 1, 42])
    monkeypatch.setattr(sessions_service.secrets, "randbelow", lambda _n: next(values))
    response = await client.post(
        "/admin/sessions", json={"name": "Test Workshop"}, headers=admin_headers
    )
    assert response.status_code == 201
    assert response.json()["code"] == "TW-0042"
