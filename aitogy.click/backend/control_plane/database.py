from collections.abc import AsyncIterator
from pathlib import Path

from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import Settings


class Base(DeclarativeBase):
    pass


class Database:
    def __init__(self, settings: Settings) -> None:
        self.engine: AsyncEngine = create_async_engine(
            settings.database_url,
            pool_pre_ping=True,
            pool_recycle=1800,
            pool_size=settings.db_pool_size,
            max_overflow=settings.db_max_overflow,
            pool_timeout=settings.db_pool_timeout_seconds,
        )
        self.sessions = async_sessionmaker(self.engine, expire_on_commit=False)

    async def require_current_schema(self) -> None:
        migrations = Path(__file__).resolve().parents[1] / "alembic"
        expected = set(ScriptDirectory(str(migrations)).get_heads())
        async with self.engine.connect() as connection:
            current = set(await connection.run_sync(
                lambda sync_connection: MigrationContext.configure(sync_connection).get_current_heads()
            ))
        if current != expected:
            current_label = ", ".join(sorted(current)) or "unversioned"
            raise RuntimeError(
                f"Database schema is at {current_label}; expected {', '.join(sorted(expected))}. "
                "From aitogy.click, run: python -m alembic -c backend/alembic.ini upgrade head"
            )

    async def session(self) -> AsyncIterator[AsyncSession]:
        async with self.sessions() as session:
            yield session

    async def close(self) -> None:
        await self.engine.dispose()

    async def ping(self) -> bool:
        try:
            async with self.engine.connect() as connection:
                await connection.execute(text("SELECT 1"))
            return True
        except Exception:
            return False
