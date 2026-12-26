"""Kolom record asesmen (slide 15) dan atribut profil organisasi (slide 12).

Revision ID: 020_ppt_gaps
Revises: 019_ai_agent
"""
from alembic import op

revision = "020_ppt_gaps"
down_revision = "019_ai_agent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""ALTER TABLE compliance.assessment
        ADD COLUMN IF NOT EXISTS period_start date, ADD COLUMN IF NOT EXISTS period_end date,
        ADD COLUMN IF NOT EXISTS scope varchar, ADD COLUMN IF NOT EXISTS risk_rating varchar,
        ADD COLUMN IF NOT EXISTS next_review_date date""")
    op.execute("""ALTER TABLE compliance.organisation_profile
        ADD COLUMN IF NOT EXISTS attributes jsonb NOT NULL DEFAULT '{}'::jsonb""")


def downgrade() -> None:
    op.execute("""ALTER TABLE compliance.assessment DROP COLUMN period_start, DROP COLUMN period_end,
        DROP COLUMN scope, DROP COLUMN risk_rating, DROP COLUMN next_review_date""")
    op.execute("ALTER TABLE compliance.organisation_profile DROP COLUMN attributes")