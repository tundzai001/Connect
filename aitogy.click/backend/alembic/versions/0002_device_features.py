"""Inventory, tags, and audit history for Aitogy Connect."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


EMPTY_JSON = "'{}'::jsonb"

revision = "0002_device_features"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("inventory", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)))
    op.add_column("devices", sa.Column("tags", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)))
    op.add_column("devices", sa.Column("inventory_updated_at", sa.DateTime(timezone=True)))
    op.create_table(
        "audit_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("action", sa.String(120), nullable=False),
        sa.Column("actor_id", sa.String(128), nullable=False, server_default="system"),
        sa.Column("actor_email", sa.String(320), nullable=False, server_default="system"),
        sa.Column("device_id", sa.String(128), sa.ForeignKey("devices.id", ondelete="SET NULL")),
        sa.Column("metadata", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_audit_events_created", "audit_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_audit_events_created", table_name="audit_events")
    op.drop_table("audit_events")
    op.drop_column("devices", "inventory_updated_at")
    op.drop_column("devices", "tags")
    op.drop_column("devices", "inventory")
