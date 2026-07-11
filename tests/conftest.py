import asyncio
import os
from collections.abc import AsyncGenerator

import pytest
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from alembic import command
from app.db import get_db
from app.main import app
from app.security import admin_token

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    "postgresql+asyncpg://classpulse:classpulse@localhost:5432/classpulse_test",
)


def _run_migrations(url: str, revision: str) -> None:
    config = Config("alembic.ini")
    config.attributes["sqlalchemy_url"] = url
    if revision == "head":
        command.upgrade(config, revision)
    else:
        command.downgrade(config, revision)


@pytest.fixture(scope="session")
async def engine():
    os.environ["DATABASE_URL"] = TEST_DATABASE_URL
    # alembic env.py calls asyncio.run, so it must run outside the test event loop.
    # Downgrade first: e2e runs (or a crashed one) may have left data behind.
    await asyncio.to_thread(_run_migrations, TEST_DATABASE_URL, "base")
    await asyncio.to_thread(_run_migrations, TEST_DATABASE_URL, "head")
    engine = create_async_engine(TEST_DATABASE_URL)
    yield engine
    await engine.dispose()
    await asyncio.to_thread(_run_migrations, TEST_DATABASE_URL, "base")


@pytest.fixture
async def db_session(engine) -> AsyncGenerator[AsyncSession]:
    async with engine.connect() as connection:
        transaction = await connection.begin()
        session = AsyncSession(
            bind=connection,
            join_transaction_mode="create_savepoint",
            expire_on_commit=False,
        )
        try:
            yield session
        finally:
            await session.close()
            await transaction.rollback()


@pytest.fixture
async def client(db_session) -> AsyncGenerator[AsyncClient]:
    app.dependency_overrides[get_db] = lambda: db_session
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as client:
        yield client
    app.dependency_overrides.clear()


@pytest.fixture
def admin_headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {admin_token()}"}
