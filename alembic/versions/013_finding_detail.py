"""013_finding_detail — akar penyebab, rekomendasi tindakan, dan prioritas pada temuan (proposal slide 16).

Kolom bersifat opsional supaya temuan otomatis (dari asesmen/kesenjangan) dan data lama tetap sah.

Revision ID: 013_finding_detail
Revises: 012_relation_supersedes
"""
from alembic import op

revision = "013_finding_detail"
down_revision = "012_relation_supersedes"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("ALTER TABLE compliance.finding ADD COLUMN IF NOT EXISTS root_cause text")
    op.execute("ALTER TABLE compliance.finding ADD COLUMN IF NOT EXISTS recommendation text")
    op.execute("ALTER TABLE compliance.finding ADD COLUMN IF NOT EXISTS priority varchar")
    op.execute("""ALTER TABLE compliance.finding ADD CONSTRAINT finding_priority_check
        CHECK (priority IS NULL OR priority IN ('HIGH','MEDIUM','LOW'))""")


def downgrade():
    op.execute("ALTER TABLE compliance.finding DROP CONSTRAINT IF EXISTS finding_priority_check")
    op.execute("ALTER TABLE compliance.finding DROP COLUMN IF EXISTS priority")
    op.execute("ALTER TABLE compliance.finding DROP COLUMN IF EXISTS recommendation")
    op.execute("ALTER TABLE compliance.finding DROP COLUMN IF EXISTS root_cause")