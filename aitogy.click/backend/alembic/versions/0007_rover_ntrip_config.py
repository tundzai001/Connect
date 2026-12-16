"""Store Rover NTRIP settings encrypted at rest."""

from alembic import op


revision = "0007_rover_ntrip_config"
down_revision = "0006_base_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE devices ADD COLUMN IF NOT EXISTS rover_ntrip_config TEXT")


def downgrade() -> None:
    op.drop_column("devices", "rover_ntrip_config")
