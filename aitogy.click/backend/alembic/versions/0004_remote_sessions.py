"""Short-lived grants for browser-to-device sessions."""

from alembic import op
import sqlalchemy as sa


revision = "0004_remote_sessions"
down_revision = "0003_workspace"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "remote_sessions",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column(
            "device_id",
            sa.String(128),
            sa.ForeignKey("devices.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.String(128),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("privileged", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_remote_sessions_device_active",
        "remote_sessions",
        ["device_id", "expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_remote_sessions_device_active", table_name="remote_sessions")
    op.drop_table("remote_sessions")
