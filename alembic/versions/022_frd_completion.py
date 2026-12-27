"""022_frd_completion: menutup kesenjangan FRD/TRD.

Isi: kosakata tertutup di database, penguncian asesmen & keputusan keberlakuan, field kewajiban lengkap,
risiko/kontrol/pemetaan lengkap, kampanye asesmen, permintaan bukti, kemunculan kewajiban, riwayat kepemilikan,
notifikasi, sesi login, blokir SoD, URL terkurasi, kriteria keberlakuan, versi profil, dan kolom jejak audit.

Aman untuk data lama: kolom baru punya nilai bawaan, data lama dirapikan dulu, dan CHECK yang mungkin
tidak dipenuhi data lama dipasang NOT VALID (berlaku untuk baris baru dan baris yang diubah).

Revision ID: 022_frd_completion
Revises: 021_many_to_many
"""
from alembic import op

revision = "022_frd_completion"
down_revision = "021_many_to_many"
branch_labels = None
depends_on = None

INSTRUMENTS = ("UU", "PERPPU", "PP", "PERPRES", "KEPPRES", "PMK", "PERMEN", "POJK", "SEOJK", "PADK", "PDK", "PBI",
               "PADG", "SEBI", "PO", "PPATK", "PERDA", "PUTUSAN", "OTHER")
CHARACTERS = ("PELAPORAN", "NOTIFIKASI", "TATA_KELOLA", "KONTROL_OPERASIONAL", "LARANGAN", "PENYIMPANAN_REKAMAN",
              "PENGUNGKAPAN", "PERIZINAN")
q = lambda vals: ",".join(f"'{v}'" for v in vals)  # noqa: E731

UPGRADE = [
    # izinkan perapian data pada versi yang sudah beku selama migrasi ini saja
    "SET LOCAL rcip.seeding = 'on'",

    # ------------------------------------------------------------------ corpus
    "UPDATE corpus.document SET instrument_type = 'UU' WHERE lower(instrument_type) IN ('undang-undang','undang undang')",
    f"UPDATE corpus.document SET instrument_type = 'OTHER' WHERE instrument_type NOT IN ({q(INSTRUMENTS)})",
    f"""ALTER TABLE corpus.document ADD CONSTRAINT ck_document_instrument
        CHECK (instrument_type IN ({q(INSTRUMENTS)}))""",
    """ALTER TABLE corpus.document ADD CONSTRAINT ck_document_status CHECK (status IN ('DRAFT','IN_FORCE',
        'NOT_YET_IN_FORCE','AMENDED','PARTIALLY_REVOKED','REVOKED','SUPERSEDED','SUPERSEDED_WITH_TRANSITION','UNKNOWN'))""",
    """ALTER TABLE corpus.document
        ADD COLUMN IF NOT EXISTS is_synthetic boolean NOT NULL DEFAULT false,
        ADD COLUMN IF NOT EXISTS unverified_source boolean NOT NULL DEFAULT false""",
    """UPDATE corpus.document d SET is_synthetic = true WHERE EXISTS (SELECT 1 FROM corpus.document_version v
        WHERE v.document_id = d.id AND (v.origin_url LIKE 'synthetic://%' OR v.origin_url LIKE 'seed://%'))""",
    """ALTER TABLE corpus.provision ADD COLUMN IF NOT EXISTS namespace text NOT NULL DEFAULT 'SUBSTANTIVE'
        CHECK (namespace IN ('SUBSTANTIVE','AMENDING'))""",
    "UPDATE corpus.provision SET namespace = 'AMENDING' WHERE number_label ~ '^(Penjelasan )?Pasal [IVX]+$'",
    """ALTER TABLE corpus.change
        ADD COLUMN IF NOT EXISTS instruction jsonb,
        ADD COLUMN IF NOT EXISTS claimed_by uuid REFERENCES platform.app_user(id),
        ADD COLUMN IF NOT EXISTS claimed_at timestamptz""",
    "ALTER TABLE corpus.change_set ADD COLUMN IF NOT EXISTS flags jsonb NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE corpus.relationship DROP CONSTRAINT IF EXISTS relationship_relation_type_check",
    "ALTER TABLE corpus.relationship DROP CONSTRAINT IF EXISTS ck_relationship_type",
    """ALTER TABLE corpus.relationship ADD CONSTRAINT ck_relationship_type CHECK (relation_type IN
        ('AMENDS','REVOKES','PARTIALLY_REVOKES','SUPERSEDES','REFERS_TO','IMPLEMENTS','REISSUE_OF','CORRECTION_OF'))""",
    "ALTER TABLE corpus.relationship DROP CONSTRAINT IF EXISTS relationship_state_check",
    "ALTER TABLE corpus.relationship DROP CONSTRAINT IF EXISTS ck_relationship_state",
    """ALTER TABLE corpus.relationship ADD CONSTRAINT ck_relationship_state CHECK (state IN
        ('PROPOSED','REVISION_REQUESTED','CONFIRMED','REJECTED','RETRACTION_REQUESTED','RETRACTED'))""",
    """ALTER TABLE corpus.relationship
        ADD COLUMN IF NOT EXISTS retract_reason text,
        ADD COLUMN IF NOT EXISTS retract_requested_by uuid REFERENCES platform.app_user(id),
        ADD COLUMN IF NOT EXISTS retracted_by uuid REFERENCES platform.app_user(id)""",
    "ALTER TABLE corpus.regulatory_source ADD COLUMN IF NOT EXISTS consecutive_failures integer NOT NULL DEFAULT 0",
    # Q-04: URL yang dikurasi manusia; hanya baris ACTIVE yang diambil pekerjaan mingguan (maks. 15)
    """CREATE TABLE corpus.curated_url (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        document_id uuid NOT NULL REFERENCES corpus.document(id) ON DELETE CASCADE,
        url text NOT NULL UNIQUE,
        state text NOT NULL DEFAULT 'PENDING_APPROVAL' CHECK (state IN ('PENDING_APPROVAL','ACTIVE','REJECTED','DISABLED')),
        proposed_by uuid NOT NULL REFERENCES platform.app_user(id),
        proposed_at timestamptz NOT NULL DEFAULT now(),
        approved_by uuid REFERENCES platform.app_user(id),
        approved_at timestamptz,
        last_checked_at timestamptz, last_result text, last_sha256 text,
        CONSTRAINT ck_curated_sod CHECK (approved_by IS NULL OR approved_by <> proposed_by))""",

    # ------------------------------------------------------------------ profil & keberlakuan
    "ALTER TABLE compliance.organisation_profile ADD COLUMN IF NOT EXISTS is_default boolean NOT NULL DEFAULT false",
    """UPDATE compliance.organisation_profile SET is_default = true WHERE id = (
        SELECT id FROM compliance.organisation_profile ORDER BY organisation_name LIMIT 1)
        AND NOT EXISTS (SELECT 1 FROM compliance.organisation_profile WHERE is_default)""",
    "CREATE UNIQUE INDEX ux_profile_default ON compliance.organisation_profile(is_default) WHERE is_default",
    """CREATE TABLE compliance.organisation_profile_version (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        profile_id uuid NOT NULL REFERENCES compliance.organisation_profile(id) ON DELETE RESTRICT,
        version integer NOT NULL, snapshot jsonb NOT NULL,
        state text NOT NULL DEFAULT 'PENDING_APPROVAL' CHECK (state IN ('PENDING_APPROVAL','APPROVED','REJECTED')),
        justification text, changed_fields jsonb NOT NULL DEFAULT '[]'::jsonb,
        proposed_by uuid REFERENCES platform.app_user(id), proposed_at timestamptz NOT NULL DEFAULT now(),
        decided_by uuid REFERENCES platform.app_user(id), decided_at timestamptz, decision_reason text,
        CONSTRAINT ck_profile_sod CHECK (decided_by IS NULL OR proposed_by IS NULL OR decided_by <> proposed_by))""",
    """INSERT INTO compliance.organisation_profile_version (profile_id, version, snapshot, state, justification, decided_at)
        SELECT id, version, jsonb_build_object('organisation_name', organisation_name, 'entity_type', entity_type,
            'licenses', licenses, 'business_lines', business_lines, 'attributes', attributes), 'APPROVED',
            'Versi awal saat migrasi 022', now() FROM compliance.organisation_profile""",
    """CREATE TABLE compliance.applicability_criterion (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        document_id uuid REFERENCES corpus.document(id) ON DELETE CASCADE,
        name text NOT NULL, field text NOT NULL,
        operator text NOT NULL CHECK (operator IN ('IN','NOT_IN','CONTAINS_ANY','EXISTS')),
        "values" jsonb NOT NULL DEFAULT '[]'::jsonb,
        outcome text NOT NULL CHECK (outcome IN ('APPLICABLE','PARTIALLY_APPLICABLE','NOT_APPLICABLE','REQUIRES_FURTHER_REVIEW')),
        priority integer NOT NULL DEFAULT 100, is_active boolean NOT NULL DEFAULT true,
        citation_provision_version_id uuid REFERENCES corpus.provision_version(id),
        created_by uuid REFERENCES platform.app_user(id), created_at timestamptz NOT NULL DEFAULT now())""",
    "ALTER TABLE compliance.applicability_decision ADD COLUMN IF NOT EXISTS last_editor_id uuid REFERENCES platform.app_user(id)",
    """ALTER TABLE compliance.applicability_decision ADD CONSTRAINT ck_applicability_value CHECK (decision_value IN
        ('APPLICABLE','PARTIALLY_APPLICABLE','NOT_APPLICABLE','REQUIRES_FURTHER_REVIEW')) NOT VALID""",
    """CREATE FUNCTION compliance.forbid_approved_decision_change() RETURNS trigger AS $$
    BEGIN
        IF current_setting('rcip.seeding', true) = 'on' THEN RETURN COALESCE(NEW, OLD); END IF;
        IF OLD.state NOT IN ('APPROVED','REVIEW_REQUIRED','SUPERSEDED') THEN RETURN COALESCE(NEW, OLD); END IF;
        IF TG_OP = 'DELETE' THEN
            RAISE EXCEPTION 'DECISION_IMMUTABLE: applicability decision % cannot be deleted', OLD.id USING ERRCODE = '23514';
        END IF;
        IF NEW.decision_value IS DISTINCT FROM OLD.decision_value OR NEW.reason_text IS DISTINCT FROM OLD.reason_text
           OR NEW.relied_upon_attributes IS DISTINCT FROM OLD.relied_upon_attributes
           OR NEW.cited_provision_version_ids IS DISTINCT FROM OLD.cited_provision_version_ids
           OR NEW.scope_provision_version_ids IS DISTINCT FROM OLD.scope_provision_version_ids
           OR NEW.maker_id IS DISTINCT FROM OLD.maker_id OR NEW.approver_id IS DISTINCT FROM OLD.approver_id
           OR NEW.state NOT IN ('APPROVED','REVIEW_REQUIRED','SUPERSEDED') THEN
            RAISE EXCEPTION 'DECISION_IMMUTABLE: approved decision % cannot be modified', OLD.id USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END; $$ LANGUAGE plpgsql""",
    """CREATE TRIGGER trg_decision_immutable BEFORE UPDATE OR DELETE ON compliance.applicability_decision
        FOR EACH ROW EXECUTE FUNCTION compliance.forbid_approved_decision_change()""",

    # ------------------------------------------------------------------ kewajiban (FRD §11.3)
    """ALTER TABLE compliance.obligation
        ADD COLUMN IF NOT EXISTS supporting_citation_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
        ADD COLUMN IF NOT EXISTS citation_unit text,
        ADD COLUMN IF NOT EXISTS deadline_type text,
        ADD COLUMN IF NOT EXISTS deadline_date date,
        ADD COLUMN IF NOT EXISTS response_window text,
        ADD COLUMN IF NOT EXISTS trigger_condition text,
        ADD COLUMN IF NOT EXISTS effective_date date,
        ADD COLUMN IF NOT EXISTS sunset_date date,
        ADD COLUMN IF NOT EXISTS obligation_character text,
        ADD COLUMN IF NOT EXISTS sanction_reference text,
        ADD COLUMN IF NOT EXISTS notes text,
        ADD COLUMN IF NOT EXISTS flags jsonb NOT NULL DEFAULT '[]'::jsonb,
        ADD COLUMN IF NOT EXISTS ai_original_snapshot jsonb,
        ADD COLUMN IF NOT EXISTS last_editor_id uuid REFERENCES platform.app_user(id),
        ADD COLUMN IF NOT EXISTS superseded_by uuid REFERENCES compliance.obligation(id),
        ADD COLUMN IF NOT EXISTS retired_reason text""",
    """UPDATE compliance.obligation SET frequency = CASE
            WHEN frequency IN ('ONE_OFF','EVENT_DRIVEN','DAILY','MONTHLY','QUARTERLY','SEMI_ANNUAL','ANNUAL','CONTINUOUS') THEN frequency
            WHEN frequency = 'TAHUNAN' OR original_text ~* '(setiap|per|dalam 1 .{0,8})tahun|tahunan' THEN 'ANNUAL'
            WHEN original_text ~* 'triwulan' THEN 'QUARTERLY'
            WHEN original_text ~* 'semester' THEN 'SEMI_ANNUAL'
            WHEN original_text ~* 'setiap bulan|bulanan' THEN 'MONTHLY'
            WHEN original_text ~* 'setiap hari|harian' THEN 'DAILY' ELSE NULL END
        WHERE frequency IS NOT NULL""",
    """UPDATE compliance.obligation o SET effective_date = v.effective_date FROM corpus.provision_version p
        JOIN corpus.document_version v ON v.id = p.document_version_id WHERE p.id = o.primary_citation_id""",
    """ALTER TABLE compliance.obligation
        ADD CONSTRAINT ck_obligation_state CHECK (state IN ('AI_DRAFT','IN_VALIDATION','PENDING_LEGAL','PENDING_APPROVAL',
            'VALIDATED','PENDING_EFFECTIVE','ACTIVE','REVIEW_REQUIRED','SUPERSEDED','RETIRED')) NOT VALID,
        ADD CONSTRAINT ck_obligation_frequency CHECK (frequency IS NULL OR frequency IN ('ONE_OFF','EVENT_DRIVEN','DAILY',
            'MONTHLY','QUARTERLY','SEMI_ANNUAL','ANNUAL','CONTINUOUS')) NOT VALID,
        ADD CONSTRAINT ck_obligation_deadline_type CHECK (deadline_type IS NULL OR deadline_type IN
            ('ABSOLUTE_DATE','RELATIVE_TO_EVENT','PERIODIC','NONE')),
        ADD CONSTRAINT ck_obligation_materiality CHECK (materiality IS NULL OR materiality IN ('HIGH','MEDIUM','LOW')) NOT VALID,
        ADD CONSTRAINT ck_event_driven CHECK (deadline_type IS DISTINCT FROM 'RELATIVE_TO_EVENT'
            OR state IN ('AI_DRAFT','IN_VALIDATION','PENDING_LEGAL')
            OR (trigger_condition IS NOT NULL AND deadline_date IS NULL)),
        ADD CONSTRAINT ck_retire_needs_reason CHECK (state <> 'RETIRED' OR retired_reason IS NOT NULL) NOT VALID,
        ADD CONSTRAINT ck_effective_needs_owner CHECK (state <> 'PENDING_EFFECTIVE' OR owner_id IS NOT NULL)""",
    f"""ALTER TABLE compliance.obligation ADD CONSTRAINT ck_obligation_character
        CHECK (obligation_character IS NULL OR obligation_character IN ({q(CHARACTERS)}))""",
    """CREATE TABLE compliance.obligation_occurrence (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        obligation_id uuid NOT NULL REFERENCES compliance.obligation(id) ON DELETE RESTRICT,
        due_date date NOT NULL, period_label text NOT NULL,
        status text NOT NULL DEFAULT 'UPCOMING' CHECK (status IN ('UPCOMING','DUE','OVERDUE','MET','NOT_MET')),
        evidence_id uuid REFERENCES compliance.evidence(id), note text,
        flags jsonb NOT NULL DEFAULT '[]'::jsonb,
        decided_by uuid REFERENCES platform.app_user(id), decided_at timestamptz,
        created_at timestamptz NOT NULL DEFAULT now(),
        CONSTRAINT ux_occurrence UNIQUE (obligation_id, due_date))""",

    # ------------------------------------------------------------------ risiko, kontrol, pemetaan
    """ALTER TABLE compliance.risk
        ADD COLUMN IF NOT EXISTS description text,
        ADD COLUMN IF NOT EXISTS category text CHECK (category IS NULL OR category IN ('REGULATORY','OPERATIONAL',
            'TECHNOLOGY','FINANCIAL_CRIME','CONDUCT','DATA_PRIVACY','REPORTING')),
        ADD COLUMN IF NOT EXISTS likelihood text CHECK (likelihood IS NULL OR likelihood IN ('LOW','MEDIUM','HIGH')),
        ADD COLUMN IF NOT EXISTS impact text CHECK (impact IS NULL OR impact IN ('LOW','MEDIUM','HIGH')),
        ADD COLUMN IF NOT EXISTS residual_rating text CHECK (residual_rating IS NULL OR residual_rating IN ('LOW','MEDIUM','HIGH','CRITICAL')),
        ADD COLUMN IF NOT EXISTS owner_id uuid REFERENCES platform.app_user(id),
        ADD COLUMN IF NOT EXISTS state text NOT NULL DEFAULT 'ACTIVE' CHECK (state IN ('ACTIVE','RETIRED')),
        ADD COLUMN IF NOT EXISTS retired_reason text""",
    """ALTER TABLE compliance.control
        ADD COLUMN IF NOT EXISTS description text,
        ADD COLUMN IF NOT EXISTS control_type text CHECK (control_type IS NULL OR control_type IN ('PREVENTIVE','DETECTIVE','CORRECTIVE')),
        ADD COLUMN IF NOT EXISTS automation_level text CHECK (automation_level IS NULL OR automation_level IN ('MANUAL','SEMI_AUTOMATED','AUTOMATED')),
        ADD COLUMN IF NOT EXISTS frequency text CHECK (frequency IS NULL OR frequency IN ('EVENT_DRIVEN','DAILY','WEEKLY',
            'MONTHLY','QUARTERLY','SEMI_ANNUAL','ANNUAL','CONTINUOUS')),
        ADD COLUMN IF NOT EXISTS responsible_function text,
        ADD COLUMN IF NOT EXISTS expected_evidence_type text,
        ADD COLUMN IF NOT EXISTS procedure_reference text,
        ADD COLUMN IF NOT EXISTS lifecycle_state text NOT NULL DEFAULT 'ACTIVE' CHECK (lifecycle_state IN ('DRAFT','ACTIVE','RETIRED')),
        ADD COLUMN IF NOT EXISTS retired_reason text""",
    "UPDATE compliance.control SET lifecycle_state = 'DRAFT' WHERE owner_id IS NULL",
    """ALTER TABLE compliance.obligation_control_map
        ADD COLUMN IF NOT EXISTS coverage text NOT NULL DEFAULT 'FULL' CHECK (coverage IN ('FULL','PARTIAL')),
        ADD COLUMN IF NOT EXISTS rationale text,
        ADD COLUMN IF NOT EXISTS gap_description text,
        ADD COLUMN IF NOT EXISTS state text NOT NULL DEFAULT 'CONFIRMED' CHECK (state IN ('CONFIRMED','REVIEW_REQUIRED','RETIRED')),
        ADD COLUMN IF NOT EXISTS confirmed_by uuid REFERENCES platform.app_user(id),
        ADD COLUMN IF NOT EXISTS confirmed_at timestamptz DEFAULT now(),
        ADD CONSTRAINT ck_partial_gap CHECK (coverage <> 'PARTIAL' OR coalesce(btrim(gap_description), '') <> '')""",
    """CREATE TABLE compliance.uncontrolled_gap (
        obligation_id uuid PRIMARY KEY REFERENCES compliance.obligation(id) ON DELETE RESTRICT,
        rationale text NOT NULL, owner_id uuid NOT NULL REFERENCES platform.app_user(id), target_date date NOT NULL,
        finding_id uuid REFERENCES compliance.finding(id),
        recorded_by uuid NOT NULL REFERENCES platform.app_user(id), recorded_at timestamptz NOT NULL DEFAULT now())""",
    """CREATE TABLE compliance.ownership_history (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        object_type text NOT NULL CHECK (object_type IN ('obligation','control')), object_id uuid NOT NULL,
        owner_id uuid NOT NULL REFERENCES platform.app_user(id), assigned_by uuid REFERENCES platform.app_user(id),
        effective_from timestamptz NOT NULL DEFAULT now(), effective_to timestamptz,
        acknowledged_at timestamptz, declined_at timestamptz, decline_reason text,
        approved_by uuid REFERENCES platform.app_user(id), approved_at timestamptz,
        reassignment_reason text, escalated_at timestamptz,
        CONSTRAINT ck_ownership_approver CHECK (approved_by IS NULL OR approved_by <> assigned_by))""",
    "CREATE UNIQUE INDEX ux_ownership_current ON compliance.ownership_history(object_type, object_id) WHERE effective_to IS NULL",
    """INSERT INTO compliance.ownership_history (object_type, object_id, owner_id, assigned_by, effective_from, acknowledged_at)
        SELECT 'obligation', id, owner_id, validator_id, created_at, now() FROM compliance.obligation WHERE owner_id IS NOT NULL""",
    """INSERT INTO compliance.ownership_history (object_type, object_id, owner_id, acknowledged_at)
        SELECT 'control', id, owner_id, now() FROM compliance.control WHERE owner_id IS NOT NULL""",

    # ------------------------------------------------------------------ kampanye asesmen
    """CREATE TABLE compliance.assessment_campaign (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        name text NOT NULL, period_start date NOT NULL, period_end date NOT NULL,
        assessment_type text NOT NULL CHECK (assessment_type IN ('DESIGN_ONLY','OPERATING_EFFECTIVENESS','BOTH')),
        scope_definition jsonb NOT NULL DEFAULT '{}'::jsonb,
        resolved_control_ids jsonb NOT NULL DEFAULT '[]'::jsonb,
        basis_versions jsonb NOT NULL DEFAULT '{}'::jsonb,
        scope_changes jsonb NOT NULL DEFAULT '[]'::jsonb,
        state text NOT NULL DEFAULT 'PLANNED' CHECK (state IN ('PLANNED','IN_PROGRESS','UNDER_REVIEW','PENDING_SIGNOFF','SIGNED_OFF','CANCELLED')),
        cycle integer NOT NULL DEFAULT 1, reopened_from uuid REFERENCES compliance.assessment_campaign(id),
        summary_snapshot jsonb, returned_reason text,
        created_by uuid NOT NULL REFERENCES platform.app_user(id), created_at timestamptz NOT NULL DEFAULT now(),
        started_at timestamptz, submitted_by uuid REFERENCES platform.app_user(id), submitted_at timestamptz,
        signed_off_by uuid REFERENCES platform.app_user(id), signed_off_at timestamptz,
        CONSTRAINT ck_campaign_period CHECK (period_end >= period_start),
        CONSTRAINT ck_campaign_sod CHECK (signed_off_by IS NULL OR signed_off_by <> submitted_by))""",
    "ALTER TABLE compliance.assessment ADD COLUMN IF NOT EXISTS campaign_id uuid REFERENCES compliance.assessment_campaign(id)",
    """CREATE FUNCTION compliance.forbid_signed_off_change() RETURNS trigger AS $$
    BEGIN
        IF current_setting('rcip.seeding', true) = 'on' THEN RETURN COALESCE(NEW, OLD); END IF;
        IF OLD.state = 'SIGNED_OFF' THEN
            RAISE EXCEPTION '%_IMMUTABLE: signed-off record % cannot be modified or deleted', TG_ARGV[0], OLD.id USING ERRCODE = '23514';
        END IF;
        RETURN COALESCE(NEW, OLD);
    END; $$ LANGUAGE plpgsql""",
    """CREATE TRIGGER trg_assessment_immutable BEFORE UPDATE OR DELETE ON compliance.assessment
        FOR EACH ROW EXECUTE FUNCTION compliance.forbid_signed_off_change('ASSESSMENT')""",
    """CREATE TRIGGER trg_campaign_immutable BEFORE UPDATE OR DELETE ON compliance.assessment_campaign
        FOR EACH ROW EXECUTE FUNCTION compliance.forbid_signed_off_change('CAMPAIGN')""",

    # ------------------------------------------------------------------ bukti
    """CREATE TABLE compliance.evidence_request (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        control_id uuid NOT NULL REFERENCES compliance.control(id) ON DELETE RESTRICT,
        campaign_id uuid REFERENCES compliance.assessment_campaign(id),
        occurrence_id uuid REFERENCES compliance.obligation_occurrence(id),
        description text NOT NULL, expected_type text NOT NULL, period_start date, period_end date,
        owner_id uuid NOT NULL REFERENCES platform.app_user(id), due_date date NOT NULL,
        state text NOT NULL DEFAULT 'REQUESTED' CHECK (state IN ('REQUESTED','SUBMITTED','FULFILLED','UNAVAILABLE','CANCELLED')),
        override_reason text, unavailable_reason text, finding_id uuid REFERENCES compliance.finding(id),
        escalated_at timestamptz, created_by uuid NOT NULL REFERENCES platform.app_user(id),
        created_at timestamptz NOT NULL DEFAULT now())""",
    """ALTER TABLE compliance.evidence
        ADD COLUMN IF NOT EXISTS request_id uuid REFERENCES compliance.evidence_request(id),
        ADD COLUMN IF NOT EXISTS evidence_type text,
        ADD COLUMN IF NOT EXISTS period_start date, ADD COLUMN IF NOT EXISTS period_end date,
        ADD COLUMN IF NOT EXISTS source_system text, ADD COLUMN IF NOT EXISTS valid_until date,
        ADD COLUMN IF NOT EXISTS is_synthetic boolean NOT NULL DEFAULT false,
        ADD COLUMN IF NOT EXISTS supersedes_id uuid REFERENCES compliance.evidence(id)""",
    """ALTER TABLE compliance.evidence ADD CONSTRAINT ck_evidence_reviewer_differs
        CHECK (reviewed_by IS NULL OR uploaded_by IS NULL OR reviewed_by <> uploaded_by) NOT VALID""",

    # ------------------------------------------------------------------ temuan: kewajiban ATAU kontrol
    "ALTER TABLE compliance.finding ALTER COLUMN obligation_id DROP NOT NULL",
    "ALTER TABLE compliance.finding ADD CONSTRAINT ck_finding_linked CHECK (obligation_id IS NOT NULL OR control_id IS NOT NULL)",
    "ALTER TABLE compliance.finding ADD COLUMN IF NOT EXISTS related_obligation_ids jsonb NOT NULL DEFAULT '[]'::jsonb",
    "ALTER TABLE compliance.compliance_report ADD COLUMN IF NOT EXISTS scope_key text NOT NULL DEFAULT 'ALL'",

    # ------------------------------------------------------------------ platform
    """ALTER TABLE platform.audit_event
        ADD COLUMN IF NOT EXISTS reason text, ADD COLUMN IF NOT EXISTS object_version integer,
        ADD COLUMN IF NOT EXISTS ip inet, ADD COLUMN IF NOT EXISTS session_id uuid,
        ADD COLUMN IF NOT EXISTS user_agent text, ADD COLUMN IF NOT EXISTS triggering_event_id uuid""",
    """ALTER TABLE platform.audit_event ADD CONSTRAINT ck_system_needs_trigger
        CHECK (actor_type <> 'SYSTEM' OR triggering_event_id IS NOT NULL) NOT VALID""",
    "CREATE INDEX IF NOT EXISTS ix_audit_occurred ON platform.audit_event(occurred_at)",
    """ALTER TABLE platform.approval ADD CONSTRAINT ck_reject_reason
        CHECK (outcome <> 'REJECTED' OR coalesce(btrim(reason), '') <> '') NOT VALID""",
    """ALTER TABLE platform.app_user
        ADD COLUMN IF NOT EXISTS failed_logins integer NOT NULL DEFAULT 0,
        ADD COLUMN IF NOT EXISTS locked_until timestamptz""",
    """CREATE TABLE platform.user_session (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL REFERENCES platform.app_user(id), refresh_hash text NOT NULL,
        created_at timestamptz NOT NULL DEFAULT now(), last_used_at timestamptz NOT NULL DEFAULT now(),
        expires_at timestamptz NOT NULL, revoked_at timestamptz, revoke_reason text, ip inet, user_agent text)""",
    """CREATE TABLE platform.notification (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        user_id uuid NOT NULL REFERENCES platform.app_user(id), kind text NOT NULL, title text NOT NULL, body text,
        link text, object_type text, object_id uuid, dedupe_key text,
        created_at timestamptz NOT NULL DEFAULT now(), read_at timestamptz,
        CONSTRAINT ux_notification_dedupe UNIQUE (user_id, dedupe_key))""",
    "CREATE INDEX ix_notification_user ON platform.notification(user_id, read_at, created_at DESC)",
    """CREATE TABLE platform.sod_block (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        object_type text NOT NULL, object_id uuid NOT NULL, capability text NOT NULL,
        maker_ids jsonb NOT NULL DEFAULT '[]'::jsonb, state text NOT NULL DEFAULT 'BLOCKED_SOD'
            CHECK (state IN ('BLOCKED_SOD','REASSIGNED','RESOLVED')),
        assigned_checker_id uuid REFERENCES platform.app_user(id), resolved_by uuid REFERENCES platform.app_user(id),
        justification text, created_at timestamptz NOT NULL DEFAULT now(), resolved_at timestamptz)""",
    "CREATE UNIQUE INDEX ux_sod_block_open ON platform.sod_block(object_type, object_id) WHERE state = 'BLOCKED_SOD'",
    """CREATE TABLE platform.copilot_promotion (
        id uuid PRIMARY KEY DEFAULT gen_random_uuid(),
        interaction_id uuid NOT NULL REFERENCES platform.ai_call_log(id), target_type text NOT NULL, target_id uuid NOT NULL,
        missing_fields jsonb NOT NULL DEFAULT '[]'::jsonb,
        promoted_by uuid NOT NULL REFERENCES platform.app_user(id), promoted_at timestamptz NOT NULL DEFAULT now())""",
    "ALTER TABLE platform.outbox ADD COLUMN IF NOT EXISTS actor jsonb",
    """INSERT INTO platform.config (key, value, default_value, min_value, max_value, description) VALUES
        ('auth.lockout_threshold', 5, 5, 3, 10, 'Jumlah login gagal berturut-turut sebelum akun dikunci'),
        ('auth.lockout_minutes', 15, 15, 5, 120, 'Lama akun dikunci (menit)'),
        ('ownership.ack_days', 7, 7, 1, 60, 'Batas hari konfirmasi pemilik sebelum dieskalasi'),
        ('obligation.reminder_days', 14, 14, 1, 90, 'Kewajiban dianggap jatuh tempo segera bila tersisa sekian hari')
        ON CONFLICT (key) DO NOTHING""",
    # draf AI tidak boleh masuk pemetaan RISIKO juga (AOR-14)
    """CREATE FUNCTION compliance.block_ai_draft_risk() RETURNS trigger AS $$
    DECLARE st text;
    BEGIN
        SELECT state INTO st FROM compliance.obligation WHERE id = NEW.obligation_id;
        IF st = 'AI_DRAFT' THEN
            RAISE EXCEPTION 'OBLIGATION_NOT_VALIDATED: obligation % is AI_DRAFT', NEW.obligation_id USING ERRCODE = '23514';
        END IF;
        RETURN NEW;
    END; $$ LANGUAGE plpgsql""",
    """CREATE TRIGGER trg_block_ai_draft_risk BEFORE INSERT ON compliance.obligation_risk_map
        FOR EACH ROW EXECUTE FUNCTION compliance.block_ai_draft_risk()""",
]

DOWNGRADE = [
    "DROP TRIGGER IF EXISTS trg_block_ai_draft_risk ON compliance.obligation_risk_map",
    "DROP FUNCTION IF EXISTS compliance.block_ai_draft_risk()",
    """DELETE FROM platform.config WHERE key IN ('auth.lockout_threshold','auth.lockout_minutes','ownership.ack_days','obligation.reminder_days')""",
    "ALTER TABLE platform.outbox DROP COLUMN IF EXISTS actor",
    "DROP TABLE IF EXISTS platform.copilot_promotion, platform.sod_block, platform.notification, platform.user_session",
    "ALTER TABLE platform.app_user DROP COLUMN IF EXISTS failed_logins, DROP COLUMN IF EXISTS locked_until",
    "ALTER TABLE platform.approval DROP CONSTRAINT IF EXISTS ck_reject_reason",
    "DROP INDEX IF EXISTS platform.ix_audit_occurred",
    """ALTER TABLE platform.audit_event DROP CONSTRAINT IF EXISTS ck_system_needs_trigger, DROP COLUMN IF EXISTS reason,
        DROP COLUMN IF EXISTS object_version, DROP COLUMN IF EXISTS ip, DROP COLUMN IF EXISTS session_id,
        DROP COLUMN IF EXISTS user_agent, DROP COLUMN IF EXISTS triggering_event_id""",
    "ALTER TABLE compliance.compliance_report DROP COLUMN IF EXISTS scope_key",
    "ALTER TABLE compliance.finding DROP COLUMN IF EXISTS related_obligation_ids, DROP CONSTRAINT IF EXISTS ck_finding_linked",
    """ALTER TABLE compliance.evidence DROP CONSTRAINT IF EXISTS ck_evidence_reviewer_differs, DROP COLUMN IF EXISTS request_id,
        DROP COLUMN IF EXISTS evidence_type, DROP COLUMN IF EXISTS period_start, DROP COLUMN IF EXISTS period_end,
        DROP COLUMN IF EXISTS source_system, DROP COLUMN IF EXISTS valid_until, DROP COLUMN IF EXISTS is_synthetic,
        DROP COLUMN IF EXISTS supersedes_id""",
    "DROP TABLE IF EXISTS compliance.evidence_request",
    "DROP TRIGGER IF EXISTS trg_assessment_immutable ON compliance.assessment",
    "ALTER TABLE compliance.assessment DROP COLUMN IF EXISTS campaign_id",
    "DROP TABLE IF EXISTS compliance.assessment_campaign",
    "DROP FUNCTION IF EXISTS compliance.forbid_signed_off_change()",
    "DROP TABLE IF EXISTS compliance.ownership_history, compliance.uncontrolled_gap",
    """ALTER TABLE compliance.obligation_control_map DROP CONSTRAINT IF EXISTS ck_partial_gap, DROP COLUMN IF EXISTS coverage,
        DROP COLUMN IF EXISTS rationale, DROP COLUMN IF EXISTS gap_description, DROP COLUMN IF EXISTS state,
        DROP COLUMN IF EXISTS confirmed_by, DROP COLUMN IF EXISTS confirmed_at""",
    """ALTER TABLE compliance.control DROP COLUMN IF EXISTS description, DROP COLUMN IF EXISTS control_type,
        DROP COLUMN IF EXISTS automation_level, DROP COLUMN IF EXISTS frequency, DROP COLUMN IF EXISTS responsible_function,
        DROP COLUMN IF EXISTS expected_evidence_type, DROP COLUMN IF EXISTS procedure_reference,
        DROP COLUMN IF EXISTS lifecycle_state, DROP COLUMN IF EXISTS retired_reason""",
    """ALTER TABLE compliance.risk DROP COLUMN IF EXISTS description, DROP COLUMN IF EXISTS category, DROP COLUMN IF EXISTS likelihood,
        DROP COLUMN IF EXISTS impact, DROP COLUMN IF EXISTS residual_rating, DROP COLUMN IF EXISTS owner_id,
        DROP COLUMN IF EXISTS state, DROP COLUMN IF EXISTS retired_reason""",
    "DROP TABLE IF EXISTS compliance.obligation_occurrence",
    """ALTER TABLE compliance.obligation DROP CONSTRAINT IF EXISTS ck_obligation_state, DROP CONSTRAINT IF EXISTS ck_obligation_frequency,
        DROP CONSTRAINT IF EXISTS ck_obligation_materiality, DROP CONSTRAINT IF EXISTS ck_event_driven,
        DROP CONSTRAINT IF EXISTS ck_retire_needs_reason, DROP CONSTRAINT IF EXISTS ck_effective_needs_owner,
        DROP COLUMN IF EXISTS supporting_citation_ids, DROP COLUMN IF EXISTS citation_unit, DROP COLUMN IF EXISTS deadline_type,
        DROP COLUMN IF EXISTS deadline_date, DROP COLUMN IF EXISTS response_window, DROP COLUMN IF EXISTS trigger_condition,
        DROP COLUMN IF EXISTS effective_date, DROP COLUMN IF EXISTS sunset_date, DROP COLUMN IF EXISTS obligation_character,
        DROP COLUMN IF EXISTS sanction_reference, DROP COLUMN IF EXISTS notes, DROP COLUMN IF EXISTS flags,
        DROP COLUMN IF EXISTS ai_original_snapshot, DROP COLUMN IF EXISTS last_editor_id, DROP COLUMN IF EXISTS superseded_by,
        DROP COLUMN IF EXISTS retired_reason""",
    "DROP TRIGGER IF EXISTS trg_decision_immutable ON compliance.applicability_decision",
    "DROP FUNCTION IF EXISTS compliance.forbid_approved_decision_change()",
    "ALTER TABLE compliance.applicability_decision DROP CONSTRAINT IF EXISTS ck_applicability_value, DROP COLUMN IF EXISTS last_editor_id",
    "DROP TABLE IF EXISTS compliance.applicability_criterion, compliance.organisation_profile_version",
    "DROP INDEX IF EXISTS compliance.ux_profile_default",
    "ALTER TABLE compliance.organisation_profile DROP COLUMN IF EXISTS is_default",
    "DROP TABLE IF EXISTS corpus.curated_url",
    "ALTER TABLE corpus.regulatory_source DROP COLUMN IF EXISTS consecutive_failures",
    """ALTER TABLE corpus.relationship DROP CONSTRAINT IF EXISTS ck_relationship_type, DROP CONSTRAINT IF EXISTS ck_relationship_state,
        DROP COLUMN IF EXISTS retract_reason, DROP COLUMN IF EXISTS retract_requested_by, DROP COLUMN IF EXISTS retracted_by""",
    """ALTER TABLE corpus.relationship ADD CONSTRAINT relationship_relation_type_check CHECK (relation_type IN
        ('AMENDS','REVOKES','PARTIALLY_REVOKES','SUPERSEDES','REFERS_TO','IMPLEMENTS')) NOT VALID,
        ADD CONSTRAINT relationship_state_check CHECK (state IN ('PROPOSED','REVISION_REQUESTED','CONFIRMED','REJECTED')) NOT VALID""",
    "ALTER TABLE corpus.change_set DROP COLUMN IF EXISTS flags",
    "ALTER TABLE corpus.change DROP COLUMN IF EXISTS instruction, DROP COLUMN IF EXISTS claimed_by, DROP COLUMN IF EXISTS claimed_at",
    "ALTER TABLE corpus.provision DROP COLUMN IF EXISTS namespace",
    """ALTER TABLE corpus.document DROP CONSTRAINT IF EXISTS ck_document_instrument, DROP CONSTRAINT IF EXISTS ck_document_status,
        DROP COLUMN IF EXISTS is_synthetic, DROP COLUMN IF EXISTS unverified_source""",
]


def upgrade() -> None:
    for sql in UPGRADE:
        op.execute(sql)


def downgrade() -> None:
    """Mengembalikan struktur 021. Temuan tanpa kewajiban (fitur baru) harus diselesaikan dulu karena kolomnya wajib lagi."""
    for sql in DOWNGRADE:
        op.execute(sql)
