"""019_ai_agent: tabel agent_run, kolom AI, struktur obligation sesuai PDF, asal & status tinjau risiko/kontrol.

Revision ID: 019_ai_agent
Revises: 018_taxonomy_rule
"""
from alembic import op

revision = "019_ai_agent"
down_revision = "018_taxonomy_rule"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE IF NOT EXISTS platform.agent_run (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        trigger text NOT NULL, status text NOT NULL,
        started_by uuid REFERENCES platform.app_user(id),
        started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
        result jsonb NOT NULL DEFAULT '{}'::jsonb)""")
    for sql in (
        "ALTER TABLE corpus.change ADD COLUMN IF NOT EXISTS ai_summary text",
        "ALTER TABLE corpus.change ADD COLUMN IF NOT EXISTS ai_impact text",
        "ALTER TABLE corpus.change ADD COLUMN IF NOT EXISTS ai_material boolean",
        "ALTER TABLE compliance.evidence ADD COLUMN IF NOT EXISTS ai_review jsonb",
        "ALTER TABLE compliance.obligation ADD COLUMN IF NOT EXISTS regulated_entity text",
        "ALTER TABLE compliance.obligation ADD COLUMN IF NOT EXISTS prohibited_actions jsonb NOT NULL DEFAULT '[]'::jsonb",
        "ALTER TABLE compliance.obligation ADD COLUMN IF NOT EXISTS condition_text text",
        "ALTER TABLE compliance.obligation ADD COLUMN IF NOT EXISTS reporting_recipient text",
        "ALTER TABLE compliance.obligation ADD COLUMN IF NOT EXISTS materiality text",
        "ALTER TABLE compliance.risk ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'HUMAN'",
        "ALTER TABLE compliance.control ADD COLUMN IF NOT EXISTS origin text NOT NULL DEFAULT 'HUMAN'",
        "ALTER TABLE compliance.control ADD COLUMN IF NOT EXISTS review_state text NOT NULL DEFAULT 'APPROVED' "
        "CHECK (review_state IN ('PROPOSED','APPROVED'))",
        "ALTER TABLE compliance.control ADD COLUMN IF NOT EXISTS reviewed_by uuid REFERENCES platform.app_user(id)",
    ):
        op.execute(sql)


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS platform.agent_run")