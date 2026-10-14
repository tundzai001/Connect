"""Add username-based accounts while preserving optional invitation email."""

from alembic import op


revision = "0005_usernames"
down_revision = "0004_remote_sessions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS username VARCHAR(128)")
    op.execute(
        "UPDATE users SET username = lower(trim(email)) "
        "WHERE username IS NULL OR username = ''"
    )
    op.execute("ALTER TABLE users ALTER COLUMN email DROP NOT NULL")
    op.execute("ALTER TABLE users ALTER COLUMN username SET NOT NULL")
    op.execute("CREATE UNIQUE INDEX IF NOT EXISTS ix_users_username ON users(username)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_username")
    op.execute("ALTER TABLE users ALTER COLUMN email SET NOT NULL")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS username")
