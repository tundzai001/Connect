from collections.abc import AsyncIterator

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from .config import Settings


class Base(DeclarativeBase):
    pass


def _sync_add_missing_columns(connection) -> None:
    if connection.dialect.name != "postgresql":
        return
    for table in Base.metadata.sorted_tables:
        for col in table.columns:
            if col.primary_key:
                continue
            col_type = col.type.compile(connection.dialect)
            default_clause = ""
            if col.server_default is not None:
                default_clause = f" DEFAULT {col.server_default.arg}"
            elif col.default is not None and hasattr(col.default, "arg"):
                arg = col.default.arg
                if isinstance(arg, bool):
                    default_clause = f" DEFAULT {str(arg).upper()}"
                elif isinstance(arg, (int, float)):
                    default_clause = f" DEFAULT {arg}"
                elif isinstance(arg, str):
                    escaped = arg.replace("'", "''")
                    default_clause = f" DEFAULT '{escaped}'"
            elif col.type.__class__.__name__ == "JSONB":
                default_clause = " DEFAULT '{}'::jsonb"
            stmt = f'ALTER TABLE "{table.name}" ADD COLUMN IF NOT EXISTS "{col.name}" {col_type}{default_clause}'
            connection.execute(text(stmt))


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

    async def create_schema(self) -> None:
        from . import entities  # noqa: F401 - register mapped tables

        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.run_sync(_sync_add_missing_columns)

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
