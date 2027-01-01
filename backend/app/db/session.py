"""Database connections."""

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

type Sessions = async_sessionmaker[AsyncSession]


class Database:
    def __init__(self, url: str) -> None:
        # An error would otherwise quote the values it could not save, such as a caller's message.
        self.engine: AsyncEngine = create_async_engine(
            url, pool_size=15, pool_pre_ping=True, hide_parameters=True
        )
        self.sessions: Sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def ping(self) -> None:
        async with self.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def close(self) -> None:
        await self.engine.dispose()
