import uuid

from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, Computed, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR, UUID

from app.shared.database import Base

S = {"schema": "corpus"}


class RegulatorySource(Base):
    __tablename__ = "regulatory_source"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    name = Column(String, nullable=False, unique=True)
    category = Column(String, nullable=False)
    issuer_name = Column(String, nullable=False)
    base_url = Column(String, nullable=False)
    permitted_use_statement = Column(String)
    status = Column(String, nullable=False, default="DRAFT")  # DRAFT | PENDING_USE_REVIEW | ACTIVE | SUSPENDED | RETIRED
    # tata kelola sumber (migrasi 006, FR-RKM-001)
    url_allow_list = Column(JSONB, nullable=False, default=list)  # awalan URL asal yang sah untuk sumber ini
    citation_requirement_text = Column(String)
    created_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    submitted_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    approved_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    approved_at = Column(DateTime(timezone=True))
    return_reason = Column(String)
    consecutive_failures = Column(Integer, nullable=False, default=0)  # 3 kegagalan berturut-turut → SUSPENDED


class CuratedUrl(Base):
    """URL dokumen yang dikurasi manusia (RKR-07, Q-04). Bukan crawler: hanya URL ini yang diambil, satu per satu."""
    __tablename__ = "curated_url"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document.id", ondelete="CASCADE"), nullable=False)
    url = Column(String, nullable=False, unique=True)
    state = Column(String, nullable=False, default="PENDING_APPROVAL")  # PENDING_APPROVAL | ACTIVE | REJECTED | DISABLED
    proposed_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    proposed_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    approved_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    approved_at = Column(DateTime(timezone=True))
    last_checked_at = Column(DateTime(timezone=True))
    last_result = Column(String)
    last_sha256 = Column(String)


class Document(Base):
    __tablename__ = "document"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_id = Column(UUID(as_uuid=True), ForeignKey("corpus.regulatory_source.id", ondelete="RESTRICT"), nullable=False)
    canonical_number = Column(String, unique=True, nullable=False)
    instrument_type = Column(String, nullable=False)
    issuer = Column(String, nullable=False)
    title_id = Column(String, nullable=False)
    status = Column(String, nullable=False, default="DRAFT")
        # FR-RKM-010: dasar perubahan status (RELATIONSHIP | DATE | MANUAL_OVERRIDE) beserta justifikasinya (migrasi 015)
    status_basis = Column(String)
    status_justification = Column(Text)
    transitional_note = Column(Text)  # wajib untuk SUPERSEDED_WITH_TRANSITION
    status_changed_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    status_changed_at = Column(DateTime(timezone=True))
    # waktu dokumen didaftarkan; dipakai untuk mengurutkan daftar korpus (terbaru di atas)
    created_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
        # metadata katalog (migrasi 008) — semua boleh kosong
    year = Column(Integer)                  # tahun peraturan; diisi otomatis dari nomor bila kosong
    enacted_date = Column(Date)             # tanggal penetapan
    promulgated_date = Column(Date)         # tanggal pengundangan
    gazette_ref = Column(String)            # rujukan lembaran/berita negara
    is_synthetic = Column(Boolean, nullable=False, default=False)       # teks buatan untuk demo, bukan teks resmi
    unverified_source = Column(Boolean, nullable=False, default=False)  # RKR-06 UNVERIFIED_SOURCE: memblokir laporan


class DocumentVersion(Base):
    __tablename__ = "document_version"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document.id", ondelete="RESTRICT"), nullable=False)
    version_number = Column(Integer, nullable=False)
    sha256 = Column(String(64), nullable=False)
    origin_url = Column(String, nullable=False)
    canonical_text_ref = Column(String, nullable=False)
    effective_date = Column(Date, nullable=False)
    state = Column(String, nullable=False, default="PARSING")
    is_partial = Column(Boolean, nullable=False, default=False)
    extraction_method = Column(String, nullable=False, default="TEXT_LAYER")  # TEXT_LAYER | OCR | PLAIN_TEXT
    ocr_pages = Column(JSONB, nullable=False, default=list)
    # provenans berkas (migrasi 006, FR-RKM-002)
    file_name = Column(String)
    mime_type = Column(String)
    size_bytes = Column(BigInteger)
    uploaded_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    # BR-RKM-002-1: tanggal pengambilan berkas dari sumbernya (wajib; migrasi 014)
    retrieved_at = Column(DateTime(timezone=True), nullable=False, server_default=func.now())


class VersionWithdrawal(Base):
    """Permintaan tarik versi terbit: Analis mengajukan, Manajer Kepatuhan memutuskan (FRD PUBLISHED → WITHDRAWN)."""
    __tablename__ = "version_withdrawal"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_version_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document_version.id", ondelete="RESTRICT"), nullable=False)
    reason = Column(Text, nullable=False)
    state = Column(String, nullable=False, default="PENDING")  # PENDING | APPROVED | REJECTED
    requested_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    requested_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    decided_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    decided_at = Column(DateTime(timezone=True))
    decision_reason = Column(Text)
    impact = Column(JSONB, nullable=False, default=dict)  # objek hilir yang ditandai saat penarikan disetujui


class Provision(Base):
    __tablename__ = "provision"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document.id", ondelete="RESTRICT"), nullable=False)
    provision_key = Column(String, nullable=False)
    provision_type = Column(String, nullable=False)
    number_label = Column(String, nullable=False)
    hierarchical_path = Column(String, nullable=False)
    namespace = Column(String, nullable=False, default="SUBSTANTIVE")  # AMENDING = Pasal I/II peraturan perubahan


class ProvisionVersion(Base):
    __tablename__ = "provision_version"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    provision_id = Column(UUID(as_uuid=True), ForeignKey("corpus.provision.id", ondelete="RESTRICT"), nullable=False)
    document_version_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document_version.id", ondelete="RESTRICT"), nullable=False)
    sequence = Column(Integer, nullable=False)
    text = Column(Text, nullable=False)
    segmentation_confidence = Column(Numeric(3, 2), nullable=False, default=0.85)
    corrected_by_human = Column(Boolean, nullable=False, default=False)
    low_confidence_text = Column(Boolean, nullable=False, default=False)  # teks OCR belum dikonfirmasi analis
    text_search = Column(TSVECTOR, Computed("to_tsvector('indonesian', text)", persisted=True))


class ChangeSet(Base):
    __tablename__ = "change_set"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    base_version_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document_version.id", ondelete="RESTRICT"), nullable=False)
    new_version_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document_version.id", ondelete="RESTRICT"), nullable=False)
    # FR-RCI-001: pemicu (MANUAL | NEW_VERSION_PUBLISHED | RELATIONSHIP_AMENDS) dan penanda lintas dokumen
    trigger_type = Column(String, nullable=False, default="MANUAL")
    is_cross_document = Column(Boolean, nullable=False, default=False)
    flags = Column(JSONB, nullable=False, default=list)  # mis. PARSE_ARTEFACT_SUSPECTED
    created_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Change(Base):
    __tablename__ = "change"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    change_set_id = Column(UUID(as_uuid=True), ForeignKey("corpus.change_set.id", ondelete="RESTRICT"), nullable=False)
    provision_id = Column(UUID(as_uuid=True), ForeignKey("corpus.provision.id", ondelete="RESTRICT"), nullable=False)
    base_pv_id = Column(UUID(as_uuid=True), ForeignKey("corpus.provision_version.id", ondelete="RESTRICT"))
    new_pv_id = Column(UUID(as_uuid=True), ForeignKey("corpus.provision_version.id", ondelete="RESTRICT"))
    change_type = Column(String, nullable=False)
    similarity = Column(Numeric(5, 4))
    is_material = Column(Boolean, nullable=False, default=False)
    diff_html = Column(Text)
    review_state = Column(String, nullable=False, default="DETECTED")
    semantic_type = Column(String)
    analyst_material = Column(Boolean)
    review_reason = Column(Text)
    legal_question = Column(Text)
    legal_position_id = Column(UUID(as_uuid=True), ForeignKey("compliance.legal_position.id"))   # posisi hukum
    legal_position_version = Column(Integer)                                                    # versi yang dipakai    
    validated_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    validated_at = Column(DateTime(timezone=True))
    confirmed_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    confirmed_at = Column(DateTime(timezone=True))
    ai_summary = Column(Text)
    ai_impact = Column(Text)
    ai_material = Column(Boolean)
    return_reason = Column(Text)
    impact = Column(JSONB, nullable=False, default=dict)
    instruction = Column(JSONB)  # instruksi amandemen: {action, target_label, new_label, new_text}
    claimed_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    claimed_at = Column(DateTime(timezone=True))


class Relationship(Base):
    __tablename__ = "relationship"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    source_document_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document.id", ondelete="RESTRICT"), nullable=False)
    target_document_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document.id", ondelete="RESTRICT"), nullable=False)
    relation_type = Column(String, nullable=False)
    citing_provision_version_id = Column(UUID(as_uuid=True), ForeignKey("corpus.provision_version.id", ondelete="RESTRICT"))
    state = Column(String, nullable=False, default="PROPOSED")
    note = Column(Text)
    proposed_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    confirmed_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    legal_note = Column(Text)                                                        # catatan hukum Peninjau Hukum
    legal_reviewer_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    reject_reason = Column(Text) 
    rejected_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))                                                    # alasan penolakan Manajer
    # FR-RKM-009 krit. 4: pasal dokumen target yang dicabut (wajib untuk PARTIALLY_REVOKES)
    affected_provisions = Column(JSONB, nullable=False, default=list)
    retract_reason = Column(Text)
    retract_requested_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    retracted_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))

class TaxonomyLabel(Base):
    __tablename__ = "taxonomy_label"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    document_id = Column(UUID(as_uuid=True), ForeignKey("corpus.document.id", ondelete="RESTRICT"), nullable=False)
    dimension = Column(String, nullable=False)
    value = Column(String, nullable=False)
    state = Column(String, nullable=False, default="SUGGESTED")
    source = Column(String, nullable=False, default="RULE")
    reason = Column(Text)
    decided_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))

class TaxonomyRule(Base):
    __tablename__ = "taxonomy_rule"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    dimension = Column(String, nullable=False)
    keyword = Column(String, nullable=False)
    value = Column(String, nullable=False)
    is_active = Column(Boolean, nullable=False, default=True)
    created_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))