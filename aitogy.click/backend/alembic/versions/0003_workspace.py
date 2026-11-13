"""Networks, groups, memberships, invitations, and pairing tokens."""

from alembic import op
import sqlalchemy as sa


SET_NULL = "SET NULL"
USERS_ID = "users.id"
NETWORKS_ID = "networks.id"

revision = "0003_workspace"
down_revision = "0002_device_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "networks",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("owner_id", sa.String(128), sa.ForeignKey(USERS_ID, ondelete=SET_NULL)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_table(
        "device_groups",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("network_id", sa.String(128), sa.ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("network_id", "name", name="uq_device_groups_network_name"),
    )
    op.create_table(
        "network_members",
        sa.Column("id", sa.BigInteger(), autoincrement=True, primary_key=True),
        sa.Column("network_id", sa.String(128), sa.ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.String(128), sa.ForeignKey(USERS_ID, ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(24), nullable=False, server_default="member"),
        sa.Column("sudo_allowed", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("network_id", "user_id", name="uq_network_membership"),
    )
    op.create_table(
        "network_invitations",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("network_id", sa.String(128), sa.ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("role", sa.String(24), nullable=False, server_default="member"),
        sa.Column("status", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("created_by", sa.String(128), sa.ForeignKey(USERS_ID, ondelete=SET_NULL)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "pairing_tokens",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("token_hash", sa.String(128), nullable=False, unique=True),
        sa.Column("network_id", sa.String(128), sa.ForeignKey(NETWORKS_ID, ondelete="CASCADE"), nullable=False),
        sa.Column("group_id", sa.String(128), sa.ForeignKey("device_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by", sa.String(128), sa.ForeignKey(USERS_ID, ondelete=SET_NULL)),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column("device_id", sa.String(128), sa.ForeignKey("devices.id", ondelete=SET_NULL)),
    )
    op.add_column("devices", sa.Column("group_id", sa.String(128)))
    op.create_foreign_key(
        "fk_devices_group_id",
        "devices",
        "device_groups",
        ["group_id"],
        ["id"],
        ondelete=SET_NULL,
    )
    op.create_index("ix_device_groups_network", "device_groups", ["network_id"])
    op.create_index("ix_network_members_user", "network_members", ["user_id"])
    op.create_index(
        "ix_network_invitations_email_status",
        "network_invitations",
        ["email", "status"],
    )
    op.create_index("ix_pairing_tokens_expires", "pairing_tokens", ["expires_at"])


def downgrade() -> None:
    op.drop_index("ix_pairing_tokens_expires", table_name="pairing_tokens")
    op.drop_index("ix_network_invitations_email_status", table_name="network_invitations")
    op.drop_index("ix_network_members_user", table_name="network_members")
    op.drop_index("ix_device_groups_network", table_name="device_groups")
    op.drop_constraint("fk_devices_group_id", "devices", type_="foreignkey")
    op.drop_column("devices", "group_id")
    op.drop_table("pairing_tokens")
    op.drop_table("network_invitations")
    op.drop_table("network_members")
    op.drop_table("device_groups")
    op.drop_table("networks")
