"""014_frd_alignment

1. Tanggal pengambilan berkas (BR-RKM-002-1, TRD §document_version: retrieved_at timestamptz NOT NULL).
   Baris lama diisi waktu migrasi berjalan (ADD COLUMN ... DEFAULT tidak memicu trigger versi beku).
2. Permintaan tarik versi yang menunggu persetujuan Manajer (FRD transisi PUBLISHED → WITHDRAWN:
   "Analis menarik, disetujui oleh Manajer Kepatuhan").
3. Daftar pasal terdampak relasi PARTIALLY_REVOKES (FR-RKM-009 krit. 4, TRD affected_provisions).
4. Jenis pemicu dan penanda lintas dokumen pada change set (FR-RCI-001: trigger_type, is_cross_document).
5. Nomor dokumen lama dirapikan ke bentuk kanonik (FR-RKM-008), mis. "1 /POJK.04/2021" → "1/POJK.04/2021",
   hanya bila tidak bentrok dengan nomor yang sudah ada.

Revision ID: 014_frd_alignment
Revises: 013_finding_detail
"""
from alembic import op

revision = "014_frd_alignment"
down_revision = "013_finding_detail"
branch_labels = None
depends_on = None


def upgrade():
    # 1. tanggal pengambilan
    op.execute("ALTER TABLE corpus.document_version ADD COLUMN IF NOT EXISTS retrieved_at timestamptz NOT NULL DEFAULT now()")

    # 2. permintaan tarik versi (maker = Analis, checker = Manajer)
    op.execute("""CREATE TABLE IF NOT EXISTS corpus.version_withdrawal (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        document_version_id uuid NOT NULL REFERENCES corpus.document_version(id) ON DELETE RESTRICT,
        reason text NOT NULL,
        state text NOT NULL DEFAULT 'PENDING' CHECK (state IN ('PENDING','APPROVED','REJECTED')),
        requested_by uuid NOT NULL REFERENCES platform.app_user(id),
        requested_at timestamptz NOT NULL DEFAULT now(),
        decided_by uuid REFERENCES platform.app_user(id),
        decided_at timestamptz,
        decision_reason text,
        impact jsonb NOT NULL DEFAULT '{}'::jsonb,
        CONSTRAINT ck_withdrawal_checker_differs CHECK (decided_by IS NULL OR decided_by <> requested_by))""")
    op.execute("""CREATE UNIQUE INDEX IF NOT EXISTS ux_withdrawal_one_pending
        ON corpus.version_withdrawal(document_version_id) WHERE state = 'PENDING'""")

    # 3. pasal terdampak pencabutan sebagian
    op.execute("ALTER TABLE corpus.relationship ADD COLUMN IF NOT EXISTS affected_provisions jsonb NOT NULL DEFAULT '[]'::jsonb")
    op.execute("""ALTER TABLE corpus.relationship ADD CONSTRAINT ck_partial_needs_scope
        CHECK (state <> 'CONFIRMED' OR relation_type <> 'PARTIALLY_REVOKES'
               OR jsonb_array_length(affected_provisions) > 0) NOT VALID""")

    # 4. pemicu change set
    op.execute("ALTER TABLE corpus.change_set ADD COLUMN IF NOT EXISTS trigger_type text NOT NULL DEFAULT 'MANUAL'")
    op.execute("ALTER TABLE corpus.change_set ADD COLUMN IF NOT EXISTS is_cross_document boolean NOT NULL DEFAULT false")

    # 5. nomor kanonik: rapikan spasi dan spasi di sekitar "/" bila tidak bentrok
    op.execute(r"""
        WITH n AS (
            SELECT id, regexp_replace(regexp_replace(btrim(canonical_number), '\s+', ' ', 'g'), '\s*/\s*', '/', 'g') AS norm
            FROM corpus.document)
        UPDATE corpus.document d SET canonical_number = n.norm
        FROM n
        WHERE d.id = n.id AND d.canonical_number <> n.norm
          AND NOT EXISTS (SELECT 1 FROM corpus.document o WHERE o.canonical_number = n.norm AND o.id <> d.id)""")


def downgrade():
    op.execute("ALTER TABLE corpus.change_set DROP COLUMN IF EXISTS is_cross_document")
    op.execute("ALTER TABLE corpus.change_set DROP COLUMN IF EXISTS trigger_type")
    op.execute("ALTER TABLE corpus.relationship DROP CONSTRAINT IF EXISTS ck_partial_needs_scope")
    op.execute("ALTER TABLE corpus.relationship DROP COLUMN IF EXISTS affected_provisions")
    op.execute("DROP TABLE IF EXISTS corpus.version_withdrawal")
    op.execute("ALTER TABLE corpus.document_version DROP COLUMN IF EXISTS retrieved_at")