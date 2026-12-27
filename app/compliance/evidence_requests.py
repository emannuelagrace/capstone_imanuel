"""FR-EVR-001: permintaan bukti berpemilik dan bertenggat, eskalasi keterlambatan, serta status UNAVAILABLE (E11.1)."""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, require_text, sid, today, user_names
from app.compliance.models import (AssessmentCampaign, Control, Evidence, EvidenceRequest, Finding, ObligationControlMap,
                                   ObligationOccurrence)
from app.compliance.ownership import _regulatory_basis
from app.platform.config_service import window_days
from app.platform.governance import audit
from app.platform.models import AppUser
from app.platform.notify import notify, notify_role
from app.platform.permissions import require
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AppRole, FindingSource

router = APIRouter(prefix="/api/v1/compliance/evidence-requests", tags=["evidence-requests"])
READ = require("evidence_request", "R")
CREATE = require("evidence_request", "C")
UPDATE = require("evidence_request", "U")
OPEN = ("REQUESTED", "SUBMITTED")


class RequestIn(BaseModel):
    control_id: str
    description: str
    due_date: date
    expected_type: Optional[str] = None
    period_start: Optional[date] = None
    period_end: Optional[date] = None
    campaign_id: Optional[str] = None
    occurrence_id: Optional[str] = None
    override_reason: Optional[str] = None


class ReasonIn(BaseModel):
    reason: str


def _dto(r: EvidenceRequest, c: Control, names: dict, evidence: list) -> dict:
    return {"id": str(r.id), "control_id": str(r.control_id), "control": c.title, "description": r.description,
            "expected_type": r.expected_type, "period_start": iso(r.period_start), "period_end": iso(r.period_end),
            "owner_id": str(r.owner_id), "owner": names.get(str(r.owner_id)), "due_date": iso(r.due_date), "state": r.state,
            "overdue": r.state == "REQUESTED" and r.due_date < today(), "campaign_id": sid(r.campaign_id),
            "occurrence_id": sid(r.occurrence_id), "override_reason": r.override_reason, "unavailable_reason": r.unavailable_reason,
            "finding_id": sid(r.finding_id), "created_by": names.get(sid(r.created_by)), "created_at": iso(r.created_at),
            "evidence": evidence}


@router.get("", response_model=ResponseWrapper[list])
def list_requests(state: Optional[str] = None, overdue: Optional[bool] = None, db: Session = Depends(get_db),
                  user: AppUser = Depends(READ)):
    stmt = (select(EvidenceRequest, Control).join(Control, Control.id == EvidenceRequest.control_id)
            .order_by(EvidenceRequest.due_date))
    roles = set(user.roles or [user.role])
    if roles == {AppRole.BUSINESS_CONTROL_OWNER.value}:  # Pemilik hanya melihat permintaan untuk dirinya
        stmt = stmt.where(EvidenceRequest.owner_id == user.id)
    if state:
        stmt = stmt.where(EvidenceRequest.state == state)
    rows, names = db.execute(stmt).all(), user_names(db)
    ev: dict = {}
    for e in db.scalars(select(Evidence).where(Evidence.request_id.in_([r.id for r, _ in rows]))):
        ev.setdefault(e.request_id, []).append({"id": str(e.id), "filename": e.filename, "state": e.state,
                                                "review_rationale": e.review_rationale})
    out = [_dto(r, c, names, ev.get(r.id, [])) for r, c in rows]
    return ResponseWrapper(data=[x for x in out if overdue is None or x["overdue"] == overdue])


@router.post("", response_model=ResponseWrapper[dict])
def create_request(body: RequestIn, db: Session = Depends(get_db), user: AppUser = Depends(CREATE)):
    c = get_or_404(db, Control, body.control_id)
    if c.owner_id is None:
        raise AppError(409, "CONTROL_WITHOUT_OWNER", f"Kontrol '{c.title}' belum memiliki pemilik; tetapkan pemiliknya dulu")
    if body.due_date < today():
        raise AppError(422, "DUE_DATE_IN_PAST", "Tanggal jatuh tempo tidak boleh di masa lalu")
    if body.period_start and body.period_end and body.period_end < body.period_start:
        raise AppError(422, "INVALID_PERIOD", "Akhir periode mendahului awalnya")
    expected = (body.expected_type or c.expected_evidence_type or "").strip()
    if not expected:
        raise AppError(422, "EXPECTED_TYPE_REQUIRED", "Isi jenis bukti yang diharapkan, atau lengkapi pada data kontrol")
    twin = db.scalar(select(EvidenceRequest).where(
        EvidenceRequest.control_id == c.id, EvidenceRequest.state.in_(OPEN),
        EvidenceRequest.period_start.is_not_distinct_from(body.period_start),
        EvidenceRequest.period_end.is_not_distinct_from(body.period_end)))
    if twin:
        raise AppError(409, "DUPLICATE_REQUEST", "Permintaan untuk kontrol dan periode ini sudah ada", {"existing_request_id": str(twin.id)})
    override = (body.override_reason or "").strip() or None
    if body.campaign_id:
        camp = get_or_404(db, AssessmentCampaign, body.campaign_id)
        if camp.state not in ("IN_PROGRESS", "UNDER_REVIEW"):
            raise AppError(409, "INVALID_STATE", f"Kampanye berstatus {camp.state}")
        if str(c.id) not in camp.resolved_control_ids:
            raise AppError(422, "NOT_IN_CAMPAIGN", "Kontrol tidak termasuk ruang lingkup kampanye")
        if body.due_date > camp.period_end and not override:
            raise AppError(422, "OVERRIDE_REASON_REQUIRED", f"Jatuh tempo melewati akhir kampanye ({camp.period_end.isoformat()}); isi alasannya")
    if body.occurrence_id:
        occ = get_or_404(db, ObligationOccurrence, body.occurrence_id)
        if not db.get(ObligationControlMap, (occ.obligation_id, c.id)):
            raise AppError(422, "OCCURRENCE_UNRELATED", "Kontrol tidak terpetakan ke kewajiban pada kemunculan ini")
    r = EvidenceRequest(control_id=c.id, campaign_id=body.campaign_id or None, occurrence_id=body.occurrence_id or None,
                        description=require_text(body.description, "description"), expected_type=expected,
                        period_start=body.period_start, period_end=body.period_end, owner_id=c.owner_id, due_date=body.due_date,
                        override_reason=override, created_by=user.id)
    db.add(r)
    db.flush()
    audit(db, user.id, "EVIDENCE_REQUESTED", "evidence_request", r.id,
          after={"control_id": str(c.id), "owner_id": str(r.owner_id), "due_date": r.due_date.isoformat(), "reason": override})
    notify(db, [r.owner_id], "EVIDENCE_REQUESTED", f"Bukti diminta untuk '{c.title}', jatuh tempo {r.due_date:%d-%m-%Y}",
           f"{r.description}\nDasar regulasi:\n{_regulatory_basis(db, 'control', c)}", link="permintaan-bukti",
           object_type="evidence_request", object_id=r.id, dedupe_key=f"evreq:{r.id}")
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state, "owner_id": str(r.owner_id)})


@router.post("/{rid}/unavailable", response_model=ResponseWrapper[dict])
def mark_unavailable(rid: str, body: ReasonIn, db: Session = Depends(get_db),
                     user: AppUser = Depends(require("evidence_upload", "C"))):
    """E11.1: pemilik menyatakan bukti tidak dapat dihasilkan → temuan otomatis, bukan kesenjangan tersembunyi."""
    r = get_or_404(db, EvidenceRequest, rid)
    if str(r.owner_id) != str(user.id) and AppRole.COMPLIANCE_OFFICER.value not in (user.roles or [user.role]):
        raise AppError(403, "OUT_OF_SCOPE", "Permintaan bukti ini bukan milik Anda")
    if r.state != "REQUESTED":
        raise AppError(409, "INVALID_STATE", f"Permintaan berstatus {r.state}")
    reason, c = require_text(body.reason, "reason"), db.get(Control, r.control_id)
    obs = [str(o) for o in db.scalars(select(ObligationControlMap.obligation_id).where(ObligationControlMap.control_id == c.id))]
    f = Finding(obligation_id=obs[0] if obs else None, related_obligation_ids=obs, control_id=c.id, kind="EVIDENCE_GAP",
                source_type=FindingSource.EVIDENCE_GAP.value, severity="HIGH", title=f"Bukti tidak tersedia: {c.title}"[:200],
                description=f"{r.description}. Alasan pemilik: {reason}", owner_id=r.owner_id, raised_by=r.created_by,
                target_closure_date=today() + timedelta(days=window_days(db, "HIGH")))
    db.add(f)
    db.flush()
    r.state, r.unavailable_reason, r.finding_id = "UNAVAILABLE", reason, f.id
    audit(db, user.id, "EVIDENCE_UNAVAILABLE", "evidence_request", r.id, before={"state": "REQUESTED"}, after={"state": r.state, "reason": reason})
    audit(db, None, "FINDING_AUTO_RAISED", "finding", f.id, after={"source_type": f.source_type, "evidence_request_id": str(r.id)})
    notify(db, [r.created_by], "EVIDENCE_UNAVAILABLE", f"Bukti tidak tersedia: {c.title}", reason, link=f"temuan/{f.id}",
           object_type="finding", object_id=f.id)
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state, "finding_id": str(f.id)})


@router.post("/{rid}/cancel", response_model=ResponseWrapper[dict])
def cancel_request(rid: str, body: ReasonIn, db: Session = Depends(get_db), user: AppUser = Depends(UPDATE)):
    r = get_or_404(db, EvidenceRequest, rid)
    if r.state not in OPEN:
        raise AppError(409, "INVALID_STATE", f"Permintaan berstatus {r.state}")
    before = {"state": r.state}
    r.state = "CANCELLED"
    audit(db, user.id, "EVIDENCE_REQUEST_CANCELLED", "evidence_request", r.id, before=before,
          after={"state": r.state, "reason": require_text(body.reason, "reason")})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


def escalate_overdue(db: Session) -> int:
    """BR-EVR-001-3: permintaan lewat jatuh tempo dieskalasi otomatis ke Manajer Kepatuhan (sekali per permintaan)."""
    n = 0
    for r in db.scalars(select(EvidenceRequest).where(EvidenceRequest.state == "REQUESTED", EvidenceRequest.due_date < today(),
                                                      EvidenceRequest.escalated_at.is_(None))):
        c = db.get(Control, r.control_id)
        r.escalated_at = now()
        audit(db, None, "EVIDENCE_REQUEST_OVERDUE", "evidence_request", r.id, after={"due_date": r.due_date.isoformat()})
        audit(db, None, "EVIDENCE_REQUEST_ESCALATED", "evidence_request", r.id)
        title = f"Permintaan bukti lewat tenggat: {c.title}"
        notify(db, [r.owner_id], "EVIDENCE_REQUEST_OVERDUE", title, r.description, link="permintaan-bukti",
               object_type="evidence_request", object_id=r.id, dedupe_key=f"evreq-od:{r.id}")
        notify_role(db, "assessment_conclusion", "A", "EVIDENCE_REQUEST_ESCALATED", title, r.description, link="permintaan-bukti",
                    object_type="evidence_request", object_id=r.id, dedupe_key=f"evreq-esc:{r.id}")
        n += 1
    return n
