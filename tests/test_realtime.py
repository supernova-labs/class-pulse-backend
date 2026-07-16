import asyncio
from typing import Any

import pytest

from app.main import app
from app.services import events
from tests.factories import make_participant, make_question, make_session, make_vote

# Starlette's TestClient is unusable here: it drives the app from its own event loop,
# while the asyncpg connection behind db_session belongs to the session-scoped test
# loop (ADR 0007). Calling the ASGI app directly keeps everything on one loop and
# leaves the savepoint harness and dependency_overrides untouched.


class WebSocketHarness:
    def __init__(self, path: str) -> None:
        self._to_app: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._from_app: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        self._path = path
        self._task: asyncio.Task[None] | None = None

    async def __aenter__(self) -> "WebSocketHarness":
        scope = {
            "type": "websocket",
            "asgi": {"version": "3.0", "spec_version": "2.3"},
            "http_version": "1.1",
            "scheme": "ws",
            "path": self._path,
            "raw_path": self._path.encode(),
            "query_string": b"",
            "root_path": "",
            "headers": [(b"host", b"test")],
            "client": ("127.0.0.1", 12345),
            "server": ("test", 80),
            "subprotocols": [],
        }
        self._task = asyncio.create_task(app(scope, self._to_app.get, self._from_app.put))
        await self._to_app.put({"type": "websocket.connect"})
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        await self._to_app.put({"type": "websocket.disconnect", "code": 1005})
        assert self._task is not None
        await asyncio.wait_for(self._task, timeout=2)

    async def receive(self, timeout: float = 2) -> dict[str, Any]:
        return await asyncio.wait_for(self._from_app.get(), timeout)


async def test_unknown_code_closes_with_4004(client, db_session):
    async with WebSocketHarness("/sessions/NOPE-0000/events") as ws:
        assert await ws.receive() == {"type": "websocket.close", "code": 4004, "reason": ""}


async def test_publish_reaches_the_socket(client, db_session):
    await make_session(db_session, code="TW-7001")

    async with WebSocketHarness("/sessions/TW-7001/events") as ws:
        await _expect_accept_then_initial_signal(ws)
        events.publish("TW-7001")
        await _expect_changed(ws)


async def test_ended_session_is_accepted(client, db_session):
    await make_session(db_session, code="TW-7002", status="ended")

    async with WebSocketHarness("/sessions/TW-7002/events") as ws:
        await _expect_accept_then_initial_signal(ws)


async def test_initial_signal_then_silence_until_a_publish(client, db_session):
    await make_session(db_session, code="TW-7003")

    async with WebSocketHarness("/sessions/TW-7003/events") as ws:
        await _expect_accept_then_initial_signal(ws)
        with pytest.raises(TimeoutError):
            await ws.receive(timeout=0.1)


async def test_disconnect_removes_the_subscriber(client, db_session):
    await make_session(db_session, code="TW-7004")

    async with WebSocketHarness("/sessions/TW-7004/events") as ws:
        await _expect_accept_then_initial_signal(ws)
    assert "TW-7004" not in events._subscribers


async def test_subscription_is_registered_before_the_accept(client, db_session):
    # a commit landing between accept and subscribe would be lost for good, so the
    # subscriber must already exist by the time the client can observe the accept
    await make_session(db_session, code="TW-7005")

    async with WebSocketHarness("/sessions/TW-7005/events") as ws:
        assert (await ws.receive())["type"] == "websocket.accept"
        assert events._subscribers.get("TW-7005")
        await _expect_changed(ws)


async def _expect_accept_then_initial_signal(ws: WebSocketHarness) -> None:
    assert (await ws.receive())["type"] == "websocket.accept"
    await _expect_changed(ws)


async def _expect_changed(ws: WebSocketHarness) -> None:
    message = await ws.receive()
    assert message["type"] == "websocket.send"
    assert message["text"] == '{"type":"changed"}'


# --- publish sites -----------------------------------------------------------------


async def test_create_question_publishes(client, db_session):
    session = await make_session(db_session, code="TW-7100")
    participant = await make_participant(db_session, session)

    async with events.subscribe("TW-7100") as queue:
        response = await client.post(
            "/sessions/TW-7100/questions",
            json={"participant_id": str(participant.id), "body": "Why?"},
        )
        assert response.status_code == 201
        assert queue.qsize() == 1


async def test_vote_publishes_once_and_duplicate_vote_does_not(client, db_session):
    session = await make_session(db_session, code="TW-7101")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    async with events.subscribe("TW-7101") as queue:
        assert (
            await client.put(f"/questions/{question.id}/vote?participant_id={participant.id}")
        ).status_code == 204
        assert queue.qsize() == 1
        queue.get_nowait()

        assert (
            await client.put(f"/questions/{question.id}/vote?participant_id={participant.id}")
        ).status_code == 204
        assert queue.empty()


async def test_unvote_publishes_only_when_a_vote_was_removed(client, db_session):
    session = await make_session(db_session, code="TW-7102")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)
    await make_vote(db_session, question, participant)

    async with events.subscribe("TW-7102") as queue:
        assert (
            await client.delete(f"/questions/{question.id}/vote?participant_id={participant.id}")
        ).status_code == 204
        assert queue.qsize() == 1
        queue.get_nowait()

        assert (
            await client.delete(f"/questions/{question.id}/vote?participant_id={participant.id}")
        ).status_code == 204
        assert queue.empty()


async def test_moderate_publishes(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-7103")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    async with events.subscribe("TW-7103") as queue:
        response = await client.patch(
            f"/questions/{question.id}", json={"status": "answered"}, headers=admin_headers
        )
        assert response.status_code == 200
        assert queue.qsize() == 1


async def test_delete_publishes(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-7104")
    participant = await make_participant(db_session, session)
    question = await make_question(db_session, session, participant)

    async with events.subscribe("TW-7104") as queue:
        response = await client.delete(f"/questions/{question.id}", headers=admin_headers)
        assert response.status_code == 204
        assert queue.qsize() == 1


async def test_end_session_publishes(client, db_session, admin_headers):
    session = await make_session(db_session, code="TW-7105")

    async with events.subscribe("TW-7105") as queue:
        response = await client.post(f"/admin/sessions/{session.id}/end", headers=admin_headers)
        assert response.status_code == 200
        assert queue.qsize() == 1


async def test_join_session_does_not_publish(client, db_session):
    await make_session(db_session, code="TW-7106")

    async with events.subscribe("TW-7106") as queue:
        response = await client.post("/sessions/TW-7106/participants", json={"display_name": "Ana"})
        assert response.status_code == 201
        assert queue.empty()
