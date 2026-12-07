"""017_user_multi_roles: multi-role RBAC per FR-GOV-002.

Revision ID: 017_user_multi_roles
Revises: 016_owner_self_assessment
"""
from alembic import op

revision = "017_user_multi_roles"
down_revision = "016_owner_self_assessment"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE platform.app_user ADD COLUMN IF NOT EXISTS roles jsonb NOT NULL DEFAULT '[]'::jsonb")
    op.execute("UPDATE platform.app_user SET roles = jsonb_build_array(role) WHERE roles = '[]'::jsonb OR roles IS NULL")
    op.execute("CREATE INDEX IF NOT EXISTS ix_app_user_roles_gin ON platform.app_user USING gin (roles)")


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS platform.ix_app_user_roles_gin")
    op.execute("ALTER TABLE platform.app_user DROP COLUMN IF EXISTS roles")
