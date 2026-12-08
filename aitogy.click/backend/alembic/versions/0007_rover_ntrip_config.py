"""Store Rover NTRIP settings encrypted at rest."""

from alembic import op
import sqlalchemy as sa


revision = "0007_rover_ntrip_config"
down_revision = "0006_base_permissions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("devices", sa.Column("rover_ntrip_config", sa.Text(), nullable=True))


def downgrade() -> None:
    op.drop_column("devices", "rover_ntrip_config")
