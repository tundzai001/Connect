"""Store immutable Rover firmware releases and their BIN payload in the database."""
from alembic import op
import sqlalchemy as sa

revision = '0009_rover_firmware_releases'
down_revision = '0008_base_firmware_releases'
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.schema.CreateTable(sa.Table('rover_firmware_releases', sa.MetaData(),
        sa.Column('version', sa.String(32), primary_key=True),
        sa.Column('content', sa.LargeBinary(), nullable=True),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('sha256', sa.String(64), nullable=False),
        sa.Column('uploaded_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('uploaded_by', sa.String(160), nullable=False),
        sa.Column('source_url', sa.Text(), nullable=True),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True)), if_not_exists=True))


def downgrade():
    op.drop_table('rover_firmware_releases')
