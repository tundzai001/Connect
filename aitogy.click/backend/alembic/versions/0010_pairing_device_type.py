"""Store the Pi role on pairing tokens and allow unassigned Base GNSS tokens."""

from alembic import op
import sqlalchemy as sa

revision = "0010_pairing_device_type"
down_revision = "0009_rover_firmware_releases"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("pairing_tokens", sa.Column("device_type", sa.String(32), nullable=True))
    op.add_column("pairing_tokens", sa.Column("target_device_id", sa.String(128), nullable=True))
    for column in ("network_id", "group_id"):
        op.alter_column("pairing_tokens", column, existing_type=sa.String(128), nullable=True)


def downgrade():
    for column in ("network_id", "group_id"):
        op.alter_column("pairing_tokens", column, existing_type=sa.String(128), nullable=False)
    op.drop_column("pairing_tokens", "target_device_id")
    op.drop_column("pairing_tokens", "device_type")
