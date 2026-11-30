"""011_owner_self_assessment: respons self-assessment kontrol oleh Pemilik Bisnis/Kontrol.

Revision ID: 011_owner_self_assessment
Revises: 010_legal_position_table
"""
from alembic import op

revision = "011_owner_self_assessment"
down_revision = "010_legal_position_table"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""CREATE TABLE IF NOT EXISTS compliance.control_self_assessment (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        control_id uuid NOT NULL REFERENCES compliance.control(id) ON DELETE RESTRICT,
        design_answer text NOT NULL CHECK (design_answer IN ('YES','PARTIAL','NO')),
        operating_answer text NOT NULL CHECK (operating_answer IN ('YES','PARTIAL','NO')),
        comment text,
        submitted_by uuid NOT NULL REFERENCES platform.app_user(id),
        submitted_at timestamptz NOT NULL DEFAULT now())""")
    op.execute("CREATE INDEX IF NOT EXISTS ix_self_assessment_control ON compliance.control_self_assessment (control_id, submitted_at DESC)")


def downgrade() -> None:
    op.execute("DROP TABLE IF EXISTS compliance.control_self_assessment")