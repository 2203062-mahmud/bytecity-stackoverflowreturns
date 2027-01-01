"""Tests use their own database on the same Postgres server, never the real one."""

from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from app.config import get_settings
from app.db.models import Base
from app.db.session import Database

TEST_DATABASE = "golden_hour_test"


@pytest.fixture
async def database() -> AsyncIterator[Database]:
    url = make_url(get_settings().async_database_url)
    server = create_async_engine(url, isolation_level="AUTOCOMMIT")
    async with server.connect() as connection:
        query = text("SELECT 1 FROM pg_database WHERE datname = :name")
        if await connection.scalar(query, {"name": TEST_DATABASE}) is None:
            await connection.execute(text(f"CREATE DATABASE {TEST_DATABASE}"))
    await server.dispose()

    test_url = url.set(database=TEST_DATABASE).render_as_string(hide_password=False)
    database = Database(test_url)
    async with database.engine.begin() as connection:
        await connection.run_sync(Base.metadata.drop_all)
        await connection.run_sync(Base.metadata.create_all)
    yield database
    await database.close()
