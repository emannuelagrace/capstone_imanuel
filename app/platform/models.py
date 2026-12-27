import uuid
from datetime import datetime, timezone

from sqlalchemy import BigInteger, Boolean, Column, DateTime, ForeignKey, Integer, Numeric, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import INET, JSONB, UUID

from app.shared.database import Base

S = {"schema": "platform"}


def _now():
    return datetime.now(timezone.utc)


class AppUser(Base):
    __tablename__ = "app_user"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    username = Column(String, unique=True, nullable=False)
    email = Column(String, unique=True, nullable=False)
    hashed_password = Column(String, nullable=False)
    role = Column(String, nullable=False)  # peran utama untuk kompatibilitas klien lama
    roles = Column(JSONB, nullable=False, default=list, server_default="[]")  # FR-GOV-002: satu atau lebih peran
    # D (soft) pada matriks "Administrasi pengguna dan peran": akun dinonaktifkan, tidak pernah dihapus fisik,
    # supaya jejak audit & approval yang menunjuk user_id tetap utuh.
    is_active = Column(Boolean, nullable=False, default=True, server_default="true")
    created_at = Column(DateTime(timezone=True), default=_now)
    failed_logins = Column(Integer, nullable=False, default=0)
    locked_until = Column(DateTime(timezone=True))


class UserSession(Base):
    """Sesi login: refresh token berotasi (hanya hash-nya disimpan) dan dapat dicabut saat logout."""
    __tablename__ = "user_session"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    refresh_hash = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), default=_now)
    last_used_at = Column(DateTime(timezone=True), default=_now)
    expires_at = Column(DateTime(timezone=True), nullable=False)
    revoked_at = Column(DateTime(timezone=True))
    revoke_reason = Column(String)
    ip = Column(INET)
    user_agent = Column(Text)


class Notification(Base):
    __tablename__ = "notification"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    kind = Column(String, nullable=False)
    title = Column(String, nullable=False)
    body = Column(Text)
    link = Column(String)            # rute di aplikasi web, mis. "temuan/<id>"
    object_type = Column(String)
    object_id = Column(UUID(as_uuid=True))
    dedupe_key = Column(String)      # unik per pengguna: pengingat yang sama tidak dikirim dua kali
    created_at = Column(DateTime(timezone=True), default=_now)
    read_at = Column(DateTime(timezone=True))


class SodBlock(Base):
    """Objek yang tidak punya pemberi persetujuan memenuhi syarat (BLOCKED_SOD). Hanya dialihkan, tidak ada override."""
    __tablename__ = "sod_block"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    object_type = Column(String, nullable=False)
    object_id = Column(UUID(as_uuid=True), nullable=False)
    capability = Column(String, nullable=False)
    maker_ids = Column(JSONB, nullable=False, default=list)
    state = Column(String, nullable=False, default="BLOCKED_SOD")
    assigned_checker_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    resolved_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    justification = Column(Text)
    created_at = Column(DateTime(timezone=True), default=_now)
    resolved_at = Column(DateTime(timezone=True))


class CopilotPromotion(Base):
    """FR-COP-006: tautan permanen dari rekaman draf ke interaksi copilot asalnya."""
    __tablename__ = "copilot_promotion"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    interaction_id = Column(UUID(as_uuid=True), ForeignKey("platform.ai_call_log.id"), nullable=False)
    target_type = Column(String, nullable=False)
    target_id = Column(UUID(as_uuid=True), nullable=False)
    missing_fields = Column(JSONB, nullable=False, default=list)
    promoted_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    promoted_at = Column(DateTime(timezone=True), default=_now)


class AuditEvent(Base):
    __tablename__ = "audit_event"
    __table_args__ = S
    id = Column(BigInteger, primary_key=True, autoincrement=True)
    actor_type = Column(String, nullable=False)
    actor_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    action = Column(String, nullable=False)
    object_type = Column(String, nullable=False)
    object_id = Column(UUID(as_uuid=True))
    before_state = Column(JSONB)
    after_state = Column(JSONB)
    correlation_id = Column(UUID(as_uuid=True), nullable=False)
    occurred_at = Column(DateTime(timezone=True), default=_now)
    # TRD §7.4 (migrasi 022): diisi otomatis dari konteks permintaan oleh app/platform/governance.py
    reason = Column(Text)
    object_version = Column(Integer)
    ip = Column(INET)
    session_id = Column(UUID(as_uuid=True))
    user_agent = Column(Text)
    triggering_event_id = Column(UUID(as_uuid=True))  # wajib untuk aktor SYSTEM


class Outbox(Base):
    __tablename__ = "outbox"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    event_type = Column(String, nullable=False)
    payload = Column(JSONB, nullable=False)
    correlation_id = Column(UUID(as_uuid=True), nullable=False)
    occurred_at = Column(DateTime(timezone=True), default=_now)
    delivered_at = Column(DateTime(timezone=True))
    attempts = Column(Integer, default=0, nullable=False)
    actor = Column(JSONB)


class Approval(Base):
    __tablename__ = "approval"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    object_type = Column(String, nullable=False)
    object_id = Column(UUID(as_uuid=True), nullable=False)
    control_point = Column(SmallInteger, nullable=False)
    maker_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    last_editor_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    checker_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    outcome = Column(String, nullable=False)
    reason = Column(String)
    object_state_snapshot = Column(JSONB, nullable=False)
    decided_at = Column(DateTime(timezone=True), default=_now)


class AiCallLog(Base):
    __tablename__ = "ai_call_log"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    template_name = Column(String, nullable=False)
    template_version = Column(String, nullable=False)
    model_id = Column(String, nullable=False)
    prompt_rendered = Column(Text, nullable=False)
    raw_response = Column(Text)
    schema_valid = Column(Boolean, nullable=False)
    grounding_passed = Column(Boolean, nullable=False)
    confidence = Column(Numeric(3, 2))
    created_at = Column(DateTime(timezone=True), default=_now)
    # FR-COP-004 (migrasi 006): siapa bertanya & status jawaban yang disajikan
    user_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    presented_state = Column(String)


class CopilotReview(Base):
    """FR-COP-005: permintaan tinjauan manusia atas jawaban copilot berkeyakinan rendah."""
    __tablename__ = "copilot_review"
    __table_args__ = S
    id = Column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    interaction_id = Column(UUID(as_uuid=True), ForeignKey("platform.ai_call_log.id"), nullable=False, unique=True)
    state = Column(String, nullable=False, default="PENDING")  # PENDING | COMPLETED
    requested_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"), nullable=False)
    requested_at = Column(DateTime(timezone=True), default=_now)
    request_note = Column(Text)
    reviewer_id = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    verdict = Column(String)  # CONFIRMED | CORRECTED | REJECTED
    corrected_text = Column(Text)
    reviewed_at = Column(DateTime(timezone=True))


class Config(Base):
    __tablename__ = "config"
    __table_args__ = S
    key = Column(String, primary_key=True)
    value = Column(Numeric, nullable=False)
    default_value = Column(Numeric, nullable=False)
    min_value = Column(Numeric, nullable=False)
    max_value = Column(Numeric, nullable=False)
    description = Column(String, nullable=False)
    updated_by = Column(UUID(as_uuid=True), ForeignKey("platform.app_user.id"))
    updated_at = Column(DateTime(timezone=True), default=_now)