"""W7 keberlakuan (titik kendali #2) dan profil organisasi berversi (E7.1).

IN_ASSESSMENT → (PENDING_LEGAL ↔ IN_ASSESSMENT) → PENDING_APPROVAL → APPROVED | REJECTED_TO_MAKER
APPROVED → REVIEW_REQUIRED (perubahan material / profil berubah) → reopen = draf baru; yang lama SUPERSEDED saat draf baru disetujui.
Aturan berbasis kata kunci hanya menghasilkan SARAN — AI/aturan tidak pernah memutuskan keberlakuan.
"""
from datetime import date
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, require_citations, require_text, sid, user_names
from app.compliance.legal_position import legal_position_view, record_legal_position
from app.compliance.models import (ApplicabilityCriterion, ApplicabilityDecision, OrganisationProfile,
                                   OrganisationProfileVersion)
from app.corpus.models import Document, DocumentVersion, ProvisionVersion, Provision, TaxonomyLabel
from app.platform.events import publish
from app.platform.governance import audit, enforce_maker_checker, record_approval, submit_for_approval
from app.platform.models import AppUser
from app.platform.permissions import require
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AppRole, ApplicabilityValue, ControlPoint

router = APIRouter(prefix="/api/v1/compliance", tags=["applicability"])
R = AppRole
# Otorisasi = matriks RBAC (app/shared/rbac_matrix.py): "Organization Profile" & "Applicability Decision".
OFFICER_CREATE = require("applicability", "C")                                  # Pejabat Kepatuhan
OFFICER_UPDATE = require("applicability", "U", only=[R.COMPLIANCE_OFFICER])     # eskalasi/ajukan/buka ulang = alur Pejabat
LEGAL = require("applicability", "U", only=[R.LEGAL_REVIEWER])                  # Peninjau Hukum: RU → memberi posisi hukum
MANAGER = require("applicability", "A")                                         # Manajer Kepatuhan (titik kendali #2)

ENTITY_RULES = {"bank umum": {"BANK_UMUM"}, "perbankan syariah": {"BANK_SYARIAH"}, "bpr": {"BPR"},
                "penyelenggara jasa pembayaran": {"PJP"}, "pinjam meminjam": {"LPBBTI"}, "pendanaan bersama": {"LPBBTI"}, "lembaga jasa keuangan": {"BANK_UMUM", "BPR", "PJP", "BANK_SYARIAH", "LPBBTI"}}
POPULATION_TO_ENTITY = {"Bank umum": {"BANK_UMUM"}, "BPR/BPRS": {"BPR", "BANK_SYARIAH"},
                        "Penyedia jasa pembayaran": {"PJP"}, "Penyelenggara LPBBTI": {"LPBBTI"}, "Lembaga jasa keuangan (umum)": {"BANK_UMUM", "BPR", "PJP", "BANK_SYARIAH", "LPBBTI"}}
VALUES = {v.value for v in ApplicabilityValue}


class SuggestIn(BaseModel):
    version_id: str
    profile_id: Optional[str] = None


class DecisionDraftIn(BaseModel):
    version_id: str
    profile_id: Optional[str] = None
    decision_value: str
    reason: str
    cited_provision_version_ids: list[str] = []
    scope_provision_version_ids: list[str] = []
    review_owner_id: Optional[str] = None
    review_target_date: Optional[date] = None


class QuestionIn(BaseModel):
    question: str


class AnswerIn(BaseModel):
    answer: str
    citation_provision_version_ids: list[str] = []  # AOR-10: posisi hukum beserta sitasinya sendiri

class DecisionIn(BaseModel):
    outcome: str
    reason: Optional[str] = None


class ProfileUpdateIn(BaseModel):
    entity_type: Optional[str] = None
    licenses: Optional[list[str]] = None
    business_lines: Optional[list[str]] = None
    justification: str
    attributes: Optional[dict[str, str]] = None


class DecisionEditIn(BaseModel):
    decision_value: Optional[str] = None
    reason: Optional[str] = None
    cited_provision_version_ids: Optional[list[str]] = None
    scope_provision_version_ids: Optional[list[str]] = None
    review_owner_id: Optional[str] = None
    review_target_date: Optional[date] = None


class CriterionIn(BaseModel):
    """Contoh: field=entity_type, operator=IN, values=["BANK_UMUM"], outcome=APPLICABLE."""
    name: str
    field: str
    operator: Literal["IN", "NOT_IN", "CONTAINS_ANY", "EXISTS"]
    values: list[str] = []
    outcome: ApplicabilityValue
    document_id: Optional[str] = None
    priority: int = 100
    citation_provision_version_id: Optional[str] = None


PROFILE_FIELDS = ("entity_type", "licenses", "business_lines", "attributes")


def profile_snapshot(p: OrganisationProfile) -> dict:
    return {"organisation_name": p.organisation_name, **{k: getattr(p, k) for k in PROFILE_FIELDS}}


def snapshot_profile(db: Session, p: OrganisationProfile, user_id, note: str) -> None:
    """Catat versi profil saat ini sebagai versi resmi (dipakai saat profil dibuat)."""
    db.add(OrganisationProfileVersion(profile_id=p.id, version=p.version or 1, snapshot=profile_snapshot(p), state="APPROVED",
                                      justification=note, proposed_by=user_id, decided_at=now()))


def _relied_upon(p: OrganisationProfile) -> dict:
    return {**{k: getattr(p, k) for k in PROFILE_FIELDS}, "profile_version": p.version}


def _profile(db: Session, profile_id: Optional[str]) -> OrganisationProfile:
    p = get_or_404(db, OrganisationProfile, profile_id) if profile_id else db.scalar(
        select(OrganisationProfile).order_by(OrganisationProfile.is_default.desc(), OrganisationProfile.organisation_name).limit(1))
    if p is None:
        raise AppError(422, "NO_PROFILE", "Buat profil organisasi terlebih dahulu")
    return p


def _profile_value(p: OrganisationProfile, field: str) -> list[str]:
    """Nilai atribut profil sebagai daftar teks. 'attributes.produk' membaca atribut tambahan (dipisah koma)."""
    v = (p.attributes or {}).get(field.split(".", 1)[1]) if field.startswith("attributes.") else getattr(p, field, None)
    items = v if isinstance(v, list) else str(v).split(",") if v not in (None, "") else []
    return [str(x).strip().lower() for x in items if str(x).strip()]


def evaluate_criteria(db: Session, p: OrganisationProfile, document_id) -> Optional[tuple[str, str, list[str]]]:
    """Mesin kriteria: kriteria khusus dokumen didahulukan, lalu prioritas terkecil. Kriteria pertama yang cocok menentukan SARAN."""
    rows = db.scalars(select(ApplicabilityCriterion).where(
        ApplicabilityCriterion.is_active.is_(True),
        (ApplicabilityCriterion.document_id == document_id) | ApplicabilityCriterion.document_id.is_(None))
        .order_by(ApplicabilityCriterion.document_id.is_(None), ApplicabilityCriterion.priority, ApplicabilityCriterion.created_at)).all()
    for c in rows:
        have, want = set(_profile_value(p, c.field)), {str(v).strip().lower() for v in c.values or []}
        ok = {"IN": bool(have & want), "CONTAINS_ANY": any(w in h for w in want for h in have),
              "NOT_IN": not have & want, "EXISTS": bool(have)}[c.operator]
        if ok:
            return c.outcome, f"Kriteria '{c.name}' terpenuhi ({c.field} {c.operator} {', '.join(c.values or []) or '-'})", [f"CRITERION:{c.name}"]
    return None


def suggest_applicability(db: Session, profile: OrganisationProfile, dv: DocumentVersion) -> tuple[str, str, list[str]]:
    """Saran transparan dengan reason code. Label POPULATION terkonfirmasi mengungguli kata kunci judul."""
    doc = db.get(Document, dv.document_id)
    codes: list[str] = []
    pops = db.scalars(select(TaxonomyLabel.value).where(TaxonomyLabel.document_id == doc.id,
                                                        TaxonomyLabel.dimension == "POPULATION",
                                                        TaxonomyLabel.state == "CONFIRMED")).all()
    targets: set[str] = set()
    if pops:
        for p in pops:
            targets |= POPULATION_TO_ENTITY.get(p, set())
        codes.append(f"LABEL_POPULATION:{','.join(pops)}")
    else:
        title = doc.title_id.lower()
        for kw, ents in ENTITY_RULES.items():
            if kw in title:
                targets |= ents
                codes.append(f"TITLE_KEYWORD:{kw}")
    if doc.status == "REVOKED":
        return ApplicabilityValue.NOT_APPLICABLE.value, "Dokumen berstatus dicabut", codes + ["DOC_REVOKED"]
    if doc.status == "SUPERSEDED":
        return ApplicabilityValue.NOT_APPLICABLE.value, "Dokumen berstatus digantikan", codes + ["DOC_SUPERSEDED"]
    hit = evaluate_criteria(db, profile, doc.id)
    if hit:
        return hit[0], hit[1], codes + hit[2]
    if not targets:
        return (ApplicabilityValue.REQUIRES_FURTHER_REVIEW.value,
                "Populasi teregulasi tidak dapat ditentukan dari label maupun judul", codes + ["NO_POPULATION_MATCH"])
    if profile.entity_type in targets:
        return (ApplicabilityValue.APPLICABLE.value,
                f"Entitas {profile.entity_type} termasuk populasi teregulasi", codes + [f"ENTITY_MATCH:{profile.entity_type}"])
    return (ApplicabilityValue.NOT_APPLICABLE.value,
            f"Entitas {profile.entity_type} bukan populasi teregulasi ({', '.join(sorted(targets))})",
            codes + [f"ENTITY_MISMATCH:{profile.entity_type}"])


def decision_dto(db: Session, d: ApplicabilityDecision, names: dict) -> dict:
    dv = db.get(DocumentVersion, d.target_version_id)
    doc = db.get(Document, dv.document_id)
    cites = []
    for pid in d.cited_provision_version_ids or []:
        lbl = db.scalar(select(Provision.number_label).join(ProvisionVersion, ProvisionVersion.provision_id == Provision.id)
                        .where(ProvisionVersion.id == pid))
        cites.append({"provision_version_id": pid, "number_label": lbl, "canonical_number": doc.canonical_number})
    return {"id": str(d.id), "state": d.state, "decision_value": d.decision_value, "reason": d.reason_text,
            "suggested_value": d.suggested_value, "document": doc.canonical_number, "title": doc.title_id,
            "document_id": str(doc.id), "version_id": str(dv.id), "version_number": dv.version_number,
            "citations": cites, "scope_provision_version_ids": d.scope_provision_version_ids or [],
            "relied_upon_attributes": d.relied_upon_attributes, "maker": names.get(sid(d.maker_id)),
            "maker_id": sid(d.maker_id), "approver": names.get(sid(d.approver_id)),
            "legal_question": d.legal_question, **legal_position_view(db, d.legal_position_id, names),
            "return_reason": d.return_reason,
            "review_owner": names.get(sid(d.review_owner_id)), "review_target_date": iso(d.review_target_date),
            "created_at": iso(d.created_at), "submitted_at": iso(d.submitted_at), "decided_at": iso(d.decided_at),
            "superseded_by": sid(d.superseded_by), "profile_id": str(d.profile_id),
            "profile": db.get(OrganisationProfile, d.profile_id).organisation_name, "last_editor": names.get(sid(d.last_editor_id)),
            "operative_from": iso(dv.effective_date)}


def approved_decision_for(db: Session, dv_id, profile_id, pv_id=None) -> Optional[ApplicabilityDecision]:
    d = db.scalar(select(ApplicabilityDecision).where(ApplicabilityDecision.target_version_id == dv_id,
                                                      ApplicabilityDecision.profile_id == profile_id,
                                                      ApplicabilityDecision.state == "APPROVED")
                  .order_by(ApplicabilityDecision.decided_at.desc().nullslast()))
    return d


@router.get("/profiles", response_model=ResponseWrapper[list])
def list_profiles(db: Session = Depends(get_db), _: AppUser = Depends(require("org_profile", "R"))):
    return ResponseWrapper(data=[{"id": str(p.id), "organisation_name": p.organisation_name, "entity_type": p.entity_type,
                                 "licenses": p.licenses, "business_lines": p.business_lines, "version": p.version,
                                 "attributes": p.attributes or {}, "is_default": p.is_default,
                                 "pending_change": bool(db.scalar(select(OrganisationProfileVersion.id).where(
                                     OrganisationProfileVersion.profile_id == p.id, OrganisationProfileVersion.state == "PENDING_APPROVAL")))}
                                 for p in db.scalars(select(OrganisationProfile).order_by(
                                     OrganisationProfile.is_default.desc(), OrganisationProfile.organisation_name))])


@router.put("/profiles/{pid}", response_model=ResponseWrapper[dict])
def update_profile(pid: str, body: ProfileUpdateIn, db: Session = Depends(get_db),
                   user: AppUser = Depends(require("org_profile", "U"))):
    """Pejabat MENGUSULKAN perubahan profil. Profil baru berlaku setelah disetujui Manajer Kepatuhan; versi lama tetap tersimpan."""
    p = get_or_404(db, OrganisationProfile, pid)
    just = require_text(body.justification, "justification")
    if db.scalar(select(OrganisationProfileVersion.id).where(OrganisationProfileVersion.profile_id == p.id,
                                                             OrganisationProfileVersion.state == "PENDING_APPROVAL")):
        raise AppError(409, "PROFILE_CHANGE_PENDING", "Masih ada usulan perubahan profil yang menunggu persetujuan Manajer")
    changed = sorted(k for k in PROFILE_FIELDS if getattr(body, k) is not None and getattr(body, k) != getattr(p, k))
    if not changed:
        raise AppError(422, "NO_CHANGE", "Tidak ada atribut profil yang berubah")
    v = OrganisationProfileVersion(profile_id=p.id, version=(p.version or 1) + 1, justification=just, changed_fields=changed,
                                   snapshot={**profile_snapshot(p), **{k: getattr(body, k) for k in changed}}, proposed_by=user.id)
    db.add(v)
    db.flush()
    audit(db, user.id, "PROFILE_CHANGE_PROPOSED", "organisation_profile", p.id, before=profile_snapshot(p),
          after={"changed": changed, "version": v.version, "justification": just, "snapshot": v.snapshot})
    submit_for_approval(db, "organisation_profile_version", v.id, "org_profile", [user.id], user.id,
                        f"Perubahan profil {p.organisation_name}", "keberlakuan")
    db.commit()
    return ResponseWrapper(data={"id": str(p.id), "change_id": str(v.id), "version": v.version, "state": v.state})


@router.get("/profiles/{pid}/versions", response_model=ResponseWrapper[list])
def profile_versions(pid: str, db: Session = Depends(get_db), _: AppUser = Depends(require("org_profile", "R"))):
    names = user_names(db)
    return ResponseWrapper(data=[{
        "id": str(v.id), "version": v.version, "state": v.state, "snapshot": v.snapshot, "changed_fields": v.changed_fields,
        "justification": v.justification, "proposed_by": names.get(sid(v.proposed_by)), "proposed_by_id": sid(v.proposed_by),
        "proposed_at": iso(v.proposed_at), "decided_by": names.get(sid(v.decided_by)), "decided_at": iso(v.decided_at),
        "decision_reason": v.decision_reason} for v in db.scalars(select(OrganisationProfileVersion).where(
            OrganisationProfileVersion.profile_id == pid).order_by(OrganisationProfileVersion.version.desc(), OrganisationProfileVersion.proposed_at.desc()))])


@router.post("/profiles/changes/{vid}/decision", response_model=ResponseWrapper[dict])
def decide_profile_change(vid: str, body: DecisionIn, db: Session = Depends(get_db),
                          user: AppUser = Depends(require("org_profile", "A"))):
    """E7.1: setelah disetujui, keputusan APPROVED yang bersandar pada atribut yang berubah menjadi REVIEW_REQUIRED."""
    v = get_or_404(db, OrganisationProfileVersion, vid)
    if v.state != "PENDING_APPROVAL":
        raise AppError(409, "INVALID_STATE", f"Usulan berstatus {v.state}")
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED":
        require_text(body.reason, "reason")
    enforce_maker_checker(user.id, v.proposed_by, None, "organisation_profile_version", v.id)
    p = db.get(OrganisationProfile, v.profile_id)
    v.state, v.decided_by, v.decided_at, v.decision_reason = body.outcome, user.id, now(), body.reason
    flagged = []
    if body.outcome == "APPROVED":
        before, changed = profile_snapshot(p), set(v.changed_fields)
        for k in changed:
            setattr(p, k, v.snapshot[k])
        p.version = v.version
        for d in db.scalars(select(ApplicabilityDecision).where(ApplicabilityDecision.profile_id == p.id,
                                                                ApplicabilityDecision.state == "APPROVED")):
            relied = set((d.relied_upon_attributes or {}).keys())
            # keputusan lama belum mencatat atribut tambahan, jadi perubahannya menandai semua keputusan
            if changed & relied or ("attributes" in changed and "attributes" not in relied):
                d.state = "REVIEW_REQUIRED"
                flagged.append(str(d.id))
                audit(db, user.id, "APPLICABILITY_REVIEW_REQUIRED", "applicability_decision", d.id,
                      after={"reason": "PROFILE_CHANGED", "attributes": sorted(changed)})
        audit(db, user.id, "PROFILE_UPDATED", "organisation_profile", p.id, before=before, object_version=p.version,
              after={"changed": sorted(changed), "version": p.version, "justification": v.justification, "flagged": flagged})
    else:
        audit(db, user.id, "PROFILE_CHANGE_REJECTED", "organisation_profile", p.id, after={"reason": body.reason, "version": v.version})
    db.commit()
    return ResponseWrapper(data={"id": str(p.id), "version": p.version, "state": v.state, "flagged_decisions": flagged})


# ---------- mesin kriteria keberlakuan ----------
@router.get("/applicability-criteria", response_model=ResponseWrapper[list])
def list_criteria(db: Session = Depends(get_db), _: AppUser = Depends(require("applicability", "R"))):
    docs = dict(db.execute(select(Document.id, Document.canonical_number)).all())
    return ResponseWrapper(data=[{"id": str(c.id), "name": c.name, "field": c.field, "operator": c.operator, "values": c.values,
                                  "outcome": c.outcome, "priority": c.priority, "is_active": c.is_active, "document_id": sid(c.document_id),
                                  "document": docs.get(c.document_id), "citation_provision_version_id": sid(c.citation_provision_version_id)}
                                 for c in db.scalars(select(ApplicabilityCriterion).order_by(ApplicabilityCriterion.priority))])


@router.post("/applicability-criteria", response_model=ResponseWrapper[dict])
def create_criterion(body: CriterionIn, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_CREATE)):
    if body.field not in ("entity_type", "licenses", "business_lines") and not body.field.startswith("attributes."):
        raise AppError(422, "BAD_FIELD", "field harus entity_type, licenses, business_lines, atau attributes.<nama>")
    if body.operator != "EXISTS" and not body.values:
        raise AppError(422, "VALUES_REQUIRED", "Isi minimal satu nilai pembanding")
    if body.document_id:
        get_or_404(db, Document, body.document_id)
    if body.citation_provision_version_id:
        require_citations(db, [body.citation_provision_version_id])
    c = ApplicabilityCriterion(**{**body.model_dump(mode="json"), "name": require_text(body.name, "name")}, created_by=user.id)
    db.add(c)
    db.flush()
    audit(db, user.id, "CRITERION_CREATED", "applicability_criterion", c.id, after=body.model_dump(mode="json"))
    db.commit()
    return ResponseWrapper(data={"id": str(c.id)})


@router.post("/applicability-criteria/{cid}/toggle", response_model=ResponseWrapper[dict])
def toggle_criterion(cid: str, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_UPDATE)):
    c = get_or_404(db, ApplicabilityCriterion, cid)
    c.is_active = not c.is_active
    audit(db, user.id, "CRITERION_TOGGLED", "applicability_criterion", c.id, after={"is_active": c.is_active})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "is_active": c.is_active})


@router.get("/applicability", response_model=ResponseWrapper[list])
def list_decisions(state: Optional[str] = None, db: Session = Depends(get_db),
                   _: AppUser = Depends(require("applicability", "R"))):
    names = user_names(db)
    stmt = select(ApplicabilityDecision).order_by(ApplicabilityDecision.created_at.desc())
    if state:
        stmt = stmt.where(ApplicabilityDecision.state == state)
    return ResponseWrapper(data=[decision_dto(db, d, names) for d in db.scalars(stmt)])


@router.post("/applicability/suggest", response_model=ResponseWrapper[dict])
def suggest(body: SuggestIn, db: Session = Depends(get_db), _: AppUser = Depends(OFFICER_CREATE)):
    p, dv = _profile(db, body.profile_id), get_or_404(db, DocumentVersion, body.version_id)
    value, reason, codes = suggest_applicability(db, p, dv)
    return ResponseWrapper(data={"suggested_value": value, "reason": reason, "reason_codes": codes,
                                 "note": "Saran berbasis aturan; keputusan tetap dibuat dan disetujui manusia."})


def _validate_payload(db: Session, dv: DocumentVersion, body) -> None:
    if body.decision_value is not None and body.decision_value not in VALUES:
        raise AppError(422, "BAD_DECISION_VALUE", f"decision_value harus salah satu: {', '.join(sorted(VALUES))}")
    pv_ids = {str(x) for x in db.scalars(select(ProvisionVersion.id).where(ProvisionVersion.document_version_id == dv.id))}
    for pid in (body.cited_provision_version_ids or []) + (body.scope_provision_version_ids or []):
        if pid not in pv_ids:
            raise AppError(422, "CITATION_UNRESOLVED", f"provision_version_id {pid} bukan bagian dari versi ini")


@router.post("/applicability", response_model=ResponseWrapper[dict])
def create_decision(body: DecisionDraftIn, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_CREATE)):
    p, dv = _profile(db, body.profile_id), get_or_404(db, DocumentVersion, body.version_id)
    if dv.state != "PUBLISHED":
        raise AppError(409, "VERSION_NOT_PUBLISHED", "Keberlakuan hanya untuk versi berstatus PUBLISHED")
    _validate_payload(db, dv, body)
    suggested, _, codes = suggest_applicability(db, p, dv)
    d = ApplicabilityDecision(target_version_id=dv.id, profile_id=p.id, decision_value=body.decision_value,
                              reason_text=require_text(body.reason, "reason"), maker_id=user.id, state="IN_ASSESSMENT",
                              relied_upon_attributes=_relied_upon(p), last_editor_id=user.id,
                              cited_provision_version_ids=body.cited_provision_version_ids,
                              scope_provision_version_ids=body.scope_provision_version_ids,
                              review_owner_id=body.review_owner_id, review_target_date=body.review_target_date,
                              suggested_value=suggested)
    db.add(d)
    db.flush()
    audit(db, user.id, "APPLICABILITY_DRAFTED", "applicability_decision", d.id,
          after={"value": d.decision_value, "suggested": suggested, "reason_codes": codes})
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state, "suggested_value": suggested})


def _decision(db: Session, did: str, states: set[str]) -> ApplicabilityDecision:
    d = get_or_404(db, ApplicabilityDecision, did)
    if d.state not in states:
        raise AppError(409, "INVALID_STATE", f"Keputusan berstatus {d.state}")
    return d


@router.patch("/applicability/{did}", response_model=ResponseWrapper[dict])
def edit_decision(did: str, body: DecisionEditIn, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_UPDATE)):
    """Sunting draf. Penyunting terakhir tercatat sehingga tidak dapat menyetujuinya sendiri."""
    d = _decision(db, did, {"IN_ASSESSMENT", "REJECTED_TO_MAKER"})
    _validate_payload(db, db.get(DocumentVersion, d.target_version_id), body)
    sent = {("reason_text" if k == "reason" else k): v for k, v in body.model_dump(exclude_unset=True).items() if v is not None}
    before = {k: (iso(getattr(d, k)) if isinstance(getattr(d, k), date) else sid(getattr(d, k)) if k == "review_owner_id" else getattr(d, k)) for k in sent}
    for k, v in sent.items():
        setattr(d, k, v)
    d.last_editor_id = user.id
    audit(db, user.id, "APPLICABILITY_EDITED", "applicability_decision", d.id, before=before,
          after={k: iso(v) if isinstance(v, date) else v for k, v in sent.items()})
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state})


@router.post("/applicability/{did}/escalate", response_model=ResponseWrapper[dict])
def escalate(did: str, body: QuestionIn, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_UPDATE)):
    d = _decision(db, did, {"IN_ASSESSMENT", "REJECTED_TO_MAKER"})
    d.legal_question, d.state = require_text(body.question, "question"), "PENDING_LEGAL"
    audit(db, user.id, "APPLICABILITY_ESCALATED", "applicability_decision", d.id, after={"question": d.legal_question})
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state})


@router.post("/applicability/{did}/legal-answer", response_model=ResponseWrapper[dict])
def legal_answer(did: str, body: AnswerIn, db: Session = Depends(get_db), user: AppUser = Depends(LEGAL)):
    d = _decision(db, did, {"PENDING_LEGAL"})
    lp = record_legal_position(db, d, "APPLICABILITY", body.answer, body.citation_provision_version_ids, user.id)
    d.state = "IN_ASSESSMENT"
    audit(db, user.id, "APPLICABILITY_LEGAL_POSITION", "applicability_decision", d.id,
          after={"legal_position_id": str(lp.id), "legal_position_version": lp.version,
                 "citation_provision_version_ids": body.citation_provision_version_ids})
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state})


@router.post("/applicability/{did}/submit", response_model=ResponseWrapper[dict])
def submit(did: str, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_UPDATE)):
    d = _decision(db, did, {"IN_ASSESSMENT", "REJECTED_TO_MAKER"})
    if not d.cited_provision_version_ids:
        raise AppError(422, "CITATION_REQUIRED", "Keputusan wajib memuat minimal satu sitasi ketentuan")
    if d.decision_value == "PARTIALLY_APPLICABLE" and not d.scope_provision_version_ids:
        raise AppError(422, "SCOPE_REQUIRED", "PARTIALLY_APPLICABLE mensyaratkan daftar ketentuan yang berlaku")
    if d.decision_value == "REQUIRES_FURTHER_REVIEW" and not (d.review_owner_id and d.review_target_date):
        raise AppError(422, "REVIEW_OWNER_REQUIRED", "REQUIRES_FURTHER_REVIEW mensyaratkan pemilik dan tanggal target")
    d.state, d.submitted_at = "PENDING_APPROVAL", now()
    audit(db, user.id, "APPLICABILITY_SUBMITTED", "applicability_decision", d.id, after={"state": d.state})
    submit_for_approval(db, "applicability_decision", d.id, "applicability", [d.maker_id, d.last_editor_id], user.id,
                        "Keputusan keberlakuan", "keberlakuan")
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state})


@router.post("/applicability/{did}/decision", response_model=ResponseWrapper[dict])
def decide(did: str, body: DecisionIn, db: Session = Depends(get_db), user: AppUser = Depends(MANAGER)):
    """Titik kendali #2: penyetuju ≠ pembuat keputusan (juga CHECK di DB)."""
    d = _decision(db, did, {"PENDING_APPROVAL"})
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED":
        require_text(body.reason, "reason")
    record_approval(db, object_type="applicability_decision", object_id=d.id, control_point=ControlPoint.APPLICABILITY,
                    maker_id=d.maker_id, last_editor_id=d.last_editor_id or d.maker_id, checker_id=user.id, outcome=body.outcome,
                    reason=body.reason, snapshot={"value": d.decision_value, "reason": d.reason_text,
                                                  "relied_upon": d.relied_upon_attributes})
    if body.outcome == "APPROVED":
        require_citations(db, d.cited_provision_version_ids)  # versi bisa ditarik sejak diajukan
        d.state, d.approver_id, d.decided_at = "APPROVED", user.id, now()
        doc = db.get(Document, db.get(DocumentVersion, d.target_version_id).document_id)
        publish(db, "APPLICABILITY_APPROVED", {"decision_id": str(d.id), "document": doc.canonical_number,
                                               "document_version_id": str(d.target_version_id), "decision_value": d.decision_value}, user)
        for old in db.scalars(select(ApplicabilityDecision).where(
                ApplicabilityDecision.target_version_id == d.target_version_id,
                ApplicabilityDecision.profile_id == d.profile_id, ApplicabilityDecision.id != d.id,
                ApplicabilityDecision.state.in_(("APPROVED", "REVIEW_REQUIRED")))):
            old.state, old.superseded_by = "SUPERSEDED", d.id
            audit(db, user.id, "APPLICABILITY_SUPERSEDED", "applicability_decision", old.id, after={"by": str(d.id)})
    else:
        d.state, d.return_reason = "REJECTED_TO_MAKER", body.reason
    audit(db, user.id, f"APPLICABILITY_{body.outcome}", "applicability_decision", d.id, after={"state": d.state})
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state})


@router.post("/applicability/{did}/reopen", response_model=ResponseWrapper[dict])
def reopen(did: str, db: Session = Depends(get_db), user: AppUser = Depends(OFFICER_UPDATE)):
    """REVIEW_REQUIRED → draf baru IN_ASSESSMENT. Keputusan lama tetap catatan resmi sampai draf baru disetujui."""
    old = _decision(db, did, {"REVIEW_REQUIRED"})
    p = db.get(OrganisationProfile, old.profile_id)
    d = ApplicabilityDecision(target_version_id=old.target_version_id, profile_id=old.profile_id,
                              decision_value=old.decision_value, reason_text=old.reason_text, maker_id=user.id,
                              state="IN_ASSESSMENT", cited_provision_version_ids=old.cited_provision_version_ids,
                              scope_provision_version_ids=old.scope_provision_version_ids, suggested_value=old.suggested_value,
                              relied_upon_attributes=_relied_upon(p), last_editor_id=user.id)
    db.add(d)
    db.flush()
    audit(db, user.id, "APPLICABILITY_REOPENED", "applicability_decision", d.id, after={"from": str(old.id)})
    db.commit()
    return ResponseWrapper(data={"id": str(d.id), "state": d.state})