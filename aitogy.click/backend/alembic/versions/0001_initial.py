"""Initial Aitogy Connect schema."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


EMPTY_JSON = "'{}'::jsonb"

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("username", sa.String(128), nullable=False, unique=True),
        sa.Column("email", sa.String(320), unique=True),
        sa.Column("display_name", sa.String(160), nullable=False, server_default=""),
        sa.Column("password_hash", sa.Text()),
        sa.Column("role", sa.String(24), nullable=False, server_default="member"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False, server_default=""),
        sa.Column("hostname", sa.String(255), nullable=False, server_default=""),
        sa.Column("platform", sa.String(80), nullable=False, server_default="linux"),
        sa.Column("architecture", sa.String(80), nullable=False, server_default=""),
        sa.Column("agent_version", sa.String(80), nullable=False, server_default=""),
        sa.Column("status", sa.String(24), nullable=False, server_default="offline"),
        sa.Column("transport", sa.String(24), nullable=False, server_default="none"),
        sa.Column("mqtt_connected", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("websocket_connected", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("device_token_hash", sa.String(128)),
        sa.Column("provisioned", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("last_seen_at", sa.DateTime(timezone=True)),
        sa.Column("capabilities", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_devices_status_last_seen", "devices", ["status", "last_seen_at"])
    op.create_table(
        "commands",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("device_id", sa.String(128), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command_type", sa.String(80), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)),
        sa.Column("status", sa.String(24), nullable=False, server_default="queued"),
        sa.Column("transport", sa.String(24), nullable=False, server_default="none"),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("acknowledged_at", sa.DateTime(timezone=True)),
        sa.Column("result", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)),
    )
    op.create_index("ix_commands_device_issued", "commands", ["device_id", "issued_at"])
    op.create_index("ix_commands_status_expires", "commands", ["status", "expires_at"])
    op.create_table(
        "agent_events",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("device_id", sa.String(128), sa.ForeignKey("devices.id", ondelete="CASCADE"), nullable=False),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("payload", postgresql.JSONB(), nullable=False, server_default=sa.text(EMPTY_JSON)),
        sa.Column("received_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_agent_events_device_received", "agent_events", ["device_id", "received_at"])


def downgrade() -> None:
    op.drop_index("ix_agent_events_device_received", table_name="agent_events")
    op.drop_table("agent_events")
    op.drop_index("ix_commands_status_expires", table_name="commands")
    op.drop_index("ix_commands_device_issued", table_name="commands")
    op.drop_table("commands")
    op.drop_index("ix_devices_status_last_seen", table_name="devices")
    op.drop_table("devices")
    op.drop_table("users")
