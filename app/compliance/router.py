from datetime import date, timedelta
from typing import Literal, Optional
from app.copilot.drafts import make_draft
from fastapi import APIRouter, Depends, File, Form, UploadFile, BackgroundTasks
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.orm import Session

from app.ai import gateway
from app.compliance.models import (Assessment, Control, ControlSelfAssessment, Evidence, Finding, Obligation,
                                   ObligationControlMap, OrganisationProfile, Risk)
from app.corpus.models import Document, DocumentVersion, Provision, ProvisionVersion
from app.platform.governance import audit, record_approval
from app.platform.models import AiCallLog, AppUser
from app.platform.permissions import allows, ensure_owner, own_only, require
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.compliance.common import iso, now, require_text, sid, user_names
from app.compliance.legal_position import legal_position_view, record_legal_position
from app.platform.config_service import get_value, window_days
from app.shared.vocabularies import (AppRole, ApplicabilityValue, AssessmentState,
                                     ControlPoint, ControlResult, DesignResult, EvidenceState, FindingSource,
                                     ObligationState, OperatingResult, Severity)

router = APIRouter(prefix="/api/v1/compliance", tags=["compliance"])
# Otorisasi = matriks RBAC (app/shared/rbac_matrix.py); tiap endpoint menyebut kapabilitas + huruf aksi pada tabel.


def _get(db: Session, model, id_):
    try:
        obj = db.get(model, id_)
    except Exception:
        db.rollback()
        obj = None
    if obj is None:
        raise AppError(404, "NOT_FOUND", f"{model.__name__} tidak ditemukan")
    return obj


class ProfileIn(BaseModel):
    organisation_name: str
    entity_type: str
    licenses: list[str] = []
    business_lines: list[str] = []
    attributes: dict[str, str] = {}


class ExtractIn(BaseModel):
    provision_version_id: str
    profile_id: Optional[str] = None

class ManualObligationIn(BaseModel):
    """FR-AOM-004 (d): jalur manual (tanpa AI) — selalu tersedia, terutama saat layanan AI tidak tersedia."""
    provision_version_id: str
    profile_id: Optional[str] = None
    plain_language_summary: str = ""
    required_actions: list[str] = []
    frequency: Optional[str] = None
    deadline_expression: Optional[str] = None
    required_evidence: Optional[str] = None

class ValidateIn(BaseModel):
    owner_id: str
    plain_language_summary: Optional[str] = None
    low_confidence_reviewed: bool = False


class ReopenIn(BaseModel):
    reason: str
    new_provision_version_id: Optional[str] = None


class DecisionIn(BaseModel):
    outcome: str  # APPROVED | REJECTED
    reason: Optional[str] = None

class EscalateIn(BaseModel):
    question: str


class LegalAnswerIn(BaseModel):
    answer: str
    citation_provision_version_ids: list[str] = []  # wajib >= 1 (FRD Eksibit 33; TRD guard legal_position_cited)

class RiskIn(BaseModel):
    obligation_id: str
    title: str
    severity: str = "MEDIUM"


class ControlIn(BaseModel):
    risk_id: Optional[str] = None
    title: str
    owner_id: Optional[str] = None


# ---------- profil & keberlakuan ----------
@router.post("/profiles", response_model=ResponseWrapper[dict])
def create_profile(body: ProfileIn, db: Session = Depends(get_db), user: AppUser = Depends(require("org_profile", "C"))):
    p = OrganisationProfile(**body.model_dump())
    db.add(p)
    db.flush()
    audit(db, user.id, "PROFILE_CREATED", "organisation_profile", p.id)
    db.commit()
    return ResponseWrapper(data={"id": str(p.id)})


# ---------- kewajiban ----------
@router.post("/obligations/extract", response_model=ResponseWrapper[dict])
def extract(body: ExtractIn, db: Session = Depends(get_db),
            user: AppUser = Depends(require("obligation", "C"))):  # Analis: C/draft (hanya AI_DRAFT, memang itu keluaran endpoint ini); Pejabat: C
    pv = _get(db, ProvisionVersion, body.provision_version_id)
    dv = db.get(DocumentVersion, pv.document_version_id)
    if dv.state != "PUBLISHED":
        raise AppError(409, "VERSION_NOT_PUBLISHED", "Ekstraksi hanya untuk versi yang sudah terbit")
    # FR-RKM-004 lapis kedua: AI tidak boleh menyusun kewajiban dari teks OCR yang belum diperiksa
    # (normalnya tidak terjadi karena publikasi sudah diblokir; ini pengaman tambahan)
    if pv.low_confidence_text:
        raise AppError(422, "LOW_CONFIDENCE_TEXT_BLOCKED", "Teks pasal hasil OCR belum dikonfirmasi analis")
    from app.compliance.applicability import _profile, approved_decision_for
    profile = _profile(db, body.profile_id)
    decision = approved_decision_for(db, dv.id, profile.id)
    if decision is None:
        raise AppError(409, "APPLICABILITY_NOT_APPROVED",
                       "Belum ada keputusan keberlakuan yang DISETUJUI untuk versi ini (W7). Buat di halaman Keberlakuan.")
    if decision.decision_value not in (ApplicabilityValue.APPLICABLE.value, ApplicabilityValue.PARTIALLY_APPLICABLE.value):
        raise AppError(409, "NOT_APPLICABLE", f"Keberlakuan: {decision.decision_value}. {decision.reason_text}")
    if (decision.decision_value == ApplicabilityValue.PARTIALLY_APPLICABLE.value
            and str(pv.id) not in (decision.scope_provision_version_ids or [])):
        raise AppError(409, "OUT_OF_APPLICABILITY_SCOPE", "Ketentuan ini tidak termasuk daftar ketentuan yang berlaku")
    try:
        res = gateway.extract_obligations(db, pv.text)
    except gateway.AIUnavailableException as e:
        # FR-AOM-004: kejadian AI tidak tersedia dicatat di jejak audit; Pejabat diarahkan ke jalur manual
        audit(db, user.id, "AI_SERVICE_UNAVAILABLE", "provision_version", pv.id, after={"error": str(e)[:200]})
        db.commit()
        raise AppError(503, "AI_UNAVAILABLE", f"AI tidak tersedia, gunakan jalur manual (tombol Susun manual): {e}")
    if not res.schema_valid:
        db.commit()
        raise AppError(422, "AI_SCHEMA_VIOLATION", "Keluaran AI tidak sesuai skema")
    if not res.grounding_passed:
        db.commit()
        raise AppError(422, "AI_GROUNDING_FAILED", "Frasa pendukung AI tidak ditemukan verbatim pada teks pasal")
    created = []
    floor = get_value(db, "ai.confidence_floor")  # E8.3: di bawah ambang → LOW_CONFIDENCE, wajib ditinjau eksplisit
    for o in res.parsed.obligations:
        ob = Obligation(applicability_decision_id=decision.id, primary_citation_id=pv.id, original_text=pv.text,
                        plain_language_summary=o.plain_language_summary, required_actions=o.required_actions,
                        frequency=o.frequency, deadline_expression=o.deadline_expression,
                        required_evidence=o.required_evidence, confidence=o.confidence,
                        derived_from_ai=True, state=ObligationState.AI_DRAFT.value,
                        supporting_phrases=o.supporting_phrases, ai_call_id=res.log_id, model_id=res.model_id,
                        low_confidence=o.confidence < floor)
        db.add(ob)
        db.flush()
        created.append(str(ob.id))
        audit(db, user.id, "OBLIGATION_AI_DRAFTED", "obligation", ob.id, after={"ai_call": res.log_id})
    db.commit()
    return ResponseWrapper(data={"obligation_ids": created, "model": res.model_id, "ai_label": "AI_DRAFT"})

@router.post("/obligations/manual", response_model=ResponseWrapper[dict])
def create_manual_obligation(body: ManualObligationIn, db: Session = Depends(get_db),
                             user: AppUser = Depends(require("obligation", "C", only=[AppRole.COMPLIANCE_OFFICER]))):
    """FR-AOM-004 (d) & krit. 5: Pejabat Kepatuhan menyusun kewajiban sendiri (tanpa AI), lalu kewajiban itu
    melewati jalur validasi penuh (Validasi → Persetujuan Manajer). Syaratnya sama dengan ekstraksi AI."""
    pv = _get(db, ProvisionVersion, body.provision_version_id)
    dv = db.get(DocumentVersion, pv.document_version_id)
    if dv.state != "PUBLISHED":
        raise AppError(409, "VERSION_NOT_PUBLISHED", "Kewajiban hanya dapat disusun dari versi yang sudah terbit")
    if pv.low_confidence_text:
        raise AppError(422, "LOW_CONFIDENCE_TEXT_BLOCKED", "Teks pasal hasil OCR belum dikonfirmasi analis")
    from app.compliance.applicability import _profile, approved_decision_for
    decision = approved_decision_for(db, dv.id, _profile(db, body.profile_id).id)
    if decision is None or decision.decision_value not in (ApplicabilityValue.APPLICABLE.value,
                                                          ApplicabilityValue.PARTIALLY_APPLICABLE.value):
        raise AppError(409, "APPLICABILITY_NOT_APPROVED",
                       "Belum ada keputusan keberlakuan yang DISETUJUI (berlaku/berlaku sebagian) untuk versi ini")
    if (decision.decision_value == ApplicabilityValue.PARTIALLY_APPLICABLE.value
            and str(pv.id) not in (decision.scope_provision_version_ids or [])):
        raise AppError(409, "OUT_OF_APPLICABILITY_SCOPE", "Ketentuan ini tidak termasuk daftar ketentuan yang berlaku")
    summary = require_text(body.plain_language_summary, "plain_language_summary", "SUMMARY_REQUIRED")
    ob = Obligation(applicability_decision_id=decision.id, primary_citation_id=pv.id, original_text=pv.text,
                    plain_language_summary=summary,
                    required_actions=[a.strip() for a in body.required_actions if a and a.strip()],
                    frequency=(body.frequency or "").strip() or None,
                    deadline_expression=(body.deadline_expression or "").strip() or None,
                    required_evidence=(body.required_evidence or "").strip() or None,
                    derived_from_ai=False, state=ObligationState.IN_VALIDATION.value)
    db.add(ob)
    db.flush()
    audit(db, user.id, "OBLIGATION_MANUAL_CREATED", "obligation", ob.id, after={"state": ob.state, "derived_from_ai": False})
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "state": ob.state, "derived_from_ai": False})

@router.get("/obligations", response_model=ResponseWrapper[list])
def list_obligations(db: Session = Depends(get_db), user: AppUser = Depends(require("obligation", "R"))):
    names = user_names(db)
    stmt = (select(Obligation, Provision, Document)
            .join(ProvisionVersion, ProvisionVersion.id == Obligation.primary_citation_id)
            .join(Provision, Provision.id == ProvisionVersion.provision_id)
            .join(DocumentVersion, DocumentVersion.id == ProvisionVersion.document_version_id)
            .join(Document, Document.id == DocumentVersion.document_id)
            .order_by(Obligation.created_at.desc()))
    if own_only(user, "obligation", "R"):  # Pemilik Bisnis/Kontrol: R (own) → hanya kewajiban yang ia miliki
        stmt = stmt.where(Obligation.owner_id == user.id)
    rows = db.execute(stmt).all()
    return ResponseWrapper(data=[{
        "id": str(o.id), "state": o.state, "summary": o.plain_language_summary, "deadline": o.deadline_expression,
        "confidence": float(o.confidence) if o.confidence is not None else None, "derived_from_ai": o.derived_from_ai,
        "owner_id": str(o.owner_id) if o.owner_id else None, "validator_id": str(o.validator_id) if o.validator_id else None,
        "owner": names.get(sid(o.owner_id)), "validator": names.get(sid(o.validator_id)),
        "approver": names.get(sid(o.approver_id)), "frequency": o.frequency, "original_text": o.original_text,
        "created_at": iso(o.created_at), "supporting_phrases": o.supporting_phrases or [], "model_id": o.model_id,
        "low_confidence": o.low_confidence, "reopen_reason": o.reopen_reason,
        "legal_question": o.legal_question, **legal_position_view(db, o.legal_position_id, names),        
        "required_actions": o.required_actions or [], "required_evidence": o.required_evidence,
        "ai": _ai_meta(db, o.ai_call_id),
        "citation": {"provision_version_id": str(o.primary_citation_id), "canonical_number": d.canonical_number,
                     "number_label": p.number_label}} for o, p, d in rows])


def _ai_meta(db: Session, call_id):
    if not call_id:
        return None
    log = db.get(AiCallLog, call_id)
    return {"template": f"{log.template_name}/{log.template_version}", "model_id": log.model_id,
            "schema_valid": log.schema_valid, "grounding_passed": log.grounding_passed,
            "confidence": float(log.confidence) if log.confidence is not None else None,
            "created_at": iso(log.created_at)} if log else None


@router.post("/obligations/{ob_id}/reopen", response_model=ResponseWrapper[dict])
def reopen_obligation(ob_id: str, body: ReopenIn, db: Session = Depends(get_db),
                        user: AppUser = Depends(require("obligation", "U", only=[AppRole.COMPLIANCE_OFFICER]))):
    """W8: REVIEW_REQUIRED → IN_VALIDATION. Opsional: arahkan sitasi ke ketentuan yang sama pada versi terbit terbaru."""
    ob = _get(db, Obligation, ob_id)
    if ob.state != ObligationState.REVIEW_REQUIRED.value:
        raise AppError(409, "INVALID_STATE", f"Kewajiban berstatus {ob.state}, bukan REVIEW_REQUIRED")
    reason = (body.reason or "").strip()
    if not reason:
        raise AppError(422, "REASON_REQUIRED", "Alasan wajib diisi")
    before = {"state": ob.state, "primary_citation_id": str(ob.primary_citation_id)}
    if body.new_provision_version_id:
        old_pv, new_pv = _get(db, ProvisionVersion, str(ob.primary_citation_id)), _get(db, ProvisionVersion, body.new_provision_version_id)
        if new_pv.provision_id != old_pv.provision_id:
            raise AppError(422, "CITATION_MISMATCH", "Sitasi baru harus ketentuan (pasal) yang sama pada versi lain")
        if db.get(DocumentVersion, new_pv.document_version_id).state != "PUBLISHED":
            raise AppError(409, "VERSION_NOT_PUBLISHED", "Sitasi baru harus pada versi berstatus PUBLISHED")
        ob.primary_citation_id, ob.original_text = new_pv.id, new_pv.text
    ob.state, ob.reopen_reason, ob.approver_id = ObligationState.IN_VALIDATION.value, reason, None
    audit(db, user.id, "OBLIGATION_REOPENED", "obligation", ob.id, before=before,
          after={"state": ob.state, "reason": reason, "primary_citation_id": str(ob.primary_citation_id)})
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "state": ob.state})


@router.post("/obligations/{ob_id}/validate", response_model=ResponseWrapper[dict])
def validate(ob_id: str, body: ValidateIn, db: Session = Depends(get_db),
             user: AppUser = Depends(require("obligation", "U", only=[AppRole.COMPLIANCE_OFFICER]))):
    # TRD §7.6: IN_VALIDATION → PENDING_APPROVAL diajukan Pejabat Kepatuhan. Peninjau Hukum memakai U lewat legal-answer.   
    ob = _get(db, Obligation, ob_id)
    if ob.state not in (ObligationState.AI_DRAFT.value, ObligationState.IN_VALIDATION.value):
        raise AppError(409, "INVALID_STATE", f"Kewajiban berstatus {ob.state}")
    _get(db, AppUser, body.owner_id)
    if ob.low_confidence and not body.low_confidence_reviewed:
        raise AppError(422, "LOW_CONFIDENCE_REVIEW_REQUIRED",
                       "Draf berkeyakinan rendah: centang konfirmasi bahwa Anda telah meninjau teks pasal secara manual")
    if ob.low_confidence:
        ob.low_confidence_reviewed_by = user.id
    before = {"state": ob.state}
    after_extra = {}
    new_summary = (body.plain_language_summary or "").strip()
    if new_summary and new_summary != (ob.plain_language_summary or "").strip():
        # human override: ringkasan draf AI disunting Pejabat → nilai sebelum & sesudah tercatat di jejak audit
        before["plain_language_summary"] = ob.plain_language_summary
        ob.plain_language_summary = new_summary
        after_extra = {"plain_language_summary": new_summary, "summary_edited_by_human": True}
    ob.owner_id, ob.validator_id, ob.state = body.owner_id, user.id, ObligationState.PENDING_APPROVAL.value
    audit(db, user.id, "OBLIGATION_VALIDATED", "obligation", ob.id, before=before, after={"state": ob.state, **after_extra})
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "state": ob.state})

@router.post("/obligations/{ob_id}/escalate", response_model=ResponseWrapper[dict])
def escalate_obligation(ob_id: str, body: EscalateIn, db: Session = Depends(get_db),
                        user: AppUser = Depends(require("obligation", "U", only=[AppRole.COMPLIANCE_OFFICER]))):
    """W8 (FRD Eksibit 33; TRD AOM.ESCALATED_TO_LEGAL): IN_VALIDATION → PENDING_LEGAL oleh Pejabat Kepatuhan, pertanyaan wajib.
    Draf AI yang belum dibuka lebih dulu dicatat AI_DRAFT → IN_VALIDATION (OBLIGATION_VALIDATION_STARTED)."""
    ob = _get(db, Obligation, ob_id)
    if ob.state not in (ObligationState.AI_DRAFT.value, ObligationState.IN_VALIDATION.value):
        raise AppError(409, "INVALID_STATE", f"Kewajiban berstatus {ob.state}; eskalasi hanya dari validasi")
    question = require_text(body.question, "question")
    if ob.state == ObligationState.AI_DRAFT.value:
        audit(db, user.id, "OBLIGATION_VALIDATION_STARTED", "obligation", ob.id, before={"state": ob.state},
              after={"state": ObligationState.IN_VALIDATION.value})
        ob.state = ObligationState.IN_VALIDATION.value
    before = {"state": ob.state}
    ob.legal_question, ob.legal_position_id, ob.legal_position_version = question, None, None    
    ob.state = ObligationState.PENDING_LEGAL.value
    audit(db, user.id, "OBLIGATION_ESCALATED_TO_LEGAL", "obligation", ob.id, before=before,
          after={"state": ob.state, "question": question})
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "state": ob.state})

@router.post("/obligations/{ob_id}/legal-answer", response_model=ResponseWrapper[dict])
def legal_answer_obligation(ob_id: str, body: LegalAnswerIn, db: Session = Depends(get_db),
                            user: AppUser = Depends(require("obligation", "U", only=[AppRole.LEGAL_REVIEWER]))):
    """W8 (FRD Eksibit 33; TRD AOM.LEGAL_POSITION_RECORDED): PENDING_LEGAL → IN_VALIDATION oleh Peninjau Hukum.
    Guard legal_position_cited: posisi hukum wajib menyitasi ketentuan terbit yang teresolusi (TRD Eksibit 25)."""
    ob = _get(db, Obligation, ob_id)
    if ob.state != ObligationState.PENDING_LEGAL.value:
        raise AppError(409, "INVALID_STATE", f"Kewajiban berstatus {ob.state}, bukan PENDING_LEGAL")
    before = {"state": ob.state}
    lp = record_legal_position(db, ob, "OBLIGATION", body.answer, body.citation_provision_version_ids, user.id)
    ob.state = ObligationState.IN_VALIDATION.value
    audit(db, user.id, "LEGAL_POSITION_RECORDED", "obligation", ob.id, before=before,
          after={"state": ob.state, "legal_position_id": str(lp.id), "legal_position_version": lp.version,
                 "citation_provision_version_ids": body.citation_provision_version_ids})    
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "state": ob.state})

@router.get("/legal-queue", response_model=ResponseWrapper[dict])
def legal_queue(db: Session = Depends(get_db),
                user: AppUser = Depends(require("change_review", "R", only=[AppRole.LEGAL_REVIEWER]))):
    """Antrian Peninjau Hukum: semua eskalasi yang menunggu posisi hukum, dikumpulkan di satu tempat
    (tinjauan perubahan ESCALATED, keputusan keberlakuan PENDING_LEGAL, kewajiban PENDING_LEGAL)."""
    from app.compliance.models import ApplicabilityDecision, ControlEvidenceMap, ObligationRiskMap
    from app.corpus.models import Change, ChangeSet
    docs = {d.id: d.canonical_number for d in db.scalars(select(Document))}
    changes = []
    for c, label, cs in db.execute(select(Change, Provision.number_label, ChangeSet)
                                   .join(Provision, Provision.id == Change.provision_id)
                                   .join(ChangeSet, ChangeSet.id == Change.change_set_id)
                                   .where(Change.review_state == "ESCALATED")).all():
        bv, nv = db.get(DocumentVersion, cs.base_version_id), db.get(DocumentVersion, cs.new_version_id)
        changes.append({"id": str(c.id), "change_set_id": str(cs.id), "document": docs.get(nv.document_id),
                        "versions": f"v{bv.version_number} → v{nv.version_number}", "provision": label,
                        "question": c.legal_question})
    applicability = []
    for d in db.scalars(select(ApplicabilityDecision).where(ApplicabilityDecision.state == "PENDING_LEGAL")):
        dv = db.get(DocumentVersion, d.target_version_id)
        applicability.append({"id": str(d.id), "document": docs.get(dv.document_id),
                              "version_number": dv.version_number, "question": d.legal_question})
    obligations = []
    for o, p, doc in db.execute(select(Obligation, Provision, Document)
                                .join(ProvisionVersion, ProvisionVersion.id == Obligation.primary_citation_id)
                                .join(Provision, Provision.id == ProvisionVersion.provision_id)
                                .join(DocumentVersion, DocumentVersion.id == ProvisionVersion.document_version_id)
                                .join(Document, Document.id == DocumentVersion.document_id)
                                .where(Obligation.state == ObligationState.PENDING_LEGAL.value)).all():
        obligations.append({"id": str(o.id), "summary": o.plain_language_summary,
                            "citation": f"{doc.canonical_number} {p.number_label}", "question": o.legal_question})
    return ResponseWrapper(data={"changes": changes, "applicability": applicability, "obligations": obligations})


@router.post("/obligations/{ob_id}/decision", response_model=ResponseWrapper[dict])
def decide(ob_id: str, body: DecisionIn, db: Session = Depends(get_db),
           user: AppUser = Depends(require("obligation", "A"))):  # persetujuan: Manajer Kepatuhan (titik kendali #3)
    ob = _get(db, Obligation, ob_id)
    if ob.state != ObligationState.PENDING_APPROVAL.value:
        raise AppError(409, "INVALID_STATE", f"Kewajiban berstatus {ob.state}, bukan PENDING_APPROVAL")
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    record_approval(db, object_type="obligation", object_id=ob.id, control_point=ControlPoint.OBLIGATION, maker_id=ob.validator_id,
                    last_editor_id=ob.validator_id, checker_id=user.id, outcome=body.outcome, reason=body.reason,
                    snapshot={"state": ob.state, "summary": ob.plain_language_summary})
    if body.outcome == "APPROVED":
        ob.approver_id, ob.state = user.id, ObligationState.ACTIVE.value
    else:
        ob.state = ObligationState.IN_VALIDATION.value
    audit(db, user.id, f"OBLIGATION_{body.outcome}", "obligation", ob.id, after={"state": ob.state})
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "state": ob.state})

class DraftIn(BaseModel):
    kind: str
    document_number: str

# ---------- risiko, kontrol, bukti, asesmen ----------
class AssessmentIn(BaseModel):
    """W10: kesimpulan desain & operasional. `result`/`notes` diterima demi kompatibilitas klien lama."""
    design_result: Optional[DesignResult] = None
    operating_result: Optional[OperatingResult] = None
    design_rationale: Optional[str] = None
    operating_rationale: Optional[str] = None
    result: Optional[ControlResult] = None
    notes: Optional[str] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    scope: Optional[str] = None
    risk_rating: Optional[Literal["HIGH", "MEDIUM", "LOW"]] = None
    next_review_date: Optional[date] = None


class SignoffIn(BaseModel):
    outcome: str  # APPROVED | REJECTED
    reason: Optional[str] = None


class ControlOwnerIn(BaseModel):
    owner_id: str


def _control_dto(db: Session, c: Control, names: dict, with_assessment: bool = True) -> dict:
    mapped = db.scalars(select(ObligationControlMap.obligation_id).where(ObligationControlMap.control_id == c.id)).all()
    ev = db.execute(select(Evidence.state, func.count()).where(Evidence.control_id == c.id).group_by(Evidence.state)).all()
    ev = {k: v for k, v in ev}
    latest = db.scalars(select(Assessment).where(Assessment.control_id == c.id)
                        .order_by(Assessment.assessed_at.desc()).limit(1)).first()
    risk = db.get(Risk, c.risk_id) if c.risk_id else None
    return {
        "id": str(c.id), "risk_id": sid(c.risk_id), "risk_title": risk.title if risk else None, "title": c.title,
        "owner_id": sid(c.owner_id), "owner": names.get(sid(c.owner_id)),
        "obligation_id": str(mapped[0]) if mapped else None, "obligation_ids": [str(m) for m in mapped],
        "evidence_count": int(sum(ev.values())), "evidence_accepted": int(ev.get("ACCEPTED", 0)),
        "evidence_pending": int(ev.get("SUBMITTED", 0)),
        # kesimpulan asesmen hanya untuk peran yang punya R pada "Kesimpulan/pengesahan asesmen" (CO, LR, CM, IA, EX)
        "latest_assessment": (latest.operating_result or latest.result if latest else None) if with_assessment else None,
        "latest_assessment_state": (latest.state if latest else None) if with_assessment else None,
        "latest_assessment_id": (sid(latest.id) if latest else None) if with_assessment else None,
        "source_changed": bool(c.source_changed),
    }


def _assessment_dto(a: Assessment, names: dict, control: Optional[Control] = None) -> dict:
    return {"id": str(a.id), "control_id": str(a.control_id), "control": control.title if control else None,
            "state": a.state, "result": a.result, "design_result": a.design_result,
            "operating_result": a.operating_result, "design_rationale": a.design_rationale,
            "operating_rationale": a.operating_rationale, "notes": a.notes,
            "assessed_by": names.get(sid(a.assessed_by)), "assessed_by_id": sid(a.assessed_by),
            "assessed_at": iso(a.assessed_at), "submitted_by": names.get(sid(a.submitted_by)),
            "submitted_at": iso(a.submitted_at), "signed_off_by": names.get(sid(a.signed_off_by)),
            "signed_off_at": iso(a.signed_off_at), "return_reason": a.return_reason,
            "period_start": iso(a.period_start), "period_end": iso(a.period_end), "scope": a.scope,
            "risk_rating": a.risk_rating, "next_review_date": iso(a.next_review_date)}

@router.get("/risks", response_model=ResponseWrapper[list])
def list_risks(db: Session = Depends(get_db), _: AppUser = Depends(require("risk", "R"))):
    rows = db.execute(select(Risk, Obligation).join(Obligation, Obligation.id == Risk.obligation_id)
                      .order_by(Risk.id.desc())).all()
    return ResponseWrapper(data=[{
        "id": str(r.id), "obligation_id": str(r.obligation_id), "title": r.title,
        "severity": r.severity, "obligation_summary": o.plain_language_summary,
    } for r, o in rows])

@router.post("/draft", response_model=ResponseWrapper[dict])
def draft(body: DraftIn, db: Session = Depends(get_db), user: AppUser = Depends(require("copilot_query", "X"))):
    return ResponseWrapper(data=make_draft(db, body.kind, body.document_number.strip(), user))

@router.get("/controls", response_model=ResponseWrapper[list])
def list_controls(db: Session = Depends(get_db), user: AppUser = Depends(require("control_library", "R"))):
    names = user_names(db)
    stmt = select(Control).order_by(Control.title)
    if own_only(user, "control_library", "R"):  # Pemilik Bisnis/Kontrol: R (own) → hanya kontrol yang ia miliki
        stmt = stmt.where(Control.owner_id == user.id)
    wa = allows(user, "assessment_conclusion", "R")
    return ResponseWrapper(data=[_control_dto(db, c, names, wa) for c in db.scalars(stmt)])


@router.get("/controls/{control_id}", response_model=ResponseWrapper[dict])
def control_detail(control_id: str, db: Session = Depends(get_db), user: AppUser = Depends(require("control_library", "R"))):
    from app.compliance.findings import _evidence_dto

    c = _get(db, Control, control_id)
    ensure_owner(user, "control_library", "R", c.owner_id, "kontrol ini")  # R (own) untuk Pemilik Bisnis/Kontrol
    names = user_names(db)
    wa = allows(user, "assessment_conclusion", "R")
    data = _control_dto(db, c, names, wa)
    # daftar bukti & asesmen hanya untuk peran yang memang berhak membacanya (Akses bukti / Kesimpulan asesmen)
    can_evidence = allows(user, "evidence_access", "R") or allows(user, "evidence_upload", "R")
    data["evidence"] = [_evidence_dto(e, names) for e in
                        db.scalars(select(Evidence).where(Evidence.control_id == c.id).order_by(Evidence.uploaded_at.desc()))
                        ] if can_evidence else []
    data["assessments"] = [_assessment_dto(a, names, c) for a in
                           db.scalars(select(Assessment).where(Assessment.control_id == c.id)
                                      .order_by(Assessment.assessed_at.desc()))] if wa else []
    data["self_assessments"] = [{"design_answer": s.design_answer, "operating_answer": s.operating_answer,
                                 "comment": s.comment, "submitted_by": names.get(sid(s.submitted_by)),
                                 "submitted_at": iso(s.submitted_at)} for s in
                                db.scalars(select(ControlSelfAssessment).where(ControlSelfAssessment.control_id == c.id)
                                           .order_by(ControlSelfAssessment.submitted_at.desc()).limit(5))
                                ] if allows(user, "self_assessment", "R") else []
    return ResponseWrapper(data=data)


@router.post("/risks", response_model=ResponseWrapper[dict])
def create_risk(body: RiskIn, db: Session = Depends(get_db), user: AppUser = Depends(require("risk", "C"))):
    ob = _get(db, Obligation, body.obligation_id)
    if ob.state in (ObligationState.AI_DRAFT.value, ObligationState.IN_VALIDATION.value, ObligationState.PENDING_LEGAL.value):        
        raise AppError(409, "AI_DRAFT_BLOCKED", "Risiko tidak dapat ditautkan ke kewajiban yang belum divalidasi")
    if body.severity not in {s.value for s in Severity}:
        raise AppError(422, "BAD_SEVERITY", "severity harus CRITICAL, HIGH, MEDIUM, atau LOW")
    r = Risk(**body.model_dump())
    db.add(r)
    db.flush()
    audit(db, user.id, "RISK_CREATED", "risk", r.id, after={"title": r.title, "severity": r.severity})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id)})


@router.post("/controls", response_model=ResponseWrapper[dict])
def create_control(body: ControlIn, db: Session = Depends(get_db),
                   user: AppUser = Depends(require("control_library", "C"))):
    if body.owner_id:
        _get(db, AppUser, body.owner_id)
    if body.risk_id:
        _get(db, Risk, body.risk_id)
    c = Control(title=body.title, risk_id=body.risk_id or None, owner_id=body.owner_id or None)
    db.add(c)
    db.flush()
    audit(db, user.id, "CONTROL_CREATED", "control", c.id, after={"title": c.title, "owner_id": sid(c.owner_id)})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id)})


@router.post("/controls/{control_id}/owner", response_model=ResponseWrapper[dict])
def set_control_owner(control_id: str, body: ControlOwnerIn, db: Session = Depends(get_db),
                      user: AppUser = Depends(require("control_owner", "U"))):  # Penetapan Control Owner: Pejabat Kepatuhan
    c = _get(db, Control, control_id)
    _get(db, AppUser, body.owner_id)
    before = {"owner_id": sid(c.owner_id)}
    c.owner_id = body.owner_id
    audit(db, user.id, "CONTROL_OWNER_ASSIGNED", "control", c.id, before=before, after={"owner_id": body.owner_id})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "owner_id": body.owner_id})


@router.post("/obligations/{ob_id}/controls/{control_id}", response_model=ResponseWrapper[dict])
def map_control(ob_id: str, control_id: str, db: Session = Depends(get_db),
                user: AppUser = Depends(require("control_library", "U"))):
    ob, ctl = _get(db, Obligation, ob_id), _get(db, Control, control_id)
    if ob.state in (ObligationState.AI_DRAFT.value, ObligationState.IN_VALIDATION.value, ObligationState.PENDING_LEGAL.value):        
        raise AppError(409, "AI_DRAFT_BLOCKED", "Kewajiban belum divalidasi manusia; pemetaan kontrol diblokir")
    if db.get(ObligationControlMap, (ob.id, ctl.id)):
        raise AppError(409, "MAPPING_EXISTS", "Kontrol sudah dipetakan ke kewajiban ini")
    db.add(ObligationControlMap(obligation_id=ob.id, control_id=ctl.id))
    try:
        db.flush()
    except DBAPIError as e:
        db.rollback()
        raise AppError(409, "MAPPING_REJECTED", str(e.orig).splitlines()[0])
    audit(db, user.id, "CONTROL_MAPPED", "obligation", ob.id, after={"control_id": str(ctl.id)})
    db.commit()
    return ResponseWrapper(data={"obligation_id": str(ob.id), "control_id": str(ctl.id)})

@router.post("/obligations/{ob_id}/risks/{risk_id}", response_model=ResponseWrapper[dict])
def link_risk(ob_id: str, risk_id: str, db: Session = Depends(get_db), user: AppUser = Depends(require("risk", "U"))):
    ob, risk = _get(db, Obligation, ob_id), _get(db, Risk, risk_id)
    db.merge(ObligationRiskMap(obligation_id=ob.id, risk_id=risk.id))
    audit(db, user.id, "RISK_LINKED", "obligation", ob.id, after={"risk_id": str(risk.id)})
    db.commit()
    return ResponseWrapper(data={"obligation_id": str(ob.id), "risk_id": str(risk.id)})


@router.post("/controls/{control_id}/evidence/{evidence_id}/link", response_model=ResponseWrapper[dict])
def link_evidence(control_id: str, evidence_id: str, db: Session = Depends(get_db),
                  user: AppUser = Depends(require("control_library", "U"))):
    ctl, ev = _get(db, Control, control_id), _get(db, Evidence, evidence_id)
    db.merge(ControlEvidenceMap(control_id=ctl.id, evidence_id=ev.id))
    audit(db, user.id, "EVIDENCE_LINKED", "control", ctl.id, after={"evidence_id": str(ev.id)})
    db.commit()
    return ResponseWrapper(data={"control_id": str(ctl.id), "evidence_id": str(ev.id)})

@router.post("/controls/{control_id}/evidence", response_model=ResponseWrapper[dict])
async def upload_evidence(control_id: str, bg: BackgroundTasks,
                          file: UploadFile = File(...), description: str = Form(""),
                          db: Session = Depends(get_db),
                          user: AppUser = Depends(require("evidence_upload", "C"))):  # Unggah bukti: Pejabat; Pemilik (own)
    from app.compliance.findings import store_evidence

    ctl = _get(db, Control, control_id)
    ensure_owner(user, "evidence_upload", "C", ctl.owner_id, "kontrol ini")  # R-05: Pemilik hanya untuk kontrol miliknya
    ev = await store_evidence(db, file, user, description=description, control_id=ctl.id)
    db.commit()
    return ResponseWrapper(data={"id": str(ev.id), "sha256": ev.sha256, "state": ev.state})


@router.get("/assessments", response_model=ResponseWrapper[list])
def list_assessments(state: Optional[str] = None, db: Session = Depends(get_db),
                     _: AppUser = Depends(require("assessment_conclusion", "R"))):
    names = user_names(db)
    stmt = select(Assessment, Control).join(Control, Control.id == Assessment.control_id).order_by(Assessment.assessed_at.desc())
    if state:
        stmt = stmt.where(Assessment.state == state)
    return ResponseWrapper(data=[_assessment_dto(a, names, c) for a, c in db.execute(stmt).all()])


@router.post("/controls/{control_id}/assessments", response_model=ResponseWrapper[dict])
def assess(control_id: str, body: AssessmentIn, db: Session = Depends(get_db),
           user: AppUser = Depends(require("assessment_conclusion", "C"))):
    ctl = _get(db, Control, control_id)
    design = body.design_result.value if body.design_result else (body.result.value if body.result else None)
    operating = body.operating_result.value if body.operating_result else (body.result.value if body.result else None)
    if not design or not operating:
        raise AppError(422, "CONCLUSION_REQUIRED", "Kesimpulan desain dan operasional wajib diisi")
    d_rat = (body.design_rationale or body.notes or "").strip()
    o_rat = (body.operating_rationale or body.notes or "").strip()
    if body.design_result and not d_rat:
        raise AppError(422, "RATIONALE_REQUIRED", "Rasional efektivitas desain wajib diisi")
    if body.operating_result and not o_rat:
        raise AppError(422, "RATIONALE_REQUIRED", "Rasional efektivitas operasional wajib diisi")
    if design == "INEFFECTIVE" and operating == "EFFECTIVE":
        raise AppError(422, "INCONSISTENT_CONCLUSION",
                       "Efektivitas operasional tidak boleh EFFECTIVE bila desain INEFFECTIVE")
    linked = select(ControlEvidenceMap.evidence_id).where(ControlEvidenceMap.control_id == ctl.id)
    if not db.scalar(select(Evidence.id).where((Evidence.control_id == ctl.id) | Evidence.id.in_(linked),
                                               Evidence.state == EvidenceState.ACCEPTED.value).limit(1)):
        has_any = db.scalar(select(Evidence.id).where(Evidence.control_id == ctl.id).limit(1))
        raise AppError(409, "EVIDENCE_REQUIRED",
                       "Asesmen memerlukan minimal satu bukti yang sudah DITERIMA" if has_any
                       else "Asesmen memerlukan minimal satu bukti")
    if body.period_start and body.period_end and body.period_end < body.period_start:
        raise AppError(422, "INVALID_PERIOD", "Akhir periode asesmen mendahului awalnya")
    a = Assessment(period_start=body.period_start, period_end=body.period_end, scope=body.scope,
                   risk_rating=body.risk_rating, next_review_date=body.next_review_date, control_id=ctl.id, result=operating if operating in {r.value for r in ControlResult} else design,
                   notes=body.notes, design_result=design, operating_result=operating,
                   design_rationale=d_rat or "-", operating_rationale=o_rat or "-",
                   state=AssessmentState.CONCLUDED.value, assessed_by=user.id)
    db.add(a)
    db.flush()
    audit(db, user.id, "CONTROL_ASSESSED", "assessment", a.id,
          after={"design_result": design, "operating_result": operating, "state": a.state})
    finding_id = None
    # FR-EVR-004 AC3: kesimpulan INEFFECTIVE/PARTIALLY_EFFECTIVE → tepat satu temuan otomatis tertaut ke asesmen
    weak = {"INEFFECTIVE", "PARTIALLY_EFFECTIVE"}
    if design in weak or operating in weak:
        ob_id = db.scalar(select(ObligationControlMap.obligation_id).where(ObligationControlMap.control_id == ctl.id).limit(1))
        if ob_id:
            sev = "HIGH" if "INEFFECTIVE" in (design, operating) else "MEDIUM"
            f = Finding(obligation_id=ob_id, control_id=ctl.id, assessment_id=a.id, kind="CONTROL_DEFICIENCY",
                        source_type=FindingSource.ASSESSMENT.value, severity=sev,
                        title=f"Kontrol '{ctl.title}' {operating if operating in weak else design}",
                        description=f"Asesmen: desain {design}, operasional {operating}. {o_rat or d_rat}".strip(),
                        owner_id=ctl.owner_id, raised_by=user.id,
                        target_closure_date=date.today() + timedelta(days=window_days(db, sev)))
            db.add(f)
            db.flush()
            finding_id = str(f.id)
            audit(db, user.id, "FINDING_AUTO_RAISED", "finding", f.id, after={"assessment_id": str(a.id), "severity": sev})
    db.commit()
    return ResponseWrapper(data={"id": str(a.id), "result": a.result, "state": a.state, "finding_id": finding_id})


@router.post("/assessments/{aid}/submit", response_model=ResponseWrapper[dict])
def submit_assessment(aid: str, db: Session = Depends(get_db),
                      user: AppUser = Depends(require("assessment_conclusion", "U"))):
    a = _get(db, Assessment, aid)
    if a.state != AssessmentState.CONCLUDED.value:
        raise AppError(409, "INVALID_STATE", f"Asesmen berstatus {a.state}, bukan CONCLUDED")
    a.state, a.submitted_by, a.submitted_at = AssessmentState.PENDING_SIGNOFF.value, user.id, now()
    audit(db, user.id, "ASSESSMENT_SUBMITTED", "assessment", a.id, before={"state": "CONCLUDED"}, after={"state": a.state})
    db.commit()
    return ResponseWrapper(data={"id": str(a.id), "state": a.state})


@router.post("/assessments/{aid}/signoff", response_model=ResponseWrapper[dict])
def signoff_assessment(aid: str, body: SignoffIn, db: Session = Depends(get_db),
                       user: AppUser = Depends(require("assessment_conclusion", "A"))):
    """Titik kendali #4: pemberi sign-off ≠ asesor dan ≠ pengaju."""
    a = _get(db, Assessment, aid)
    if a.state != AssessmentState.PENDING_SIGNOFF.value:
        raise AppError(409, "INVALID_STATE", f"Asesmen berstatus {a.state}, bukan PENDING_SIGNOFF")
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED" and not (body.reason or "").strip():
        raise AppError(422, "REASON_REQUIRED", "Pengembalian asesmen wajib disertai alasan")
    record_approval(db, object_type="assessment", object_id=a.id, control_point=ControlPoint.ASSESSMENT_SIGNOFF,
                    maker_id=a.assessed_by, last_editor_id=a.submitted_by or a.assessed_by, checker_id=user.id,
                    outcome=body.outcome, reason=body.reason,
                    snapshot={"design_result": a.design_result, "operating_result": a.operating_result})
    if body.outcome == "APPROVED":
        a.state, a.signed_off_by, a.signed_off_at = AssessmentState.SIGNED_OFF.value, user.id, now()
        ctl = db.get(Control, a.control_id)
        if ctl.source_changed:  # asesmen baru bersign-off atas sumber terbaru menghapus penanda SOURCE_CHANGED
            ctl.source_changed = False
    else:
        a.state, a.return_reason = AssessmentState.CONCLUDED.value, body.reason
    audit(db, user.id, f"ASSESSMENT_{'SIGNED_OFF' if body.outcome == 'APPROVED' else 'RETURNED'}", "assessment", a.id,
          before={"state": "PENDING_SIGNOFF"}, after={"state": a.state, "reason": body.reason})
    db.commit()
    return ResponseWrapper(data={"id": str(a.id), "state": a.state})