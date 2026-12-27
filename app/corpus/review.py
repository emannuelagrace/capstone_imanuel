"""W4 relasi & silsilah, W5 reviu perubahan (titik kendali #1), W6 taksonomi.

W5: DETECTED → IN_REVIEW → VALIDATED → MATERIAL_CONFIRMED (Manajer, ≠ validator) | REJECTED | ESCALATED.
Hanya MATERIAL_CONFIRMED yang memicu evaluasi ulang hilir; sistem menandai, tidak menyunting.
"""
import uuid
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, require_text, sid, user_names, require_citations
from app.compliance.legal_position import legal_position_view, record_legal_position
from app.compliance.models import ApplicabilityDecision, Control, Obligation, ObligationControlMap
from app.corpus.models import (Change, ChangeSet, Document, DocumentVersion, Provision, ProvisionVersion, Relationship,
                               TaxonomyLabel, TaxonomyRule)
from app.platform.events import acknowledge_impact, publish
from app.platform.governance import audit, enforce_maker_checker, record_approval, submit_for_approval
from app.platform.models import AppUser
from app.corpus.services import compute_amendment_changes, derive_status
from app.platform.permissions import require
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AppRole, ControlPoint

router = APIRouter(prefix="/api/v1/corpus", tags=["corpus-review"])
R = AppRole
# Otorisasi = matriks RBAC (app/shared/rbac_matrix.py). Nama di bawah hanya pintasan agar baris endpoint tetap pendek.
CHANGE_READ = require("change_review", "R")              # RA, CO, LR, CM, IA   (Pemilik Kontrol, Eksekutif, Admin: tanpa akses)
# validasi/eskalasi = aksi U pada Tinjauan Change; dipersempit ke Analis & Pejabat (maker). Peninjau Hukum memakai U lewat legal-answer.
CHANGE_MAKER = require("change_review", "U", only=[R.REGULATORY_ANALYST, R.COMPLIANCE_OFFICER])
CHANGE_LEGAL = require("change_review", "U", only=[R.LEGAL_REVIEWER])
CHANGE_APPROVE = require("change_review", "A")           # Manajer Kepatuhan (titik kendali #1)
REL_READ = require("relationship", "R")
REL_CREATE = require("relationship", "C")
# Relasi (arahan mentor): Analis menyunting & mengajukan ulang; Peninjau Hukum hanya memberi catatan / minta revisi.
REL_UPDATE = require("relationship", "U", only=[R.REGULATORY_ANALYST])
REL_LEGAL = require("relationship", "R", only=[R.LEGAL_REVIEWER])
REL_DELETE = require("relationship", "D")
STATUS_APPROVE = require("doc_status", "A")              # konfirmasi relasi = mengubah status dokumen → persetujuan Manajer
TAX_READ = require("taxonomy", "R")
TAX_WRITE = require("taxonomy", "C")                     # RA, CO, Admin
TAX_UPDATE = require("taxonomy", "U")
TAX_DELETE = require("taxonomy", "D")                    # hapus lunak label: hanya Administrator Sistem

SEMANTIC_TYPES = {"DEFINITION_CHANGED", "OBLIGATION_ADDED", "OBLIGATION_REMOVED", "OBLIGATION_MODIFIED",
                  "DEADLINE_CHANGED", "THRESHOLD_CHANGED", "SCOPE_CHANGED", "SANCTION_CHANGED",
                  "EFFECTIVE_DATE_CHANGED", "EDITORIAL_ONLY"}
REVIEWABLE = {"PENDING_EFFECTIVE", "VALIDATED", "ACTIVE"}

# W6: saran label berbasis aturan (kata kunci judul → label). Label bebas tidak diperkenankan (E6.1).
THEME_RULES = {"teknologi informasi": "Risiko TI dan siber", "siber": "Risiko TI dan siber",
               "pencucian uang": "AML/CFT", "terorisme": "AML/CFT", "konsumen": "Perlindungan konsumen",
               "pembayaran": "Sistem pembayaran", "tata kelola": "Tata kelola", "manajemen risiko": "Manajemen risiko",
               "laporan": "Pelaporan dan pengungkapan", "pelaporan": "Pelaporan dan pengungkapan",
               "data pribadi": "Pelindungan data pribadi", "keberlanjutan": "Tata kelola",
               "inovasi": "Fintech dan inovasi digital", "outsourcing": "Manajemen risiko", "alih daya": "Manajemen risiko"}
POPULATION_RULES = {"bank umum": "Bank umum", "bpr": "BPR/BPRS", "penyelenggara jasa pembayaran": "Penyedia jasa pembayaran",
                    "jasa pembayaran": "Penyedia jasa pembayaran", "lembaga jasa keuangan": "Lembaga jasa keuangan (umum)",
                    "pinjam meminjam": "Penyelenggara LPBBTI", "perusahaan pembiayaan": "Perusahaan pembiayaan"}
ALLOWED_LABELS = {"THEME": set(THEME_RULES.values()), "POPULATION": set(POPULATION_RULES.values()),
                  "OBLIGATION_CHARACTER": {"Pelaporan", "Notifikasi", "Tata kelola", "Pengendalian operasional", "Larangan",
                                           "Penatausahaan dokumen", "Pengungkapan", "Perizinan"},
                  "MATERIALITY": {"Tinggi", "Sedang", "Rendah"}}

# ---- Aturan klasifikasi yang dikelola Administrator Sistem (PDF hal. 7: "Mengelola taxonomy dan rule") ----
RULE_DIMENSIONS = ("THEME", "POPULATION")
_DEFAULT_RULES = {"THEME": THEME_RULES, "POPULATION": POPULATION_RULES}
RULE_ADMIN = AppRole.SYSTEM_ADMINISTRATOR.value


def ensure_default_rules(db: Session) -> None:
    """Isi tabel aturan dari konstanta bawaan bila masih kosong (idempoten, aman untuk akses bersamaan)."""
    if db.scalar(select(func.count()).select_from(TaxonomyRule)):
        return
    rows = [{"dimension": d, "keyword": k, "value": v, "is_active": True}
            for d, rules in _DEFAULT_RULES.items() for k, v in rules.items()]
    db.execute(pg_insert(TaxonomyRule).values(rows).on_conflict_do_nothing(index_elements=["dimension", "keyword"]))
    db.flush()


def active_rules(db: Session, dim: str) -> dict[str, str]:
    ensure_default_rules(db)
    return {r.keyword: r.value for r in db.scalars(select(TaxonomyRule).where(
        TaxonomyRule.dimension == dim, TaxonomyRule.is_active.is_(True)))}


def allowed_values(db: Session, dim: str) -> set[str]:
    return set(active_rules(db, dim).values()) if dim in RULE_DIMENSIONS else set(ALLOWED_LABELS.get(dim, set()))


class ValidateChangeIn(BaseModel):
    material: bool
    semantic_type: Optional[str] = None
    reason: str


class QuestionIn(BaseModel):
    question: str


class AnswerIn(BaseModel):
    answer: str
    citation_provision_version_ids: list[str] = []  # wajib ≥ 1 (FRD Eksibit 26); divalidasi require_citations


class DecisionIn(BaseModel):
    outcome: str  # APPROVED | REJECTED
    reason: Optional[str] = None


class RelationshipIn(BaseModel):
    source_document_id: str
    target_document_id: str
    relation_type: str
    citing_provision_version_id: Optional[str] = None
    note: Optional[str] = None
    affected_provision_version_ids: list[str] = []  # FR-RKM-009 krit. 4: pasal target yang dicabut (PARTIALLY_REVOKES)


class LabelIn(BaseModel):
    dimension: str
    value: str


class ReasonIn(BaseModel):
    reason: str


# ---------- W5 ----------
def _change_dto(db: Session, c: Change, label: str, names: dict) -> dict:
    return {"id": str(c.id), "provision": label, "change_type": c.change_type, "similarity": float(c.similarity or 0),
            "is_material": c.is_material, "diff_html": c.diff_html, "review_state": c.review_state,
            "semantic_type": c.semantic_type, "analyst_material": c.analyst_material, "review_reason": c.review_reason,
            "legal_question": c.legal_question, **legal_position_view(db, c.legal_position_id, names),
            "validated_by": names.get(sid(c.validated_by)), "validated_by_id": sid(c.validated_by),
            "validated_at": iso(c.validated_at), "confirmed_by": names.get(sid(c.confirmed_by)),
            "confirmed_at": iso(c.confirmed_at), "return_reason": c.return_reason, "impact": c.impact or {},
            "ai_summary": c.ai_summary, "ai_impact": c.ai_impact, "instruction": c.instruction,
            "claimed_by": names.get(sid(c.claimed_by)), "claimed_by_id": sid(c.claimed_by), "claimed_at": iso(c.claimed_at)}


def _coverage(db: Session, cs: ChangeSet, changed: int) -> dict:
    """BR-RCI-002-2: setiap pasal di kedua versi diperhitungkan (berubah/tidak berubah/ditambah/dihapus).
    Change set tanpa perubahan berstatus NO_CHANGE (FR-RCI-001 a); lintas dokumen berstatus CROSS_DOCUMENT."""
    if cs.is_cross_document:
        bv = db.get(DocumentVersion, cs.base_version_id)
        target = db.get(Document, bv.document_id)
        return {"status": "CROSS_DOCUMENT", "trigger_type": cs.trigger_type, "is_cross_document": True,
                "amended_document": target.canonical_number, "amended_version": bv.version_number,
                "provisions_base": 0, "provisions_new": 0, "provisions_total": 0, "unchanged": 0, "flags": cs.flags or []}
    def pids(vid):
        return set(db.scalars(select(ProvisionVersion.provision_id).where(ProvisionVersion.document_version_id == vid)))
    base, new = pids(cs.base_version_id), pids(cs.new_version_id)
    union = len(base | new)
        # pasal yang tersentuh perubahan; PROVISION_RENUMBERED menyentuh dua nomor (lama & baru) sekaligus
    pv_ids = [x for row in db.execute(select(Change.base_pv_id, Change.new_pv_id).where(Change.change_set_id == cs.id)) for x in row if x]
    touched = len(set(db.scalars(select(ProvisionVersion.provision_id).where(ProvisionVersion.id.in_(pv_ids))))) if pv_ids else changed
    return {"provisions_base": len(base), "provisions_new": len(new), "provisions_total": union,
            "unchanged": union - touched, "status": "NO_CHANGE" if changed == 0 else "OPEN",
            "trigger_type": cs.trigger_type, "is_cross_document": False, "flags": cs.flags or []}

@router.get("/changesets", response_model=ResponseWrapper[list])
def list_changesets(db: Session = Depends(get_db), _: AppUser = Depends(CHANGE_READ)):
    out = []
    for cs in db.scalars(select(ChangeSet).order_by(ChangeSet.created_at.desc())):
        bv, nv = db.get(DocumentVersion, cs.base_version_id), db.get(DocumentVersion, cs.new_version_id)
        doc = db.get(Document, nv.document_id)
        states = dict(db.execute(select(Change.review_state, func.count()).where(Change.change_set_id == cs.id)
                                 .group_by(Change.review_state)).all())
        out.append({"id": str(cs.id), "document": doc.canonical_number, "title": doc.title_id,
                    "base_version": bv.version_number, "new_version": nv.version_number,
                    "created_at": iso(cs.created_at), "states": states, "total": sum(states.values()),
                    **_coverage(db, cs, sum(states.values())),
                    "material_detected": db.scalar(select(func.count()).where(Change.change_set_id == cs.id,
                                                                              Change.is_material.is_(True))) or 0})
    return ResponseWrapper(data=out)


@router.get("/changesets/{cs_id}", response_model=ResponseWrapper[dict])
def get_changeset(cs_id: str, db: Session = Depends(get_db), _: AppUser = Depends(CHANGE_READ)):
    cs = get_or_404(db, ChangeSet, cs_id)
    names = user_names(db)
    nv = db.get(DocumentVersion, cs.new_version_id)
    doc = db.get(Document, nv.document_id)
    rows = db.execute(select(Change, Provision.number_label).join(Provision, Provision.id == Change.provision_id)
                      .where(Change.change_set_id == cs.id)).all()
    changes = sorted([_change_dto(db, c, lbl, names) for c, lbl in rows], key=lambda x: x["provision"])
    return ResponseWrapper(data={"id": str(cs.id), "document": doc.canonical_number, "title": doc.title_id,
                                 "base_version": db.get(DocumentVersion, cs.base_version_id).version_number,
                                 "new_version": nv.version_number, "changes": changes,
                                 **_coverage(db, cs, len(changes))})


@router.post("/changes/{cid}/claim", response_model=ResponseWrapper[dict])
def claim_change(cid: str, release: bool = False, db: Session = Depends(get_db), user: AppUser = Depends(CHANGE_MAKER)):
    """Ambil (atau lepaskan) satu perubahan dari antrean supaya tidak dikerjakan dua orang."""
    c = _change(db, cid, {"DETECTED", "IN_REVIEW"})
    if c.claimed_by and str(c.claimed_by) != str(user.id):
        raise AppError(409, "ALREADY_CLAIMED", f"Perubahan ini sedang dikerjakan {user_names(db).get(sid(c.claimed_by))}")
    c.claimed_by, c.claimed_at = (None, None) if release else (user.id, now())
    if not release:
        c.review_state = "IN_REVIEW"
    audit(db, user.id, "CHANGE_RELEASED" if release else "CHANGE_CLAIMED", "change", c.id, after={"review_state": c.review_state})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "claimed_by": None if release else user.username})


class EditorialIn(BaseModel):
    change_ids: list[str]
    justification: str


@router.post("/changesets/{cs_id}/mark-editorial", response_model=ResponseWrapper[dict])
def mark_editorial(cs_id: str, body: EditorialIn, db: Session = Depends(get_db), user: AppUser = Depends(CHANGE_MAKER)):
    """E5.2: tandai beberapa perubahan sekaligus sebagai EDITORIAL_ONLY dengan satu justifikasi yang tercatat."""
    cs, why = get_or_404(db, ChangeSet, cs_id), require_text(body.justification, "justification")
    n = 0
    for cid in body.change_ids:
        c = _change(db, cid, {"DETECTED", "IN_REVIEW"})
        if c.change_set_id != cs.id:
            raise AppError(422, "NOT_IN_CHANGESET", "Perubahan bukan bagian dari change set ini")
        c.semantic_type, c.analyst_material, c.review_reason, c.review_state = "EDITORIAL_ONLY", False, why, "REJECTED"
        c.validated_by, c.validated_at = user.id, now()
        audit(db, user.id, "CHANGE_REJECTED_NOT_MATERIAL", "change", c.id, after={"semantic_type": "EDITORIAL_ONLY", "reason": why, "bulk": True})
        n += 1
    db.commit()
    return ResponseWrapper(data={"marked": n})


class AckIn(BaseModel):
    note: str


@router.post("/changes/{cid}/acknowledge-impact", response_model=ResponseWrapper[dict])
def acknowledge(cid: str, body: AckIn, db: Session = Depends(get_db),
                user: AppUser = Depends(require("change_review", "U", only=[R.COMPLIANCE_OFFICER]))):
    """Group B menutup lingkar propagasi: dampak perubahan material sudah dipahami (event IMPACT_ACKNOWLEDGED)."""
    c, note = _change(db, cid, {"MATERIAL_CONFIRMED"}), require_text(body.note, "note")
    if (c.impact or {}).get("acknowledged_by"):
        raise AppError(409, "ALREADY_ACKNOWLEDGED", "Dampak perubahan ini sudah dikonfirmasi")
    c.impact = {**(c.impact or {}), "acknowledged_by": user.username, "acknowledged_at": now().isoformat(), "acknowledged_note": note}
    acknowledge_impact(db, c.id, user, note)
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "impact": c.impact})


def _change(db: Session, cid: str, allowed: set[str]) -> Change:
    c = get_or_404(db, Change, cid)
    if c.review_state not in allowed:
        raise AppError(409, "INVALID_STATE", f"Perubahan berstatus {c.review_state}")
    return c


@router.post("/changes/{cid}/validate", response_model=ResponseWrapper[dict])
def validate_change(cid: str, body: ValidateChangeIn, db: Session = Depends(get_db), user: AppUser = Depends(CHANGE_MAKER)):
    c = _change(db, cid, {"DETECTED", "IN_REVIEW"})
    reason = require_text(body.reason, "reason")
    if body.semantic_type and body.semantic_type not in SEMANTIC_TYPES:
        raise AppError(422, "BAD_SEMANTIC_TYPE", f"semantic_type harus salah satu: {', '.join(sorted(SEMANTIC_TYPES))}")
    before = {"review_state": c.review_state}
    c.analyst_material, c.semantic_type, c.review_reason = body.material, body.semantic_type, reason
    c.validated_by, c.validated_at, c.return_reason = user.id, now(), None
    c.review_state = "VALIDATED" if body.material else "REJECTED"
    audit(db, user.id, "CHANGE_VALIDATED" if body.material else "CHANGE_REJECTED_NOT_MATERIAL", "change", c.id,
          before=before, after={"review_state": c.review_state, "material": body.material,
                                "semantic_type": body.semantic_type, "reason": reason,
                                "deterministic_is_material": c.is_material})
    if body.material:
        submit_for_approval(db, "change", c.id, "change_review", [user.id], user.id, "Materialitas perubahan peraturan", "perubahan")
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "review_state": c.review_state})


@router.post("/changes/{cid}/escalate", response_model=ResponseWrapper[dict])
def escalate_change(cid: str, body: QuestionIn, db: Session = Depends(get_db), user: AppUser = Depends(CHANGE_MAKER)):
    c = _change(db, cid, {"DETECTED", "IN_REVIEW"})
    c.legal_question, c.review_state = require_text(body.question, "question"), "ESCALATED"
    audit(db, user.id, "CHANGE_ESCALATED_TO_LEGAL", "change", c.id, after={"question": c.legal_question})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "review_state": c.review_state})


@router.post("/changes/{cid}/legal-answer", response_model=ResponseWrapper[dict])
def answer_change(cid: str, body: AnswerIn, db: Session = Depends(get_db), user: AppUser = Depends(CHANGE_LEGAL)):
    c = _change(db, cid, {"ESCALATED"})
    lp = record_legal_position(db, c, "CHANGE", body.answer, body.citation_provision_version_ids, user.id)
    c.review_state = "IN_REVIEW"
    audit(db, user.id, "LEGAL_POSITION_RECORDED", "change", c.id,
          after={"legal_position_id": str(lp.id), "legal_position_version": lp.version,
                 "citation_provision_version_ids": body.citation_provision_version_ids})    
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "review_state": c.review_state})


def propagate_material_change(db: Session, c: Change, actor_id) -> dict:
    """EKSIBIT 27: tandai objek hilir untuk ditinjau; tidak ada yang disunting. Permukaan dampak dicatat."""
    impact = {"obligations": [], "applicability_decisions": [], "controls": [], "note": None}
    if c.base_pv_id:
        obs = db.scalars(select(Obligation).where(Obligation.primary_citation_id == c.base_pv_id,
                                                  Obligation.state.in_(REVIEWABLE))).all()
        for ob in obs:
            audit(db, actor_id, "OBLIGATION_REVIEW_REQUIRED", "obligation", ob.id,
                  before={"state": ob.state}, after={"state": "REVIEW_REQUIRED", "change_id": str(c.id)})
            ob.state = "REVIEW_REQUIRED"
            impact["obligations"].append(str(ob.id))
            for m in db.scalars(select(ObligationControlMap).where(ObligationControlMap.obligation_id == ob.id,
                                                                   ObligationControlMap.state == "CONFIRMED")):
                m.state = "REVIEW_REQUIRED"  # FR-RCM-003 (c): pemetaan ikut ditinjau saat kewajiban sumbernya berubah
        ob_ids = [o.id for o in obs]
        if ob_ids:
            for ctl in db.scalars(select(Control).join(ObligationControlMap, ObligationControlMap.control_id == Control.id)
                                  .where(ObligationControlMap.obligation_id.in_(ob_ids))).unique():
                ctl.source_changed = True
                impact["controls"].append(str(ctl.id))
        base_pv = str(c.base_pv_id)
        base_dv = db.get(ProvisionVersion, c.base_pv_id).document_version_id
        for d in db.scalars(select(ApplicabilityDecision).where(ApplicabilityDecision.state == "APPROVED")):
            cited = d.cited_provision_version_ids or []
            # menyitasi pasal yang berubah, atau keputusan tingkat versi (tanpa daftar sitasi) atas versi dasar
            hits = base_pv in cited or (not cited and d.target_version_id == base_dv)
            if hits:
                d.state = "REVIEW_REQUIRED"
                impact["applicability_decisions"].append(str(d.id))
                audit(db, actor_id, "APPLICABILITY_REVIEW_REQUIRED", "applicability_decision", d.id,
                      after={"change_id": str(c.id)})
    else:
        impact["note"] = "Pasal baru: jalankan keberlakuan & ekstraksi kewajiban untuk ketentuan ini."
    c.impact = impact
    publish(db, "CHANGE_MATERIALITY_CONFIRMED", {
        "change_id": str(c.id), "changeset_id": str(c.change_set_id), "before_provision_version_id": sid(c.base_pv_id),
        "after_provision_version_id": sid(c.new_pv_id), "final_change_type": c.semantic_type or c.change_type, "materiality": "MATERIAL",
        "impact_surface": {"applicability_decision_ids": impact["applicability_decisions"], "obligation_ids": impact["obligations"],
                           "control_ids": impact["controls"]}}, db.get(AppUser, actor_id) if actor_id else None)
    audit(db, actor_id, "IMPACT_PROPAGATED", "change", c.id, after=impact)
    return impact


@router.post("/changes/{cid}/confirm-materiality", response_model=ResponseWrapper[dict])
def confirm_materiality(cid: str, body: DecisionIn, db: Session = Depends(get_db), user: AppUser = Depends(CHANGE_APPROVE)):
    """Titik kendali #1: konfirmasi materialitas oleh Manajer Kepatuhan (≠ analis validator)."""
    c = _change(db, cid, {"VALIDATED"})
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED":
        require_text(body.reason, "reason")
    record_approval(db, object_type="change", object_id=c.id, control_point=ControlPoint.MATERIALITY,
                    maker_id=c.validated_by, last_editor_id=c.validated_by, checker_id=user.id, outcome=body.outcome,
                    reason=body.reason, snapshot={"semantic_type": c.semantic_type, "reason": c.review_reason,
                                                  "change_type": c.change_type})
    impact = None
    if body.outcome == "APPROVED":
        c.review_state, c.confirmed_by, c.confirmed_at = "MATERIAL_CONFIRMED", user.id, now()
        audit(db, user.id, "CHANGE_MATERIAL_CONFIRMED", "change", c.id, after={"review_state": c.review_state})
        impact = propagate_material_change(db, c, user.id)
    else:
        c.review_state, c.return_reason = "IN_REVIEW", body.reason
        audit(db, user.id, "CHANGE_RETURNED", "change", c.id, after={"reason": body.reason})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "review_state": c.review_state, "impact": impact})


# ---------- W4 ----------
@router.get("/relationships", response_model=ResponseWrapper[list])
def list_relationships(document_id: Optional[str] = None, db: Session = Depends(get_db), _: AppUser = Depends(REL_READ)):
    names = user_names(db)
    docs = {str(d.id): d.canonical_number for d in db.scalars(select(Document))}
    stmt = select(Relationship).order_by(Relationship.created_at.desc())
    if document_id:
        stmt = stmt.where((Relationship.source_document_id == document_id) | (Relationship.target_document_id == document_id))
    return ResponseWrapper(data=[{"id": str(r.id), "source": docs.get(str(r.source_document_id)),
                                  # dilihat dari dokumen yang diminta: OUTGOING (dokumen ini sumber) / INCOMING (target)
                                  "direction": ("INCOMING" if document_id and str(r.target_document_id) == str(document_id)
                                                else "OUTGOING"),
                                  "inverse_type": INVERSE.get(r.relation_type),
                                  "affected_provision_version_ids": r.affected_provisions or [],
                                  "target": docs.get(str(r.target_document_id)), "relation_type": r.relation_type,
                                  "state": r.state, "note": r.note, "proposed_by": names.get(sid(r.proposed_by)), "proposed_by_id": sid(r.proposed_by),
                                  "confirmed_by": names.get(sid(r.confirmed_by)),
                                  "legal_note": r.legal_note, "legal_reviewer": names.get(sid(r.legal_reviewer_id)),
                                  "retract_reason": r.retract_reason, "retract_requested_by_id": sid(r.retract_requested_by),
                                  "retracted_by": names.get(sid(r.retracted_by)),
                                  "reject_reason": r.reject_reason, "rejected_by": names.get(sid(r.rejected_by)),
                                  "source_document_id": str(r.source_document_id),
                                  "target_document_id": str(r.target_document_id),
                                  "citing_provision_version_id": sid(r.citing_provision_version_id)}
                                 for r in db.scalars(stmt)])


def _validate_relationship_citation(
    db: Session,
    citation_id: Optional[str],
    required: bool = False
):
    if not citation_id:
        if required:
            require_citations(db, [])
        return None

    try:
        citation_id = str(uuid.UUID(str(citation_id)))
    except (ValueError, TypeError):
        raise AppError(
            422,
            "CITATION_INVALID",
            "ID sitasi harus berupa UUID yang valid"
        )

    require_citations(db, [citation_id])
    return citation_id

ACTIVE_REL = ("PROPOSED", "REVISION_REQUESTED", "CONFIRMED")
# Relasi yang masih boleh disunting/dihapus Analis (sebelumnya nama ini dipakai tetapi belum didefinisikan → error 500)
REL_EDITABLE = {"PROPOSED", "REVISION_REQUESTED"}
STATUS_CHANGING = {"AMENDS", "REVOKES", "PARTIALLY_REVOKES", "SUPERSEDES"}


# FR-RKM-009 krit. 2: relasi invers dibentuk otomatis (diturunkan saat dibaca, sehingga selalu konsisten)
INVERSE = {"AMENDS": "AMENDED_BY", "REVOKES": "REVOKED_BY", "PARTIALLY_REVOKES": "PARTIALLY_REVOKED_BY",
           "SUPERSEDES": "SUPERSEDED_BY", "REFERS_TO": "REFERENCED_BY", "IMPLEMENTS": "IMPLEMENTED_BY",
           "REISSUE_OF": "REISSUED_AS", "CORRECTION_OF": "CORRECTED_BY"}


def _pv_document(db: Session, pv_id) -> Optional[str]:
    """Dokumen pemilik sebuah provision_version."""
    doc_id = db.scalar(select(DocumentVersion.document_id).join(
        ProvisionVersion, ProvisionVersion.document_version_id == DocumentVersion.id)
        .where(ProvisionVersion.id == uuid.UUID(str(pv_id))))
    return str(doc_id) if doc_id else None


def _check_citation_from_source(db: Session, citation_id: Optional[str], source_document_id) -> None:
    """FR-RKM-009 & BR-RKM-009-1: pasal penetap adalah ketentuan pada peraturan yang MENETAPKAN relasi (dokumen sumber)."""
    if citation_id and _pv_document(db, citation_id) != str(source_document_id):
        raise AppError(422, "CITATION_NOT_IN_SOURCE",
                       "Pasal penetap harus berasal dari dokumen sumber (peraturan yang menetapkan relasi)")


def _affected(db: Session, ids: list[str], target_document_id) -> list[str]:
    """Pasal terdampak PARTIALLY_REVOKES harus pasal terbit milik dokumen target."""
    out = []
    for raw in ids or []:
        try:
            pid = str(uuid.UUID(str(raw)))
        except (ValueError, TypeError):
            raise AppError(422, "CITATION_INVALID", "ID pasal terdampak harus UUID yang valid")
        require_citations(db, [pid])
        if _pv_document(db, pid) != str(target_document_id):
            raise AppError(422, "AFFECTED_NOT_IN_TARGET", "Pasal terdampak harus berasal dari dokumen target")
        if pid not in out:
            out.append(pid)
    return out


def _check_cycle(db: Session, source_id, target_id, relation_type: str, exclude_id=None) -> None:
    """FR-RKM-009 (b) & E4.1: A REVOKES B ditolak bila B sudah tercatat mengubah/mencabut/menggantikan A."""
    if relation_type not in STATUS_CHANGING:
        return
    q = select(Relationship).where(Relationship.source_document_id == target_id,
                                   Relationship.target_document_id == source_id,
                                   Relationship.relation_type.in_(STATUS_CHANGING), Relationship.state.in_(ACTIVE_REL))
    if exclude_id:
        q = q.where(Relationship.id != exclude_id)
    cyc = db.scalars(q).first()
    if cyc:
        tgt = db.get(Document, target_id)
        raise AppError(409, "RELATION_CYCLE",
                       f"Relasi melingkar: {tgt.canonical_number} sudah tercatat {cyc.relation_type} dokumen ini "
                       f"(status {cyc.state})", {"conflicting_relationship_id": str(cyc.id)})
    
# Jenis relasi antarperaturan (FRD tabel relasi; SUPERSEDES = menggantikan, BR-RKM-009-5)
REL_TYPES = set(INVERSE)  # REISSUE_OF = terbit ulang, CORRECTION_OF = koreksi; keduanya tidak mengubah status
# Dokumen yang sudah tidak berlaku: hanya boleh dirujuk (REFERS_TO), tidak boleh diubah statusnya lagi
ENDED_STATUS = {"REVOKED": "sudah dicabut", "SUPERSEDED": "sudah digantikan"}


def _validate_relationship_target_status(target, relation_type: str):
    """Validasi relasi baru terhadap dokumen yang sudah REVOKED atau SUPERSEDED."""
    if target.status in ENDED_STATUS:
        if relation_type not in STATUS_CHANGING:
            return (
                f"Peringatan: dokumen target sudah berstatus {target.status} "
                f"({ENDED_STATUS[target.status]}), tetapi relasi {relation_type} tetap diperbolehkan."
            )

        raise AppError(
            409,
            "INVALID_STATUS_TRANSITION",
            f"Relasi {relation_type} tidak diperbolehkan karena dokumen target sudah {target.status}."
        )

    return None


@router.post("/relationships", response_model=ResponseWrapper[dict])
def propose_relationship(
    body: RelationshipIn,
    db: Session = Depends(get_db),
    user: AppUser = Depends(REL_CREATE)
):
    citation_id = _validate_relationship_citation(
        db, body.citing_provision_version_id
    )

    get_or_404(db, Document, body.source_document_id)
    target = get_or_404(db, Document, body.target_document_id)

    if body.relation_type not in REL_TYPES:
        raise AppError(422, "BAD_RELATION_TYPE", "relation_type tidak dikenal")

    if body.source_document_id == body.target_document_id:
        raise AppError(422, "SELF_RELATION", "Dokumen tidak dapat berelasi dengan dirinya sendiri")

    warning = _validate_relationship_target_status(
        target, body.relation_type
    )
    _check_cycle(db, body.source_document_id, body.target_document_id, body.relation_type)
    _check_citation_from_source(db, citation_id, body.source_document_id)
    affected = _affected(db, body.affected_provision_version_ids, body.target_document_id)

    r = Relationship(
        source_document_id=body.source_document_id,
        target_document_id=body.target_document_id,
        relation_type=body.relation_type,
        citing_provision_version_id=citation_id,
        note=body.note,
        affected_provisions=affected,
        proposed_by=user.id
    )

    db.add(r)
    db.flush()

    audit(
        db, user.id, "RELATIONSHIP_PROPOSED",
        "relationship", r.id,
        after={"type": r.relation_type}
    )

    db.commit()

    return ResponseWrapper(data={
        "id": str(r.id),
        "state": r.state,
        "warning": warning
    })

class RelationshipUpdateIn(BaseModel):
    relation_type: Optional[str] = None
    citing_provision_version_id: Optional[str] = None
    note: Optional[str] = None
    affected_provision_version_ids: Optional[list[str]] = None

@router.patch("/relationships/{rid}", response_model=ResponseWrapper[dict])
def update_relationship(rid: str, body: RelationshipUpdateIn, db: Session = Depends(get_db),
                        user: AppUser = Depends(REL_UPDATE)):
    """Relasi regulasi: hanya Analis yang menyunting, selama masih diajukan atau sedang direvisi."""
    r = get_or_404(db, Relationship, rid)
    if r.state not in REL_EDITABLE:
        raise AppError(409, "INVALID_STATE", f"Relasi berstatus {r.state}; hanya relasi yang diajukan/direvisi yang dapat disunting")
    citation_id = _validate_relationship_citation(
    db,
    body.citing_provision_version_id
    if body.citing_provision_version_id is not None
    else str(r.citing_provision_version_id) if r.citing_provision_version_id else None
    )
    before = {"relation_type": r.relation_type, "note": r.note, "citing": sid(r.citing_provision_version_id)}
    if body.relation_type is not None:
        if body.relation_type not in REL_TYPES:  # sama dengan jenis yang boleh diusulkan (termasuk SUPERSEDES)
            raise AppError(422, "BAD_RELATION_TYPE", "relation_type tidak dikenal")
        _check_cycle(db, r.source_document_id, r.target_document_id, body.relation_type, exclude_id=r.id)
        r.relation_type = body.relation_type
    if body.citing_provision_version_id is not None:
        _check_citation_from_source(db, citation_id, r.source_document_id)
        r.citing_provision_version_id = citation_id
    if body.affected_provision_version_ids is not None:
        r.affected_provisions = _affected(db, body.affected_provision_version_ids, r.target_document_id)
    if body.note is not None:
        r.note = body.note
    audit(db, user.id, "RELATIONSHIP_UPDATED", "relationship", r.id, before=before,
          after={"relation_type": r.relation_type, "note": r.note, "citing": sid(r.citing_provision_version_id)})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


@router.delete("/relationships/{rid}", response_model=ResponseWrapper[dict])
def delete_relationship(rid: str, db: Session = Depends(get_db), user: AppUser = Depends(REL_DELETE)):
    """Relasi regulasi: D = Analis. Hanya usulan (PROPOSED); relasi CONFIRMED sudah mengubah status dokumen → tidak boleh hilang."""
    r = get_or_404(db, Relationship, rid)
    if r.state not in REL_EDITABLE:
        raise AppError(409, "INVALID_STATE", f"Relasi berstatus {r.state}; hanya usulan yang belum diputuskan yang dapat dihapus")    
    audit(db, user.id, "RELATIONSHIP_DELETED", "relationship", r.id,
          before={"source": str(r.source_document_id), "target": str(r.target_document_id), "type": r.relation_type})
    db.delete(r)
    db.commit()
    return ResponseWrapper(data={"deleted_relationship_id": rid})



@router.post("/relationships/{rid}/confirm", response_model=ResponseWrapper[dict])
def confirm_relationship(
    rid: str,
    db: Session = Depends(get_db),
    user: AppUser = Depends(STATUS_APPROVE)
):
    """Konfirmasi relasi mengubah status dokumen."""
    r = _relationship(db, rid, {"PROPOSED"})
    enforce_maker_checker(user.id, r.proposed_by)

    _validate_relationship_citation(
        db,
        str(r.citing_provision_version_id) if r.citing_provision_version_id else None,
        required=True
    )

    target = db.get(Document, r.target_document_id)
    if target is None:
        raise AppError(404, "DOCUMENT_NOT_FOUND", "Dokumen target tidak ditemukan")

    warning = _validate_relationship_target_status(
        target, r.relation_type
    )
    if r.relation_type == "PARTIALLY_REVOKES" and not (r.affected_provisions or []):
        raise AppError(422, "SCOPE_REQUIRED", "PARTIALLY_REVOKES wajib memuat daftar pasal yang dicabut (FR-RKM-009)")

    new_status = {
        "REVOKES": "REVOKED",
        "PARTIALLY_REVOKES": "PARTIALLY_REVOKED",
        "AMENDS": "AMENDED",
        "SUPERSEDES": "SUPERSEDED"
    }.get(r.relation_type)

    # Konfirmasi relasi setelah seluruh validasi berhasil
    r.state = "CONFIRMED"
    r.confirmed_by = user.id

    if new_status:
        before = target.status
        target.status = new_status
                # FR-RKM-010: dasar perubahan status = relasi yang dikonfirmasi Manajer (bukan override)
        target.status_basis, target.status_justification, target.transitional_note = "RELATIONSHIP", None, None
        target.status_changed_by, target.status_changed_at = user.id, func.now()
        audit(
            db,
            user.id,
            "DOCUMENT_STATUS_CHANGED",
            "document",
            target.id,
            before={"status": before},
            after={
                "status": new_status,
                "basis": "RELATIONSHIP",
                "relationship_id": str(r.id)
            }
        )

    audit(db, user.id, "RELATIONSHIP_CONFIRMED", "relationship", r.id)
    publish(db, "RELATIONSHIP_CONFIRMED", {
        "relationship_id": str(r.id), "relation_type": r.relation_type, "source_document_id": str(r.source_document_id),
        "target_document_id": str(r.target_document_id), "changes_status": bool(new_status)}, user)
    if new_status:
        publish(db, "DOCUMENT_STATUS_CHANGED", {"document_id": str(target.id), "document": target.canonical_number, "status": new_status,
                                                "affected_provision_version_ids": r.affected_provisions or []}, user)
    cross = _cross_document_changeset(db, r, user.id) if r.relation_type == "AMENDS" else None
    db.commit()


    return ResponseWrapper(data={
        "id": str(r.id),
        "state": r.state,
        "warning": warning,
        "change_set_id": str(cross.id) if cross else None
    })


def _latest_published(db: Session, document_id):
    return db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == document_id,
                                                   DocumentVersion.state == "PUBLISHED")
                     .order_by(DocumentVersion.version_number.desc()).limit(1))


def _cross_document_changeset(db: Session, r: Relationship, actor_id) -> Optional[ChangeSet]:
    """FR-RCI-001 (b) & krit. 3: AMENDS terkonfirmasi antar dua dokumen → ChangeSet CROSS_DOCUMENT
    (versi dasar = dokumen yang diubah, pembanding = dokumen pengubah). Isinya ditinjau lewat pasal pengubah,
    bukan diff seluruh dokumen."""
    base, new = _latest_published(db, r.target_document_id), _latest_published(db, r.source_document_id)
    if base is None or new is None:
        return None
    if db.scalar(select(ChangeSet).where(ChangeSet.base_version_id == base.id, ChangeSet.new_version_id == new.id)):
        return None
    cs = ChangeSet(base_version_id=base.id, new_version_id=new.id, trigger_type="RELATIONSHIP_AMENDS",
                   is_cross_document=True, created_by=actor_id)
    db.add(cs)
    db.flush()
    changes = compute_amendment_changes(db, cs, base, new)
    audit(db, actor_id, "CHANGESET_CREATED", "change_set", cs.id,
          after={"trigger": "RELATIONSHIP_AMENDS", "cross_document": True, "relationship_id": str(r.id), "changes": len(changes)})
    return cs


def _relationship(db: Session, rid: str, allowed: set[str]) -> Relationship:
    r = get_or_404(db, Relationship, rid)
    if r.state == "REVISION_REQUESTED" and "REVISION_REQUESTED" not in allowed:
        raise AppError(409, "REVISION_PENDING", "Analis sedang melakukan revisi; tunggu sampai relasi diajukan ulang")
    if r.state not in allowed:
        raise AppError(409, "INVALID_STATE", f"Relasi berstatus {r.state}")
    return r


class NoteIn(BaseModel):
    note: str


@router.post("/relationships/{rid}/retract", response_model=ResponseWrapper[dict])
def request_retraction(rid: str, body: ReasonIn, db: Session = Depends(get_db), user: AppUser = Depends(REL_UPDATE)):
    """FRD Eksibit 23: Analis menarik relasi. Relasi yang mengubah status hukum menunggu persetujuan Manajer."""
    r, reason = _relationship(db, rid, {"CONFIRMED"}), require_text(body.reason, "reason")
    r.retract_reason, r.retract_requested_by = reason, user.id
    r.state = "RETRACTION_REQUESTED" if r.relation_type in STATUS_CHANGING else "RETRACTED"
    if r.state == "RETRACTED":
        r.retracted_by = user.id
    else:
        submit_for_approval(db, "relationship", r.id, "relationship", [user.id], user.id, "Penarikan relasi peraturan", "regulasi")
    audit(db, user.id, f"RELATIONSHIP_{r.state}", "relationship", r.id, before={"state": "CONFIRMED"}, after={"state": r.state, "reason": reason})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


@router.post("/relationships/{rid}/retract-decision", response_model=ResponseWrapper[dict])
def decide_retraction(rid: str, body: DecisionIn, db: Session = Depends(get_db), user: AppUser = Depends(STATUS_APPROVE)):
    """Disetujui → status dokumen target dihitung ulang dan objek hilirnya ditandai lewat event."""
    r = _relationship(db, rid, {"RETRACTION_REQUESTED"})
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED":
        require_text(body.reason, "reason")
    enforce_maker_checker(user.id, r.retract_requested_by, None, "relationship", r.id)
    target = db.get(Document, r.target_document_id)
    if body.outcome == "APPROVED":
        r.state, r.retracted_by = "RETRACTED", user.id
        db.flush()
        before = target.status
        if target.status_basis == "RELATIONSHIP":  # override Analis tidak ikut dibatalkan
            derive_status(db, target)
        if target.status != before:
            target.status_changed_by = user.id
            audit(db, user.id, "DOCUMENT_STATUS_CHANGED", "document", target.id, before={"status": before},
                  after={"status": target.status, "basis": target.status_basis, "reason": f"Relasi ditarik: {r.retract_reason}"})
            publish(db, "DOCUMENT_STATUS_CHANGED", {"document_id": str(target.id), "document": target.canonical_number,
                                                    "status": target.status, "affected_provision_version_ids": []}, user)
    else:
        r.state = "CONFIRMED"
    audit(db, user.id, f"RELATIONSHIP_RETRACTION_{body.outcome}", "relationship", r.id, after={"state": r.state, "reason": body.reason})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state, "target_status": target.status})


@router.post("/relationships/{rid}/reject", response_model=ResponseWrapper[dict])
def reject_relationship(rid: str, body: ReasonIn, db: Session = Depends(get_db), user: AppUser = Depends(STATUS_APPROVE)):
    """Manajer menolak usulan relasi (alasan wajib); status dokumen tidak berubah. Pengusul tidak boleh memutuskan."""
    r = _relationship(db, rid, {"PROPOSED"})
    enforce_maker_checker(user.id, r.proposed_by)
    r.reject_reason, r.rejected_by, r.state = require_text(body.reason, "reason"), user.id, "REJECTED"
    audit(db, user.id, "RELATIONSHIP_REJECTED", "relationship", r.id, before={"state": "PROPOSED"},
          after={"state": r.state, "reason": r.reject_reason})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


@router.post("/relationships/{rid}/legal-note", response_model=ResponseWrapper[dict])
def legal_note_relationship(rid: str, body: NoteIn, db: Session = Depends(get_db), user: AppUser = Depends(REL_LEGAL)):
    """Peninjau Hukum memberi catatan hukum tanpa mengubah relasi; Manajer tetap boleh memutuskan."""
    r = _relationship(db, rid, {"PROPOSED"})
    before = {"legal_note": r.legal_note}
    r.legal_note, r.legal_reviewer_id = require_text(body.note, "note"), user.id
    audit(db, user.id, "RELATIONSHIP_LEGAL_NOTE", "relationship", r.id, before=before, after={"legal_note": r.legal_note})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


@router.post("/relationships/{rid}/request-revision", response_model=ResponseWrapper[dict])
def request_revision_relationship(rid: str, body: NoteIn, db: Session = Depends(get_db), user: AppUser = Depends(REL_LEGAL)):
    """Peninjau Hukum minta revisi (catatan wajib): PROPOSED → REVISION_REQUESTED. Manajer menunggu revisi Analis."""
    r = _relationship(db, rid, {"PROPOSED"})
    r.legal_note, r.legal_reviewer_id, r.state = require_text(body.note, "note"), user.id, "REVISION_REQUESTED"
    audit(db, user.id, "RELATIONSHIP_REVISION_REQUESTED", "relationship", r.id, before={"state": "PROPOSED"},
          after={"state": r.state, "legal_note": r.legal_note})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


@router.post("/relationships/{rid}/resubmit", response_model=ResponseWrapper[dict])
def resubmit_relationship(rid: str, body: RelationshipUpdateIn, db: Session = Depends(get_db),
                          user: AppUser = Depends(REL_UPDATE)):
    """Analis merevisi lalu mengajukan ulang: REVISION_REQUESTED → PROPOSED (kembali menunggu Manajer)."""
    r = _relationship(db, rid, {"REVISION_REQUESTED"})
    _check_cycle(db, r.source_document_id, r.target_document_id, body.relation_type or r.relation_type, exclude_id=r.id)
    citation_id = _validate_relationship_citation(
    db,
    body.citing_provision_version_id
    if body.citing_provision_version_id is not None
    else str(r.citing_provision_version_id) if r.citing_provision_version_id else None
    )
    before = {"state": r.state, "relation_type": r.relation_type, "citing": sid(r.citing_provision_version_id), "note": r.note}
    if body.relation_type is not None:
        if body.relation_type not in REL_TYPES:
            raise AppError(422, "BAD_RELATION_TYPE", "relation_type tidak dikenal")
        r.relation_type = body.relation_type
    if body.citing_provision_version_id is not None:
        _check_citation_from_source(db, citation_id, r.source_document_id)
        r.citing_provision_version_id = citation_id
    if body.affected_provision_version_ids is not None:
        r.affected_provisions = _affected(db, body.affected_provision_version_ids, r.target_document_id)
    if body.note is not None:
        r.note = body.note
    r.state = "PROPOSED"
    audit(db, user.id, "RELATIONSHIP_RESUBMITTED", "relationship", r.id, before=before,
          after={"state": r.state, "relation_type": r.relation_type, "citing": sid(r.citing_provision_version_id), "note": r.note})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


# ---------- W6 ----------
def suggest_labels(db: Session, doc: Document) -> list[TaxonomyLabel]:
    title = doc.title_id.lower()
    created = []
    for dim in RULE_DIMENSIONS:
        for kw, value in active_rules(db, dim).items():
            if kw in title and not db.scalar(select(TaxonomyLabel.id).where(
                    TaxonomyLabel.document_id == doc.id, TaxonomyLabel.dimension == dim, TaxonomyLabel.value == value)):
                lbl = TaxonomyLabel(document_id=doc.id, dimension=dim, value=value, state="SUGGESTED", source="RULE",
                                    reason=f"Kata kunci judul: '{kw}'")
                db.add(lbl)
                db.flush()
                created.append(lbl)
    return created


@router.get("/documents/{doc_id}/labels", response_model=ResponseWrapper[list])
def list_labels(doc_id: str, db: Session = Depends(get_db), _: AppUser = Depends(TAX_READ)):
    return ResponseWrapper(data=[{"id": str(lb.id), "dimension": lb.dimension, "value": lb.value, "state": lb.state,
                                  "source": lb.source, "reason": lb.reason}
                                 for lb in db.scalars(select(TaxonomyLabel).where(TaxonomyLabel.document_id == doc_id)
                                                      .order_by(TaxonomyLabel.dimension))])


@router.post("/documents/{doc_id}/labels/suggest", response_model=ResponseWrapper[dict])
def suggest(doc_id: str, db: Session = Depends(get_db), user: AppUser = Depends(TAX_WRITE)):
    doc = get_or_404(db, Document, doc_id)
    created = suggest_labels(db, doc)
    audit(db, user.id, "LABELS_SUGGESTED", "document", doc.id, after={"count": len(created)})
    db.commit()
    return ResponseWrapper(data={"created": len(created)})


@router.post("/documents/{doc_id}/labels", response_model=ResponseWrapper[dict])
def add_label(doc_id: str, body: LabelIn, db: Session = Depends(get_db), user: AppUser = Depends(TAX_WRITE)):
    doc = get_or_404(db, Document, doc_id)
    if body.value not in allowed_values(db, body.dimension):
        raise AppError(422, "LABEL_NOT_IN_TAXONOMY", "Label harus berasal dari taksonomi terkendali (E6.1)")
    lbl = TaxonomyLabel(document_id=doc.id, dimension=body.dimension, value=body.value, state="CONFIRMED",
                        source="HUMAN", decided_by=user.id)
    db.add(lbl)
    db.flush()
    audit(db, user.id, "LABEL_CONFIRMED", "taxonomy_label", lbl.id, after={"dimension": lbl.dimension, "value": lbl.value})
    db.commit()
    return ResponseWrapper(data={"id": str(lbl.id)})


@router.post("/labels/{lid}/confirm", response_model=ResponseWrapper[dict])
def confirm_label(lid: str, db: Session = Depends(get_db), user: AppUser = Depends(TAX_UPDATE)):
    lbl = get_or_404(db, TaxonomyLabel, lid)
    lbl.state, lbl.decided_by = "CONFIRMED", user.id
    audit(db, user.id, "LABEL_CONFIRMED", "taxonomy_label", lbl.id)
    db.commit()
    return ResponseWrapper(data={"id": str(lbl.id), "state": lbl.state})


@router.post("/labels/{lid}/remove", response_model=ResponseWrapper[dict])
def remove_label(lid: str, body: ReasonIn, db: Session = Depends(get_db), user: AppUser = Depends(TAX_DELETE)):
    lbl = get_or_404(db, TaxonomyLabel, lid)
    lbl.state, lbl.reason, lbl.decided_by = "REMOVED", require_text(body.reason, "reason"), user.id
    audit(db, user.id, "LABEL_REMOVED", "taxonomy_label", lbl.id, after={"reason": lbl.reason})
    db.commit()
    return ResponseWrapper(data={"id": str(lbl.id), "state": lbl.state})

@router.get("/taxonomy/overview", response_model=ResponseWrapper[dict])
def taxonomy_overview(state: Optional[str] = None, db: Session = Depends(get_db),
                      _: AppUser = Depends(TAX_READ)):
    """Vocabulary terkendali, aturan klasifikasi, dan daftar label lintas dokumen."""
    ensure_default_rules(db)
    db.commit()
    q = (select(TaxonomyLabel, Document.canonical_number)
         .join(Document, Document.id == TaxonomyLabel.document_id))
    if state:
        q = q.where(TaxonomyLabel.state == state)
    rows = db.execute(q.order_by(TaxonomyLabel.dimension, TaxonomyLabel.value).limit(300)).all()
    rules = db.scalars(select(TaxonomyRule).order_by(TaxonomyRule.dimension, TaxonomyRule.keyword)).all()
    dims = (*RULE_DIMENSIONS, "OBLIGATION_CHARACTER", "MATERIALITY")
    return ResponseWrapper(data={
        "vocabulary": {d: sorted(allowed_values(db, d)) for d in dims},
        "rules": [{"id": str(x.id), "dimension": x.dimension, "keyword": x.keyword, "value": x.value,
                   "is_active": x.is_active} for x in rules],
        "labels": [{"id": str(lb.id), "document": num, "dimension": lb.dimension, "value": lb.value,
                    "state": lb.state, "source": lb.source, "reason": lb.reason} for lb, num in rows],
    })


class RuleIn(BaseModel):
    dimension: str
    keyword: str
    value: str
    justification: str


class RuleUpdateIn(BaseModel):
    value: Optional[str] = None
    is_active: Optional[bool] = None
    justification: str


@router.post("/taxonomy/rules", response_model=ResponseWrapper[dict])
def create_rule(body: RuleIn, db: Session = Depends(get_db),
                user: AppUser = Depends(require("taxonomy", "C", only=[RULE_ADMIN]))):
    if body.dimension not in RULE_DIMENSIONS:
        raise AppError(422, "RULE_DIMENSION_INVALID", f"Dimensi aturan harus salah satu dari: {', '.join(RULE_DIMENSIONS)}")
    kw = require_text(body.keyword, "keyword").strip().lower()
    val = require_text(body.value, "value").strip()
    why = require_text(body.justification, "justification")
    ensure_default_rules(db)
    if db.scalar(select(TaxonomyRule.id).where(TaxonomyRule.dimension == body.dimension, TaxonomyRule.keyword == kw)):
        raise AppError(409, "RULE_EXISTS", "Aturan dengan kata kunci tersebut sudah ada pada dimensi ini")
    rule = TaxonomyRule(dimension=body.dimension, keyword=kw, value=val, is_active=True, created_by=user.id)
    db.add(rule)
    db.flush()
    audit(db, user.id, "TAXONOMY_RULE_CREATED", "taxonomy_rule", rule.id,
          after={"dimension": rule.dimension, "keyword": kw, "value": val, "justification": why})
    db.commit()
    return ResponseWrapper(data={"id": str(rule.id)})


@router.post("/taxonomy/rules/{rid}", response_model=ResponseWrapper[dict])
def update_rule(rid: str, body: RuleUpdateIn, db: Session = Depends(get_db),
                user: AppUser = Depends(require("taxonomy", "U", only=[RULE_ADMIN]))):
    rule = get_or_404(db, TaxonomyRule, rid)
    why = require_text(body.justification, "justification")
    before = {"value": rule.value, "is_active": rule.is_active}
    if body.value is not None:
        rule.value = require_text(body.value, "value").strip()
    if body.is_active is not None:
        rule.is_active = body.is_active
    rule.updated_at = now()
    audit(db, user.id, "TAXONOMY_RULE_UPDATED", "taxonomy_rule", rule.id, before=before,
          after={"value": rule.value, "is_active": rule.is_active, "justification": why})
    db.commit()
    return ResponseWrapper(data={"id": str(rule.id), "value": rule.value, "is_active": rule.is_active})