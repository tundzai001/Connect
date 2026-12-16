"""Allow a device to belong directly to a project without a group."""

from alembic import op
import sqlalchemy as sa

revision = "0011_direct_device_project"
down_revision = "0010_pairing_device_type"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE devices ADD COLUMN IF NOT EXISTS network_id VARCHAR(128)")
    op.create_foreign_key("fk_devices_network_id", "devices", "networks",
                          ["network_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_devices_network_id", "devices", ["network_id"])


def downgrade():
    if op.get_context().as_sql:
        raise RuntimeError("Downgrade requires checking for direct project assignments")
    if op.get_bind().execute(sa.text("SELECT 1 FROM devices WHERE network_id IS NOT NULL LIMIT 1")).first():
        raise RuntimeError("Move devices assigned directly to projects into groups before downgrading")
    op.drop_index("ix_devices_network_id", table_name="devices")
    op.drop_constraint("fk_devices_network_id", "devices", type_="foreignkey")
    op.drop_column("devices", "network_id")
