"""015_status_basis — FR-RKM-010: dasar perubahan status dokumen & override manual.

Kolom status_basis (RELATIONSHIP | DATE | MANUAL_OVERRIDE), status_justification, transitional_note,
status_changed_by, status_changed_at (TRD §corpus.document). SUPERSEDED_WITH_TRANSITION wajib memiliki
catatan transisi (BR-RKM-010-3). Dokumen lama diisi dasar yang dapat diturunkan dari statusnya.

Revision ID: 015_status_basis
Revises: 014_frd_alignment
"""
from alembic import op

revision = "015_status_basis"
down_revision = "014_frd_alignment"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("""ALTER TABLE corpus.document
        ADD COLUMN IF NOT EXISTS status_basis text,
        ADD COLUMN IF NOT EXISTS status_justification text,
        ADD COLUMN IF NOT EXISTS transitional_note text,
        ADD COLUMN IF NOT EXISTS status_changed_by uuid REFERENCES platform.app_user(id),
        ADD COLUMN IF NOT EXISTS status_changed_at timestamptz""")
    op.execute("""ALTER TABLE corpus.document ADD CONSTRAINT ck_status_basis
        CHECK (status_basis IS NULL OR status_basis IN ('RELATIONSHIP', 'DATE', 'MANUAL_OVERRIDE'))""")
    op.execute("""ALTER TABLE corpus.document ADD CONSTRAINT ck_transition_note
        CHECK (status <> 'SUPERSEDED_WITH_TRANSITION' OR coalesce(trim(transitional_note), '') <> '')""")
    # dasar status dokumen lama yang dapat diturunkan dari statusnya
    op.execute("""UPDATE corpus.document SET status_basis = 'RELATIONSHIP'
        WHERE status_basis IS NULL AND status IN ('AMENDED', 'REVOKED', 'PARTIALLY_REVOKED', 'SUPERSEDED')""")
    op.execute("""UPDATE corpus.document SET status_basis = 'DATE'
        WHERE status_basis IS NULL AND status IN ('IN_FORCE', 'NOT_YET_IN_FORCE')""")


def downgrade():
    op.execute("ALTER TABLE corpus.document DROP CONSTRAINT IF EXISTS ck_transition_note")
    op.execute("ALTER TABLE corpus.document DROP CONSTRAINT IF EXISTS ck_status_basis")
    op.execute("""ALTER TABLE corpus.document DROP COLUMN IF EXISTS status_changed_at,
        DROP COLUMN IF EXISTS status_changed_by, DROP COLUMN IF EXISTS transitional_note,
        DROP COLUMN IF EXISTS status_justification, DROP COLUMN IF EXISTS status_basis""")