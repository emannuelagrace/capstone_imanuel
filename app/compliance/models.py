import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, Date, DateTime, ForeignKey, Integer, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB, UUID

from app.shared.database import Base

S = {"schema": "compliance"}
U = lambda: UUID(as_uuid=True)  # noqa: E731


def _now():
    return datetime.now(timezone.utc)


class LegalPosition(Base):
    """Posisi hukum Peninjau Hukum (arahan mentor: tabel sendiri, berversi).
    subject_type + subject_id menunjuk objek yang dieskalasi: APPLICABILITY | OBLIGATION | CHANGE."""
    __tablename__ = "legal_position"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    subject_type = Column(String, nullable=False)
    subject_id = Column(U(), nullable=False)
    version = Column(Integer, nullable=False)
    question = Column(Text)
    position_text = Column(Text, nullable=False)
    reviewer_id = Column(U(), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=_now)


class LegalPositionCitation(Base):
    """Sitasi posisi hukum: menunjuk versi pasal tertentu (provision_version), jadi versi yang dipakai tercatat."""
    __tablename__ = "legal_position_citation"
    __table_args__ = S
    legal_position_id = Column(U(), ForeignKey("compliance.legal_position.id", ondelete="CASCADE"), primary_key=True)
    provision_version_id = Column(U(), ForeignKey("corpus.provision_version.id", ondelete="RESTRICT"), primary_key=True)


class OrganisationProfile(Base):
    __tablename__ = "organisation_profile"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    organisation_name = Column(String, nullable=False)
    entity_type = Column(String, nullable=False)
    licenses = Column(JSONB, nullable=False, default=list)
    business_lines = Column(JSONB, nullable=False, default=list)
    attributes = Column(JSONB, nullable=False, default=dict)  
    version = Column(Integer, nullable=False, default=1)
    is_default = Column(Boolean, nullable=False, default=False)   # profil yang dipakai bila tidak dipilih (Q-02: ≥ 2 profil)


class OrganisationProfileVersion(Base):
    """Riwayat versi profil: usulan Pejabat Kepatuhan → disetujui Manajer. Versi lama tidak pernah ditimpa."""
    __tablename__ = "organisation_profile_version"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    profile_id = Column(U(), ForeignKey("compliance.organisation_profile.id", ondelete="RESTRICT"), nullable=False)
    version = Column(Integer, nullable=False)
    snapshot = Column(JSONB, nullable=False)
    state = Column(String, nullable=False, default="PENDING_APPROVAL")  # PENDING_APPROVAL | APPROVED | REJECTED
    justification = Column(Text)
    changed_fields = Column(JSONB, nullable=False, default=list)
    proposed_by = Column(U(), ForeignKey("platform.app_user.id"))
    proposed_at = Column(DateTime(timezone=True), default=_now)
    decided_by = Column(U(), ForeignKey("platform.app_user.id"))
    decided_at = Column(DateTime(timezone=True))
    decision_reason = Column(Text)


class ApplicabilityCriterion(Base):
    """Kriteria keberlakuan yang dapat dievaluasi mesin terhadap profil. Hasilnya SARAN, bukan keputusan."""
    __tablename__ = "applicability_criterion"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    document_id = Column(U(), ForeignKey("corpus.document.id", ondelete="CASCADE"))  # kosong = berlaku untuk semua dokumen
    name = Column(String, nullable=False)
    field = Column(String, nullable=False)      # entity_type | licenses | business_lines | attributes.<nama>
    operator = Column(String, nullable=False)   # IN | NOT_IN | CONTAINS_ANY | EXISTS
    values = Column(JSONB, nullable=False, default=list)
    outcome = Column(String, nullable=False)
    priority = Column(Integer, nullable=False, default=100)
    is_active = Column(Boolean, nullable=False, default=True)
    citation_provision_version_id = Column(U(), ForeignKey("corpus.provision_version.id"))
    created_by = Column(U(), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=_now)


class ApplicabilityDecision(Base):
    __tablename__ = "applicability_decision"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    target_version_id = Column(U(), ForeignKey("corpus.document_version.id", ondelete="RESTRICT"), nullable=False)
    profile_id = Column(U(), ForeignKey("compliance.organisation_profile.id", ondelete="RESTRICT"), nullable=False)
    decision_value = Column(String, nullable=False)
    reason_text = Column(String, nullable=False)
    relied_upon_attributes = Column(JSONB, nullable=False, default=dict)
    maker_id = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    approver_id = Column(U(), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=_now)
    state = Column(String, nullable=False, default="IN_ASSESSMENT")
    cited_provision_version_ids = Column(JSONB, nullable=False, default=list)
    scope_provision_version_ids = Column(JSONB, nullable=False, default=list)
    legal_question = Column(Text)
    legal_position_id = Column(U(), ForeignKey("compliance.legal_position.id"))   # posisi hukum (tabel sendiri)
    legal_position_version = Column(Integer)                                      # versi posisi hukum yang dipakai
    submitted_at = Column(DateTime(timezone=True))    
    decided_at = Column(DateTime(timezone=True))
    return_reason = Column(Text)
    review_owner_id = Column(U(), ForeignKey("platform.app_user.id"))
    review_target_date = Column(Date)
    suggested_value = Column(String)
    superseded_by = Column(U(), ForeignKey("compliance.applicability_decision.id"))
    last_editor_id = Column(U(), ForeignKey("platform.app_user.id"))   # penyunting terakhir (pemisahan tugas)


class Obligation(Base):
    __tablename__ = "obligation"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    applicability_decision_id = Column(U(), ForeignKey("compliance.applicability_decision.id", ondelete="RESTRICT"), nullable=False)
    primary_citation_id = Column(U(), ForeignKey("corpus.provision_version.id", ondelete="RESTRICT"), nullable=False)
    original_text = Column(Text, nullable=False)
    plain_language_summary = Column(Text)
    required_actions = Column(JSONB, nullable=False, default=list)
    frequency = Column(String)
    deadline_expression = Column(String)
    required_evidence = Column(String)
    confidence = Column(Numeric(3, 2))
    derived_from_ai = Column(Boolean, nullable=False, default=True)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"))
    validator_id = Column(U(), ForeignKey("platform.app_user.id"))
    approver_id = Column(U(), ForeignKey("platform.app_user.id"))
    state = Column(String, nullable=False, default="AI_DRAFT")
    created_at = Column(DateTime(timezone=True), default=_now)
    supporting_phrases = Column(JSONB, nullable=False, default=list)
    ai_call_id = Column(U(), ForeignKey("platform.ai_call_log.id"))
    model_id = Column(String)
    low_confidence = Column(Boolean, nullable=False, default=False)
    low_confidence_reviewed_by = Column(U(), ForeignKey("platform.app_user.id"))
    reopen_reason = Column(Text)
    legal_question = Column(Text)   # FRD Eksibit 33: pertanyaan eskalasi (wajib)
    legal_position_id = Column(U(), ForeignKey("compliance.legal_position.id"))   # posisi hukum (tabel sendiri)
    legal_position_version = Column(Integer)  # versi posisi hukum yang dipakai
    regulated_entity = Column(String)
    prohibited_actions = Column(JSONB, nullable=False, default=list)
    condition_text = Column(Text)
    reporting_recipient = Column(String)
    materiality = Column(String)                                    # HIGH | MEDIUM | LOW, ditetapkan manusia
    # ---- field FRD §11.3 (migrasi 022)
    supporting_citation_ids = Column(JSONB, nullable=False, default=list)
    citation_unit = Column(String)                                  # mis. "ayat (1)/huruf a" di dalam pasal yang disitasi
    deadline_type = Column(String)                                  # ABSOLUTE_DATE | RELATIVE_TO_EVENT | PERIODIC | NONE
    deadline_date = Column(Date)
    response_window = Column(String)                                # mis. "24 jam"
    trigger_condition = Column(Text)
    effective_date = Column(Date)
    sunset_date = Column(Date)
    obligation_character = Column(String)
    sanction_reference = Column(Text)
    notes = Column(Text)
    flags = Column(JSONB, nullable=False, default=list)             # DEADLINE_UNPARSED | OWNER_VACANT
    ai_original_snapshot = Column(JSONB)                            # draf AI apa adanya, tetap ada setelah disunting
    last_editor_id = Column(U(), ForeignKey("platform.app_user.id"))
    superseded_by = Column(U(), ForeignKey("compliance.obligation.id"))
    retired_reason = Column(Text)


class ObligationOccurrence(Base):
    """Satu kemunculan (tenggat) dari kewajiban aktif, FR-AOM-008."""
    __tablename__ = "obligation_occurrence"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    obligation_id = Column(U(), ForeignKey("compliance.obligation.id", ondelete="RESTRICT"), nullable=False)
    due_date = Column(Date, nullable=False)
    period_label = Column(String, nullable=False)
    status = Column(String, nullable=False, default="UPCOMING")   # UPCOMING | DUE | OVERDUE | MET | NOT_MET
    evidence_id = Column(U(), ForeignKey("compliance.evidence.id"))
    note = Column(Text)
    flags = Column(JSONB, nullable=False, default=list)
    decided_by = Column(U(), ForeignKey("platform.app_user.id"))
    decided_at = Column(DateTime(timezone=True))
    created_at = Column(DateTime(timezone=True), default=_now)


class OwnershipHistory(Base):
    """Riwayat kepemilikan kewajiban/kontrol berbatas waktu; periode lama ditutup, tidak pernah ditimpa."""
    __tablename__ = "ownership_history"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    object_type = Column(String, nullable=False)   # obligation | control
    object_id = Column(U(), nullable=False)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    assigned_by = Column(U(), ForeignKey("platform.app_user.id"))
    effective_from = Column(DateTime(timezone=True), default=_now)
    effective_to = Column(DateTime(timezone=True))
    acknowledged_at = Column(DateTime(timezone=True))
    declined_at = Column(DateTime(timezone=True))
    decline_reason = Column(Text)
    approved_by = Column(U(), ForeignKey("platform.app_user.id"))
    approved_at = Column(DateTime(timezone=True))
    reassignment_reason = Column(Text)
    escalated_at = Column(DateTime(timezone=True))


class Risk(Base):
    __tablename__ = "risk"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    obligation_id = Column(U(), ForeignKey("compliance.obligation.id", ondelete="RESTRICT"), nullable=False)
    title = Column(String, nullable=False)
    severity = Column(String, nullable=False, default="MEDIUM")   # peringkat inheren, diturunkan dari likelihood × impact
    origin = Column(String, nullable=False, default="HUMAN")
    description = Column(Text)
    category = Column(String)
    likelihood = Column(String)
    impact = Column(String)
    residual_rating = Column(String)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"))
    state = Column(String, nullable=False, default="ACTIVE")       # ACTIVE | RETIRED
    retired_reason = Column(Text)


class Control(Base):
    __tablename__ = "control"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    risk_id = Column(U(), ForeignKey("compliance.risk.id", ondelete="RESTRICT"))
    title = Column(String, nullable=False)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"))
    source_changed = Column(Boolean, nullable=False, default=False)
    origin = Column(String, nullable=False, default="HUMAN")
    review_state = Column(String, nullable=False, default="APPROVED")   # PROPOSED | APPROVED
    reviewed_by = Column(U(), ForeignKey("platform.app_user.id"))
    description = Column(Text)
    control_type = Column(String)            # PREVENTIVE | DETECTIVE | CORRECTIVE
    automation_level = Column(String)        # MANUAL | SEMI_AUTOMATED | AUTOMATED
    frequency = Column(String)
    responsible_function = Column(String)
    expected_evidence_type = Column(String)  # menggerakkan templat permintaan bukti (BR-RCM-002-3)
    procedure_reference = Column(String)
    lifecycle_state = Column(String, nullable=False, default="ACTIVE")   # DRAFT | ACTIVE | RETIRED
    retired_reason = Column(Text)


class ObligationControlMap(Base):
    __tablename__ = "obligation_control_map"
    __table_args__ = S
    obligation_id = Column(U(), ForeignKey("compliance.obligation.id", ondelete="RESTRICT"), primary_key=True)
    control_id = Column(U(), ForeignKey("compliance.control.id", ondelete="RESTRICT"), primary_key=True)
    coverage = Column(String, nullable=False, default="FULL")      # FULL | PARTIAL (NONE = compliance.uncontrolled_gap)
    rationale = Column(Text)
    gap_description = Column(Text)                                  # wajib bila PARTIAL
    state = Column(String, nullable=False, default="CONFIRMED")     # CONFIRMED | REVIEW_REQUIRED | RETIRED
    confirmed_by = Column(U(), ForeignKey("platform.app_user.id"))
    confirmed_at = Column(DateTime(timezone=True), default=_now)


class UncontrolledGap(Base):
    """Kesenjangan tanpa kontrol yang dicatat eksplisit (cakupan NONE) beserta pemilik, target, dan temuannya."""
    __tablename__ = "uncontrolled_gap"
    __table_args__ = S
    obligation_id = Column(U(), ForeignKey("compliance.obligation.id", ondelete="RESTRICT"), primary_key=True)
    rationale = Column(Text, nullable=False)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    target_date = Column(Date, nullable=False)
    finding_id = Column(U(), ForeignKey("compliance.finding.id"))
    recorded_by = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    recorded_at = Column(DateTime(timezone=True), default=_now)


class ObligationRiskMap(Base):
    __tablename__ = "obligation_risk_map"
    __table_args__ = S
    obligation_id = Column(U(), ForeignKey("compliance.obligation.id"), primary_key=True)
    risk_id = Column(U(), ForeignKey("compliance.risk.id"), primary_key=True)


class ControlEvidenceMap(Base):
    __tablename__ = "control_evidence_map"
    __table_args__ = S
    control_id = Column(U(), ForeignKey("compliance.control.id"), primary_key=True)
    evidence_id = Column(U(), ForeignKey("compliance.evidence.id"), primary_key=True)

class Evidence(Base):
    __tablename__ = "evidence"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    control_id = Column(U(), ForeignKey("compliance.control.id", ondelete="RESTRICT"))
    remediation_action_id = Column(U(), ForeignKey("compliance.remediation_action.id", ondelete="RESTRICT"))
    filename = Column(String, nullable=False)
    object_key = Column(String, nullable=False)
    sha256 = Column(String(64), nullable=False)
    description = Column(String)
    size_bytes = Column(BigInteger)
    state = Column(String, nullable=False, default="SUBMITTED")
    uploaded_by = Column(U(), ForeignKey("platform.app_user.id"))
    uploaded_at = Column(DateTime(timezone=True), default=_now)
    reviewed_by = Column(U(), ForeignKey("platform.app_user.id"))
    reviewed_at = Column(DateTime(timezone=True))
    review_rationale = Column(String)
    ai_review = Column(JSONB)
    request_id = Column(U(), ForeignKey("compliance.evidence_request.id"))
    evidence_type = Column(String)
    period_start = Column(Date)
    period_end = Column(Date)
    source_system = Column(String)
    valid_until = Column(Date)
    is_synthetic = Column(Boolean, nullable=False, default=False)
    supersedes_id = Column(U(), ForeignKey("compliance.evidence.id"))


class AssessmentCampaign(Base):
    """Kampanye asesmen FR-CAS-001/004: ruang lingkup diresolusi menjadi daftar kontrol konkret dan dibekukan saat dimulai."""
    __tablename__ = "assessment_campaign"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False)
    period_start = Column(Date, nullable=False)
    period_end = Column(Date, nullable=False)
    assessment_type = Column(String, nullable=False)   # DESIGN_ONLY | OPERATING_EFFECTIVENESS | BOTH
    scope_definition = Column(JSONB, nullable=False, default=dict)
    resolved_control_ids = Column(JSONB, nullable=False, default=list)
    basis_versions = Column(JSONB, nullable=False, default=dict)
    scope_changes = Column(JSONB, nullable=False, default=list)
    state = Column(String, nullable=False, default="PLANNED")
    cycle = Column(Integer, nullable=False, default=1)
    reopened_from = Column(U(), ForeignKey("compliance.assessment_campaign.id"))
    summary_snapshot = Column(JSONB)
    returned_reason = Column(Text)
    created_by = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    started_at = Column(DateTime(timezone=True))
    submitted_by = Column(U(), ForeignKey("platform.app_user.id"))
    submitted_at = Column(DateTime(timezone=True))
    signed_off_by = Column(U(), ForeignKey("platform.app_user.id"))
    signed_off_at = Column(DateTime(timezone=True))


class EvidenceRequest(Base):
    """Permintaan bukti FR-EVR-001: satu pemilik akuntabel dan satu tanggal jatuh tempo."""
    __tablename__ = "evidence_request"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    control_id = Column(U(), ForeignKey("compliance.control.id", ondelete="RESTRICT"), nullable=False)
    campaign_id = Column(U(), ForeignKey("compliance.assessment_campaign.id"))
    occurrence_id = Column(U(), ForeignKey("compliance.obligation_occurrence.id"))
    description = Column(Text, nullable=False)
    expected_type = Column(String, nullable=False)
    period_start = Column(Date)
    period_end = Column(Date)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    due_date = Column(Date, nullable=False)
    state = Column(String, nullable=False, default="REQUESTED")
    override_reason = Column(Text)
    unavailable_reason = Column(Text)
    finding_id = Column(U(), ForeignKey("compliance.finding.id"))
    escalated_at = Column(DateTime(timezone=True))
    created_by = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)


class Assessment(Base):
    __tablename__ = "assessment"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    control_id = Column(U(), ForeignKey("compliance.control.id", ondelete="RESTRICT"), nullable=False)
    result = Column(String, nullable=False)  # ringkasan = efektivitas operasional (kompatibel dgn versi lama)
    notes = Column(String)
    design_result = Column(String)
    period_start = Column(Date)
    period_end = Column(Date)
    scope = Column(String)
    risk_rating = Column(String)  # HIGH | MEDIUM | LOW
    next_review_date = Column(Date)
    operating_result = Column(String)
    design_rationale = Column(String)
    operating_rationale = Column(String)
    state = Column(String, nullable=False, default="CONCLUDED")
    assessed_by = Column(U(), ForeignKey("platform.app_user.id"))
    assessed_at = Column(DateTime(timezone=True), default=_now)
    submitted_by = Column(U(), ForeignKey("platform.app_user.id"))
    submitted_at = Column(DateTime(timezone=True))
    signed_off_by = Column(U(), ForeignKey("platform.app_user.id"))
    signed_off_at = Column(DateTime(timezone=True))
    return_reason = Column(String)
    campaign_id = Column(U(), ForeignKey("compliance.assessment_campaign.id"))

class ControlSelfAssessment(Base):
    """Pernyataan self-assessment Pemilik Kontrol (masukan bagi Pejabat Kepatuhan, bukan kesimpulan asesmen)."""
    __tablename__ = "control_self_assessment"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    control_id = Column(U(), ForeignKey("compliance.control.id", ondelete="RESTRICT"), nullable=False)
    design_answer = Column(String, nullable=False)      # YES | PARTIAL | NO
    operating_answer = Column(String, nullable=False)   # YES | PARTIAL | NO
    comment = Column(Text)
    submitted_by = Column(U(), ForeignKey("platform.app_user.id"), nullable=False)
    submitted_at = Column(DateTime(timezone=True), default=_now)

class Finding(Base):
    __tablename__ = "finding"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    # kewajiban ATAU kontrol wajib tertaut (CHECK ck_finding_linked)
    obligation_id = Column(U(), ForeignKey("compliance.obligation.id", ondelete="RESTRICT"))
    related_obligation_ids = Column(JSONB, nullable=False, default=list)   # semua kewajiban yang ditopang kontrol yang lemah
    kind = Column(String, nullable=False)
    title = Column(String)
    description = Column(String, nullable=False)
    severity = Column(String, nullable=False, default="MEDIUM")
    source_type = Column(String, nullable=False, default="MANUAL")
    control_id = Column(U(), ForeignKey("compliance.control.id", ondelete="RESTRICT"))
    assessment_id = Column(U(), ForeignKey("compliance.assessment.id", ondelete="RESTRICT"))
    owner_id = Column(U(), ForeignKey("platform.app_user.id"))
    raised_by = Column(U(), ForeignKey("platform.app_user.id"))
    target_closure_date = Column(Date)
    state = Column(String, nullable=False, default="OPEN")
    closure_submitted_by = Column(U(), ForeignKey("platform.app_user.id"))
    closure_submitted_at = Column(DateTime(timezone=True))
    closed_by = Column(U(), ForeignKey("platform.app_user.id"))
    closed_at = Column(DateTime(timezone=True))
    closure_rationale = Column(String)
    risk_acceptance_rationale = Column(String)
    risk_accepted_by = Column(U(), ForeignKey("platform.app_user.id"))
    risk_review_date = Column(Date)
    reopened_count = Column(Integer, nullable=False, default=0)
    root_cause = Column(Text)            # akar penyebab (proposal slide 16)
    recommendation = Column(Text)        # rekomendasi tindakan
    priority = Column(String)            # HIGH | MEDIUM | LOW
    created_at = Column(DateTime(timezone=True), default=_now)
    updated_at = Column(DateTime(timezone=True), default=_now, onupdate=_now)


class RemediationAction(Base):
    __tablename__ = "remediation_action"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    finding_id = Column(U(), ForeignKey("compliance.finding.id", ondelete="RESTRICT"), nullable=False)
    description = Column(String, nullable=False)
    expected_outcome = Column(String)
    due_date = Column(Date, nullable=False)
    original_due_date = Column(Date, nullable=False)
    extension_history = Column(JSONB, nullable=False, default=list)
    owner_id = Column(U(), ForeignKey("platform.app_user.id"))
    state = Column(String, nullable=False, default="OPEN")
    created_by = Column(U(), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=_now)
    started_at = Column(DateTime(timezone=True))
    completed_at = Column(DateTime(timezone=True))
    completion_note = Column(String)
    cancelled_reason = Column(String)


class ComplianceReport(Base):
    __tablename__ = "compliance_report"
    __table_args__ = S
    id = Column(U(), primary_key=True, default=uuid.uuid4)
    title = Column(String, nullable=False)
    payload = Column(JSONB, nullable=False)
    state = Column(String, nullable=False, default="DRAFT")
    created_by = Column(U(), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=_now)
    generated_by = Column(U(), ForeignKey("platform.app_user.id"))
    submitted_at = Column(DateTime(timezone=True))
    issued_by = Column(U(), ForeignKey("platform.app_user.id"))
    issued_at = Column(DateTime(timezone=True))
    return_reason = Column(String)
    withdrawn_reason = Column(String)
    withdrawn_at = Column(DateTime(timezone=True))
    superseded_by = Column(U(), ForeignKey("compliance.compliance_report.id"))
    disclaimer_version = Column(String)
    scope_key = Column(String, nullable=False, default="ALL")   # laporan baru hanya menggantikan laporan bercakupan sama
