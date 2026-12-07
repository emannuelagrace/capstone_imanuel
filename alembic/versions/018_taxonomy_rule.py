"""018_taxonomy_rule: aturan klasifikasi taksonomi yang dapat dikelola Administrator Sistem.

Revision ID: 018_taxonomy_rule
Revises: 017_user_multi_roles
"""
from alembic import op

revision = "018_taxonomy_rule"
down_revision = "017_user_multi_roles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE TABLE IF NOT EXISTS corpus.taxonomy_rule (
            id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
            dimension text NOT NULL CHECK (dimension IN ('THEME', 'POPULATION')),
            keyword text NOT NULL,
            value text NOT NULL,
            is_active boolean NOT NULL DEFAULT true,
            created_by uuid REFERENCES platform.app_user(id),
            created_at timestamptz NOT NULL DEFAULT now(),
            updated_at timestamptz NOT NULL DEFAULT now(),
            CONSTRAINT uq_taxonomy_rule UNIQUE (dimension, keyword)
        )
    """)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS corpus.taxonomy_rule")