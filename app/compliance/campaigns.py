"""FR-CAS-001/004: kampanye asesmen. PLANNED → IN_PROGRESS → PENDING_SIGNOFF → SIGNED_OFF (dikembalikan → UNDER_REVIEW).

Ruang lingkup diresolusi menjadi daftar kontrol konkret beserta versi dasar tiap kewajiban, lalu dibekukan saat kampanye
dimulai. Kampanye bersign-off imutabel (trigger DB); membukanya kembali menciptakan siklus baru."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, require_text, sid, user_names
from app.compliance.models import (Assessment, AssessmentCampaign, Control, Finding, Obligation, ObligationControlMap)
from app.corpus.models import DocumentVersion, ProvisionVersion, TaxonomyLabel
from app.platform.governance import audit, record_approval, submit_for_approval
from app.platform.models import AppUser
from app.platform.notify import notify
from app.platform.permissions import own_only, require
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AssessmentState, AssessmentType, CampaignState as CS, ControlPoint

router = APIRouter(prefix="/api/v1/compliance/campaigns", tags=["campaigns"])
READ = require("assessment_campaign", "R")
CREATE = require("assessment_campaign", "C")
UPDATE = require("assessment_campaign", "U")
SIGN = require("assessment_campaign", "A")
RUNNING = (CS.IN_PROGRESS.value, CS.UNDER_REVIEW.value)


class ScopeIn(BaseModel):
    """Gabungan (union) dari semua saringan. Kosong semua = seluruh kontrol aktif."""
    control_ids: list[str] = []
    obligation_ids: list[str] = []
    document_ids: list[str] = []
    themes: list[str] = []


class CampaignIn(BaseModel):
    name: str
    period_start: date
    period_end: date
    assessment_type: AssessmentType = AssessmentType.BOTH
    scope: ScopeIn = ScopeIn()


class AddControlIn(BaseModel):
    control_id: str
    reason: str


class SignIn(BaseModel):
    outcome: str
    reason: Optional[str] = None


class ReasonIn(BaseModel):
    reason: str


def resolve_scope(db: Session, s: ScopeIn) -> list[Control]:
    """Terjemahkan saringan menjadi daftar kontrol konkret (bukan disimpan sebagai kueri)."""
    alive = Control.lifecycle_state != "RETIRED"
    if not (s.control_ids or s.obligation_ids or s.document_ids or s.themes):
        return db.scalars(select(Control).where(alive, Control.review_state == "APPROVED").order_by(Control.title)).all()
    ids = {str(get_or_404(db, Control, c).id) for c in s.control_ids}
    obs = set(s.obligation_ids)
    docs = set(s.document_ids)
    if s.themes:
        docs |= {str(d) for d in db.scalars(select(TaxonomyLabel.document_id).where(
            TaxonomyLabel.dimension == "THEME", TaxonomyLabel.state == "CONFIRMED", TaxonomyLabel.value.in_(s.themes)))}
    if docs:
        obs |= {str(o) for o in db.scalars(select(Obligation.id).join(
            ProvisionVersion, ProvisionVersion.id == Obligation.primary_citation_id).join(
            DocumentVersion, DocumentVersion.id == ProvisionVersion.document_version_id).where(
            DocumentVersion.document_id.in_(docs), Obligation.state == "ACTIVE"))}
    if obs:
        ids |= {str(c) for c in db.scalars(select(ObligationControlMap.control_id).where(
            ObligationControlMap.obligation_id.in_(obs), ObligationControlMap.state != "RETIRED"))}
    return db.scalars(select(Control).where(Control.id.in_(ids), alive).order_by(Control.title)).all() if ids else []


def _basis(db: Session, control_ids: list[str]) -> dict:
    """Versi dokumen yang menjadi dasar asesmen tiap kewajiban dalam lingkup (assessment_basis_version)."""
    rows = db.execute(select(Obligation.id, DocumentVersion.id, DocumentVersion.version_number).join(
        ObligationControlMap, ObligationControlMap.obligation_id == Obligation.id).join(
        ProvisionVersion, ProvisionVersion.id == Obligation.primary_citation_id).join(
        DocumentVersion, DocumentVersion.id == ProvisionVersion.document_version_id).where(
        ObligationControlMap.control_id.in_(control_ids))).all()
    return {str(o): {"document_version_id": str(v), "version_number": n} for o, v, n in rows}


def _latest(db: Session, c: AssessmentCampaign) -> dict[str, Assessment]:
    out: dict[str, Assessment] = {}
    for a in db.scalars(select(Assessment).where(Assessment.campaign_id == c.id).order_by(Assessment.assessed_at)):
        out[str(a.control_id)] = a
    return out


def _unconcluded(db: Session, c: AssessmentCampaign, latest: dict) -> list[str]:
    ids = [i for i in c.resolved_control_ids if i not in latest]
    return [db.get(Control, i).title for i in ids]


def _dto(db: Session, c: AssessmentCampaign, names: dict, full: bool = False) -> dict:
    latest = _latest(db, c)
    d = {"id": str(c.id), "name": c.name, "period_start": iso(c.period_start), "period_end": iso(c.period_end),
         "assessment_type": c.assessment_type, "state": c.state, "cycle": c.cycle, "reopened_from": sid(c.reopened_from),
         "scope_definition": c.scope_definition, "controls_total": len(c.resolved_control_ids or []),
         "controls_concluded": sum(1 for i in c.resolved_control_ids or [] if i in latest),
         "created_by": names.get(sid(c.created_by)), "created_at": iso(c.created_at), "started_at": iso(c.started_at),
         "submitted_by": names.get(sid(c.submitted_by)), "submitted_at": iso(c.submitted_at), "signed_off_by": names.get(sid(c.signed_off_by)),
         "signed_off_at": iso(c.signed_off_at), "returned_reason": c.returned_reason}
    if full:
        d["controls"] = []
        for i in c.resolved_control_ids or []:
            ctl, a = db.get(Control, i), latest.get(i)
            d["controls"].append({"id": i, "title": ctl.title, "owner": names.get(sid(ctl.owner_id)), "owner_id": sid(ctl.owner_id),
                                  "assessment_id": sid(a.id) if a else None, "design_result": a.design_result if a else None,
                                  "operating_result": a.operating_result if a else None, "assessment_state": a.state if a else None,
                                  "assessed_by": names.get(sid(a.assessed_by)) if a else None})
        d.update(basis_versions=c.basis_versions, scope_changes=c.scope_changes, summary_snapshot=c.summary_snapshot)
    return d


def running_campaign_for(db: Session, control_id) -> Optional[AssessmentCampaign]:
    """Kampanye berjalan yang mencakup kontrol ini; asesmen baru otomatis tertaut ke sana."""
    return db.scalar(select(AssessmentCampaign).where(
        AssessmentCampaign.state.in_(RUNNING), AssessmentCampaign.resolved_control_ids.contains([str(control_id)]))
        .order_by(AssessmentCampaign.started_at.desc()).limit(1))


@router.get("", response_model=ResponseWrapper[list])
def list_campaigns(db: Session = Depends(get_db), user: AppUser = Depends(READ)):
    names = user_names(db)
    rows = db.scalars(select(AssessmentCampaign).order_by(AssessmentCampaign.created_at.desc())).all()
    if own_only(user, "control_library", "R"):  # Pemilik Kontrol hanya melihat kampanye yang memuat kontrolnya
        mine = {str(i) for i in db.scalars(select(Control.id).where(Control.owner_id == user.id))}
        rows = [c for c in rows if mine & set(c.resolved_control_ids or [])]
    return ResponseWrapper(data=[_dto(db, c, names) for c in rows])


@router.get("/{cid}", response_model=ResponseWrapper[dict])
def campaign_detail(cid: str, db: Session = Depends(get_db), user: AppUser = Depends(READ)):
    c = get_or_404(db, AssessmentCampaign, cid)
    d = _dto(db, c, user_names(db), full=True)
    if own_only(user, "control_library", "R"):
        d["controls"] = [x for x in d["controls"] if x["owner_id"] == str(user.id)]
        if not d["controls"]:
            raise AppError(403, "OUT_OF_SCOPE", "Kampanye ini tidak memuat kontrol Anda")
        d["summary_snapshot"] = None
    return ResponseWrapper(data=d)


@router.post("", response_model=ResponseWrapper[dict])
def create_campaign(body: CampaignIn, db: Session = Depends(get_db), user: AppUser = Depends(CREATE)):
    name = require_text(body.name, "name")
    if body.period_end < body.period_start:
        raise AppError(422, "INVALID_PERIOD", "Akhir periode mendahului awalnya")
    controls = resolve_scope(db, body.scope)
    if not controls:
        raise AppError(422, "EMPTY_SCOPE", "Ruang lingkup tidak menghasilkan satu kontrol pun; perluas pilihan kontrol, "
                       "kewajiban, tema, atau dokumennya")
    ids = [str(c.id) for c in controls]
    c = AssessmentCampaign(name=name, period_start=body.period_start, period_end=body.period_end,
                           assessment_type=body.assessment_type.value, scope_definition=body.scope.model_dump(),
                           resolved_control_ids=ids, basis_versions=_basis(db, ids), created_by=user.id)
    db.add(c)
    db.flush()
    audit(db, user.id, "CAMPAIGN_CREATED", "assessment_campaign", c.id, after={"name": name, "type": c.assessment_type})
    audit(db, user.id, "CAMPAIGN_SCOPE_RESOLVED", "assessment_campaign", c.id, after={"control_ids": ids})
    db.commit()
    return ResponseWrapper(data=_dto(db, c, user_names(db), full=True))


@router.post("/{cid}/start", response_model=ResponseWrapper[dict])
def start_campaign(cid: str, db: Session = Depends(get_db), user: AppUser = Depends(UPDATE)):
    c = get_or_404(db, AssessmentCampaign, cid)
    if c.state != CS.PLANNED.value:
        raise AppError(409, "INVALID_STATE", f"Kampanye berstatus {c.state}, bukan PLANNED")
    controls = [db.get(Control, i) for i in c.resolved_control_ids]
    unowned = [x.title for x in controls if x.owner_id is None]
    if unowned:
        audit(db, user.id, "CAMPAIGN_BLOCKED_UNOWNED_CONTROL", "assessment_campaign", c.id, after={"controls": unowned})
        db.commit()
        raise AppError(409, "UNOWNED_CONTROL", f"Kontrol tanpa pemilik: {', '.join(unowned[:10])}", {"controls": unowned})
    c.basis_versions = _basis(db, c.resolved_control_ids)  # dibekukan pada saat kampanye dimulai (BR-CAS-001-1)
    c.state, c.started_at = CS.IN_PROGRESS.value, now()
    audit(db, user.id, "CAMPAIGN_STARTED", "assessment_campaign", c.id, before={"state": "PLANNED"},
          after={"state": c.state, "basis_versions": c.basis_versions})
    notify(db, {x.owner_id for x in controls}, "CAMPAIGN_STARTED", f"Kampanye asesmen dimulai: {c.name}",
           f"Periode {c.period_start:%d-%m-%Y} s.d. {c.period_end:%d-%m-%Y}. Siapkan bukti kontrol Anda.", link=f"kampanye/{c.id}",
           object_type="assessment_campaign", object_id=c.id, dedupe_key=f"camp:{c.id}")
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state})


@router.post("/{cid}/controls", response_model=ResponseWrapper[dict])
def add_control(cid: str, body: AddControlIn, db: Session = Depends(get_db), user: AppUser = Depends(UPDATE)):
    """Perubahan lingkup setelah berjalan selalu tercatat beserta alasannya, bukan suntingan diam-diam."""
    c = get_or_404(db, AssessmentCampaign, cid)
    if c.state not in (CS.PLANNED.value, *RUNNING):
        raise AppError(409, "CAMPAIGN_IMMUTABLE", f"Lingkup kampanye berstatus {c.state} tidak dapat diubah")
    ctl, reason = get_or_404(db, Control, body.control_id), require_text(body.reason, "reason")
    if str(ctl.id) in c.resolved_control_ids:
        raise AppError(409, "ALREADY_IN_SCOPE", "Kontrol sudah termasuk ruang lingkup")
    if ctl.owner_id is None:
        raise AppError(409, "UNOWNED_CONTROL", f"Kontrol '{ctl.title}' belum memiliki pemilik")
    c.resolved_control_ids = [*c.resolved_control_ids, str(ctl.id)]
    c.basis_versions = {**_basis(db, [str(ctl.id)]), **c.basis_versions}  # versi dasar yang sudah beku tidak ditimpa
    c.scope_changes = [*(c.scope_changes or []), {"control_id": str(ctl.id), "by": user.username, "at": now().isoformat(), "reason": reason}]
    audit(db, user.id, "CAMPAIGN_SCOPE_CHANGED", "assessment_campaign", c.id, after={"added_control_id": str(ctl.id), "reason": reason})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "controls_total": len(c.resolved_control_ids)})


@router.post("/{cid}/submit", response_model=ResponseWrapper[dict])
def submit_campaign(cid: str, db: Session = Depends(get_db), user: AppUser = Depends(UPDATE)):
    c = get_or_404(db, AssessmentCampaign, cid)
    if c.state not in RUNNING:
        raise AppError(409, "INVALID_STATE", f"Kampanye berstatus {c.state} tidak dapat diajukan")
    latest = _latest(db, c)
    missing = _unconcluded(db, c, latest)
    if missing:
        raise AppError(409, "CONTROLS_NOT_CONCLUDED", f"Kontrol belum disimpulkan: {', '.join(missing[:10])}", {"controls": missing})
    results: dict[str, int] = {}
    for a in latest.values():
        key = a.design_result if c.assessment_type == "DESIGN_ONLY" else a.operating_result
        results[key] = results.get(key, 0) + 1
    findings = db.scalars(select(Finding).where(Finding.assessment_id.in_([a.id for a in latest.values()]))).all()
    c.summary_snapshot = {"controls": len(latest), "results": results,
                          "findings": [{"id": str(f.id), "title": f.title, "severity": f.severity, "state": f.state} for f in findings],
                          "basis_versions": c.basis_versions}
    c.state, c.submitted_by, c.submitted_at, c.returned_reason = CS.PENDING_SIGNOFF.value, user.id, now(), None
    makers = {str(a.assessed_by) for a in latest.values()} | {str(user.id)}
    submit_for_approval(db, "assessment_campaign", c.id, "assessment_campaign", makers, user.id, f"Kampanye {c.name}", f"kampanye/{c.id}")
    audit(db, user.id, "CAMPAIGN_SUBMITTED_FOR_SIGNOFF", "assessment_campaign", c.id, after={"state": c.state, "results": results})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state, "summary": c.summary_snapshot})


@router.post("/{cid}/signoff", response_model=ResponseWrapper[dict])
def signoff_campaign(cid: str, body: SignIn, db: Session = Depends(get_db), user: AppUser = Depends(SIGN)):
    """Penandatangan ≠ setiap penilai pada kampanye (BR-CAS-004-1). Asesmen di dalamnya ikut disahkan."""
    c = get_or_404(db, AssessmentCampaign, cid)
    if c.state != CS.PENDING_SIGNOFF.value:
        raise AppError(409, "INVALID_STATE", f"Kampanye berstatus {c.state}, bukan PENDING_SIGNOFF")
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED":
        require_text(body.reason, "reason")
    latest = _latest(db, c)
    if str(user.id) in {str(a.assessed_by) for a in latest.values()}:
        raise AppError(403, "SOD_VIOLATION", "Penilai pada kampanye ini tidak boleh menandatanganinya")
    record_approval(db, object_type="assessment_campaign", object_id=c.id, control_point=ControlPoint.ASSESSMENT_SIGNOFF,
                    maker_id=c.submitted_by, last_editor_id=c.submitted_by, checker_id=user.id, outcome=body.outcome,
                    reason=body.reason, snapshot={"summary": c.summary_snapshot})
    if body.outcome == "APPROVED":
        for a in latest.values():
            if a.state == AssessmentState.SIGNED_OFF.value:
                continue
            record_approval(db, object_type="assessment", object_id=a.id, control_point=ControlPoint.ASSESSMENT_SIGNOFF,
                            maker_id=a.assessed_by, last_editor_id=a.submitted_by or a.assessed_by, checker_id=user.id,
                            outcome="APPROVED", reason=f"Kampanye {c.name}",
                            snapshot={"design_result": a.design_result, "operating_result": a.operating_result})
            a.submitted_by, a.submitted_at = a.submitted_by or c.submitted_by, a.submitted_at or c.submitted_at
            a.signed_off_by, a.signed_off_at, a.state = user.id, now(), AssessmentState.SIGNED_OFF.value
            db.get(Control, a.control_id).source_changed = False
            audit(db, user.id, "ASSESSMENT_SIGNED_OFF", "assessment", a.id, after={"state": a.state, "campaign_id": str(c.id)})
        c.state, c.signed_off_by, c.signed_off_at = CS.SIGNED_OFF.value, user.id, now()
        audit(db, user.id, "CAMPAIGN_SIGNED_OFF", "assessment_campaign", c.id, after={"state": c.state})
    else:
        c.state, c.returned_reason = CS.UNDER_REVIEW.value, body.reason
        audit(db, user.id, "CAMPAIGN_RETURNED", "assessment_campaign", c.id, after={"state": c.state, "reason": body.reason})
        notify(db, [c.submitted_by], "CAMPAIGN_RETURNED", f"Kampanye dikembalikan: {c.name}", body.reason, link=f"kampanye/{c.id}",
               object_type="assessment_campaign", object_id=c.id)
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state})


@router.post("/{cid}/reopen", response_model=ResponseWrapper[dict])
def reopen_campaign(cid: str, body: ReasonIn, db: Session = Depends(get_db), user: AppUser = Depends(CREATE)):
    """Informasi baru setelah sign-off → siklus baru; siklus lama dan kesimpulannya tetap utuh."""
    old, reason = get_or_404(db, AssessmentCampaign, cid), require_text(body.reason, "reason")
    if old.state != CS.SIGNED_OFF.value:
        raise AppError(409, "INVALID_STATE", "Hanya kampanye bersign-off yang dapat dibuka kembali")
    c = AssessmentCampaign(name=old.name, period_start=old.period_start, period_end=old.period_end, assessment_type=old.assessment_type,
                           scope_definition=old.scope_definition, resolved_control_ids=old.resolved_control_ids,
                           basis_versions=_basis(db, old.resolved_control_ids), cycle=old.cycle + 1, reopened_from=old.id, created_by=user.id)
    db.add(c)
    db.flush()
    audit(db, user.id, "CAMPAIGN_REOPENED", "assessment_campaign", c.id, after={"reopened_from": str(old.id), "cycle": c.cycle, "reason": reason})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state, "cycle": c.cycle})
