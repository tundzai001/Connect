"""Add base permissions for fixed and mobile devices."""

from alembic import op


revision = "0006_base_permissions"
down_revision = "0005_usernames"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS can_view_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS can_manage_fixed_bases BOOLEAN NOT NULL DEFAULT TRUE")
    op.execute("ALTER TABLE users ADD COLUMN IF NOT EXISTS can_manage_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE")
    op.execute("ALTER TABLE network_members ADD COLUMN IF NOT EXISTS can_manage_fixed_bases BOOLEAN NOT NULL DEFAULT TRUE")
    op.execute("ALTER TABLE network_members ADD COLUMN IF NOT EXISTS can_manage_mobile_bases BOOLEAN NOT NULL DEFAULT TRUE")


def downgrade() -> None:
    op.execute("ALTER TABLE network_members DROP COLUMN IF EXISTS can_manage_mobile_bases")
    op.execute("ALTER TABLE network_members DROP COLUMN IF EXISTS can_manage_fixed_bases")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS can_manage_mobile_bases")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS can_manage_fixed_bases")
    op.execute("ALTER TABLE users DROP COLUMN IF EXISTS can_view_mobile_bases")
