from collections.abc import AsyncIterator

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

    async def create_schema(self) -> None:
        from . import entities  # noqa: F401 - register mapped tables

        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)
            await connection.execute(
                text("ALTER TABLE users ADD COLUMN IF NOT EXISTS username VARCHAR(128)")
            )
            await connection.execute(
                text(
                    "UPDATE users SET username = lower(trim(email)) "
                    "WHERE username IS NULL OR username = ''"
                )
            )
            await connection.execute(text("ALTER TABLE users ALTER COLUMN email DROP NOT NULL"))
            await connection.execute(text("ALTER TABLE users ALTER COLUMN username SET NOT NULL"))
            await connection.execute(
                text("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users(username)")
            )
            await connection.execute(
                text(
                    "ALTER TABLE devices ADD COLUMN IF NOT EXISTS "
                    "device_token_hash VARCHAR(128)"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE devices ADD COLUMN IF NOT EXISTS "
                    "provisioned BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE devices ADD COLUMN IF NOT EXISTS "
                    "inventory JSONB NOT NULL DEFAULT '{}'::jsonb"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE devices ADD COLUMN IF NOT EXISTS "
                    "tags JSONB NOT NULL DEFAULT '{}'::jsonb"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE devices ADD COLUMN IF NOT EXISTS "
                    "inventory_updated_at TIMESTAMPTZ"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE devices ADD COLUMN IF NOT EXISTS "
                    "group_id VARCHAR(128)"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE network_members ADD COLUMN IF NOT EXISTS "
                    "sudo_allowed BOOLEAN NOT NULL DEFAULT FALSE"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
                    "can_view_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
                    "can_manage_fixed_bases BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE users ADD COLUMN IF NOT EXISTS "
                    "can_manage_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE network_members ADD COLUMN IF NOT EXISTS "
                    "can_manage_fixed_bases BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            await connection.execute(
                text(
                    "ALTER TABLE network_members ADD COLUMN IF NOT EXISTS "
                    "can_manage_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE"
                )
            )
            await connection.execute(
                text(
                    "DO $$ BEGIN "
                    "IF NOT EXISTS (SELECT 1 FROM pg_constraint c "
                    "JOIN pg_class t ON t.oid = c.conrelid "
                    "WHERE t.relname = 'devices' AND c.contype = 'f' "
                    "AND pg_get_constraintdef(c.oid) LIKE "
                    "'FOREIGN KEY (group_id) REFERENCES device_groups(id)%') THEN "
                    "ALTER TABLE devices ADD CONSTRAINT fk_devices_group_id "
                    "FOREIGN KEY (group_id) REFERENCES device_groups(id) ON DELETE SET NULL; "
                    "END IF; END $$"
                )
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS audit_events ("
                    "id BIGSERIAL PRIMARY KEY, action VARCHAR(120) NOT NULL, "
                    "actor_id VARCHAR(128) NOT NULL DEFAULT 'system', "
                    "actor_email VARCHAR(320) NOT NULL DEFAULT 'system', "
                    "device_id VARCHAR(128) REFERENCES devices(id) ON DELETE SET NULL, "
                    "metadata JSONB NOT NULL DEFAULT '{}'::jsonb, "
                    "created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()"
                    ")"
                )
            )
            await connection.execute(
                text("CREATE INDEX IF NOT EXISTS ix_audit_events_created ON audit_events(created_at DESC)")
            )
            await connection.execute(
                text(
                    "CREATE TABLE IF NOT EXISTS alembic_version "
                    "(version_num VARCHAR(32) NOT NULL PRIMARY KEY)"
                )
            )
            # ponytail: this table is a single deployment marker, so keep one
            # row instead of maintaining a second migration mechanism here.
            await connection.execute(text("DELETE FROM alembic_version"))
            await connection.execute(
                text(
                    "INSERT INTO alembic_version(version_num) VALUES ('0006_base_permissions')"
                )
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
