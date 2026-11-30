"""Ruang kerja Pemilik Bisnis/Kontrol ("Kontrol saya").

CATATAN RBAC: matriks memberi Pemilik 'RUX (own)' pada remediasi (tanpa C). Endpoint /plan membuat satu
tindakan milik Pemilik sendiri, jadi secara fungsi ini 'C (own)'. Sepakati dengan tim.
"""
from datetime import date, timedelta
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

from app.compliance.models import Control, ControlSelfAssessment, Evidence, Finding, RemediationAction
from app.compliance.common import get_or_404, iso, require_text, today, user_names
from app.compliance.findings import TERMINAL, _set_state, finding_dto, validate_due_date
from app.platform.models import AppUser
from app.platform.permissions import require
from app.shared import vocabularies as V
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.platform.governance import audit

router = APIRouter(prefix="/api/v1/compliance/owner", tags=["owner"])
R = V.AppRole
MINE = require("control_library", "R", only=[R.BUSINESS_CONTROL_OWNER])
PLAN = require("remediation", "U", only=[R.BUSINESS_CONTROL_OWNER])
SELF_ASSESS = require("self_assessment", "C", only=[R.BUSINESS_CONTROL_OWNER])
ANSWERS = {"YES", "PARTIAL", "NO"}

DUE_SOON_DAYS = 7


class PlanIn(BaseModel):
    description: str
    due_date: date
    expected_outcome: Optional[str] = None

class SelfAssessIn(BaseModel):
    design_answer: str       # YES | PARTIAL | NO
    operating_answer: str    # YES | PARTIAL | NO
    comment: Optional[str] = None

def _evidence_status(by_state: dict, signed_result: Optional[str]) -> str:
    if signed_result == "EFFECTIVE" and by_state.get("ACCEPTED"):
        return "EFFECTIVE"
    if by_state.get("SUBMITTED"):
        return "PENDING_REVIEW"
    if by_state.get("ACCEPTED"):
        return "ACCEPTED"
    return "NEEDS_EVIDENCE"


@router.get("/workspace", response_model=ResponseWrapper[dict])
def workspace(db: Session = Depends(get_db), user: AppUser = Depends(MINE)):
    controls = []
    for c in db.scalars(select(Control).where(Control.owner_id == user.id).order_by(Control.title)):
        by_state = {k: int(v) for k, v in db.execute(text(
            "SELECT state, count(*) FROM compliance.evidence WHERE control_id = :c GROUP BY state"),
            {"c": c.id}).all()}
        signed = db.execute(text("""
            SELECT operating_result, signed_off_at::text AS signed_off_at FROM compliance.assessment
            WHERE control_id = :c AND state = 'SIGNED_OFF' ORDER BY assessed_at DESC LIMIT 1"""),
            {"c": c.id}).first()
        obligations = [dict(r._mapping) for r in db.execute(text("""
            SELECT o.id::text AS obligation_id, o.plain_language_summary AS summary,
                   pv.id::text AS provision_version_id, p.number_label, d.canonical_number, dv.version_number
            FROM compliance.obligation_control_map m
            JOIN compliance.obligation o ON o.id = m.obligation_id
            JOIN corpus.provision_version pv ON pv.id = o.primary_citation_id
            JOIN corpus.provision p ON p.id = pv.provision_id
            JOIN corpus.document_version dv ON dv.id = pv.document_version_id
            JOIN corpus.document d ON d.id = dv.document_id
            WHERE m.control_id = :c AND o.state IN ('ACTIVE','REVIEW_REQUIRED')
            ORDER BY d.canonical_number, p.number_label"""), {"c": c.id}).all()]
        # riwayat bukti terbaru: pemilik melihat status tiap bukti dan alasan penolakan, bukan hanya hitungan
        evidence_items = [{"id": str(e.id), "filename": e.filename, "description": e.description, "state": e.state,
                           "uploaded_at": iso(e.uploaded_at), "review_rationale": e.review_rationale}
                          for e in db.scalars(select(Evidence).where(Evidence.control_id == c.id)
                                              .order_by(Evidence.uploaded_at.desc()).limit(5))]
        sa = db.scalars(select(ControlSelfAssessment).where(ControlSelfAssessment.control_id == c.id)
                        .order_by(ControlSelfAssessment.submitted_at.desc()).limit(1)).first()
        controls.append({
            
            "id": str(c.id), "title": c.title, "source_changed": c.source_changed, "obligations": obligations,
            "self_assessment": ({"design_answer": sa.design_answer, "operating_answer": sa.operating_answer,
                                 "comment": sa.comment, "submitted_at": iso(sa.submitted_at)} if sa else None),
            "evidence": {"total": sum(by_state.values()), "accepted": by_state.get("ACCEPTED", 0),
                         "pending": by_state.get("SUBMITTED", 0), "rejected": by_state.get("REJECTED", 0)},
            "evidence_items": evidence_items,
            "status": _evidence_status(by_state, signed.operating_result if signed else None),
            "signed_off_at": signed.signed_off_at if signed else None,
        })
        
        # Kewajiban yang DITETAPKAN kepada pemilik, termasuk yang belum dipetakan ke kontrol
    owned_obligations = [dict(r._mapping) for r in db.execute(text("""
        SELECT o.id::text AS obligation_id, o.plain_language_summary AS summary, o.state, o.deadline_expression AS deadline,
               pv.id::text AS provision_version_id, p.number_label, d.canonical_number, dv.version_number,
               EXISTS (SELECT 1 FROM compliance.obligation_control_map m WHERE m.obligation_id = o.id) AS has_control
        FROM compliance.obligation o
        JOIN corpus.provision_version pv ON pv.id = o.primary_citation_id
        JOIN corpus.provision p ON p.id = pv.provision_id
        JOIN corpus.document_version dv ON dv.id = pv.document_version_id
        JOIN corpus.document d ON d.id = dv.document_id
        WHERE o.owner_id = :u AND o.state IN ('ACTIVE','REVIEW_REQUIRED')
        ORDER BY d.canonical_number, p.number_label"""), {"u": user.id}).all()]

    names = user_names(db)
    own_actions = select(RemediationAction.finding_id).where(RemediationAction.owner_id == user.id)
    stmt = (select(Finding).where(or_(Finding.owner_id == user.id, Finding.id.in_(own_actions)))
            .order_by(Finding.created_at.desc()))
    findings = []
    for f in db.scalars(stmt):
        if f.state in TERMINAL:
            continue
        d = finding_dto(db, f, names)
        live = [a for a in d["actions"] if a["state"] != "CANCELLED"]
        d["needs_plan"] = (str(f.owner_id) == str(user.id) and not live
                           and f.state != V.FindingState.PENDING_CLOSURE_VALIDATION.value)
        findings.append(d)

    # ringkasan untuk banner "perlu perhatian" (eskalasi/overdue terlihat tanpa membuka tiap kartu)
    me, soon_limit = str(user.id), today() + timedelta(days=DUE_SOON_DAYS)
    mine = [a for f in findings for a in f["actions"]
            if a["state"] in ("OPEN", "IN_PROGRESS") and a.get("owner_id") == me]
    summary = {
        "controls": len(controls),
        "needs_evidence": sum(1 for c in controls if c["status"] == "NEEDS_EVIDENCE" or c["source_changed"]),
        "pending_review": sum(1 for c in controls if c["status"] == "PENDING_REVIEW"),
        "open_findings": len(findings),
        "needs_plan": sum(1 for f in findings if f["needs_plan"]),
        "overdue_actions": sum(1 for a in mine if a["overdue"]),
        "due_soon_actions": sum(1 for a in mine if not a["overdue"] and date.fromisoformat(a["due_date"]) <= soon_limit),
                "due_soon_days": DUE_SOON_DAYS,
        "obligations": len(owned_obligations),
        "obligations_without_control": sum(1 for o in owned_obligations if not o["has_control"]),
    }
    return ResponseWrapper(data={"summary": summary, "controls": controls, "findings": findings,
                                 "owned_obligations": owned_obligations})


@router.post("/findings/{fid}/plan", response_model=ResponseWrapper[dict])
def save_plan(fid: str, body: PlanIn, db: Session = Depends(get_db), user: AppUser = Depends(PLAN)):
    f = get_or_404(db, Finding, fid)
    if str(f.owner_id) != str(user.id):
        raise AppError(403, "OUT_OF_SCOPE", "Temuan ini bukan milik Anda")
    if f.state in TERMINAL or f.state == V.FindingState.PENDING_CLOSURE_VALIDATION.value:
        raise AppError(409, "INVALID_STATE", f"Rencana tidak dapat ditambahkan pada temuan berstatus {f.state}")
    validate_due_date(db, f.severity, body.due_date)
    a = RemediationAction(finding_id=f.id, description=require_text(body.description, "description"),
                          expected_outcome=body.expected_outcome, due_date=body.due_date,
                          original_due_date=body.due_date, owner_id=user.id, created_by=user.id)
    db.add(a)
    db.flush()
    audit(db, user.id, "ACTION_PLANNED_BY_OWNER", "remediation_action", a.id,
          after={"finding_id": str(f.id), "owner_id": str(user.id), "due_date": body.due_date.isoformat()})
    if f.state in (V.FindingState.OPEN.value, V.FindingState.REVIEW_REQUIRED.value):
        _set_state(db, f, V.FindingState.ACTION_PLANNED.value, user, "FINDING_ACTION_PLANNED")
    db.commit()
    return ResponseWrapper(data={"id": str(a.id), "finding_state": f.state})

@router.post("/controls/{cid}/self-assessment", response_model=ResponseWrapper[dict])
def submit_self_assessment(cid: str, body: SelfAssessIn, db: Session = Depends(get_db),
                           user: AppUser = Depends(SELF_ASSESS)):
    c = get_or_404(db, Control, cid)
    if str(c.owner_id) != str(user.id):
        raise AppError(403, "OUT_OF_SCOPE", "Kontrol ini bukan milik Anda")
    if body.design_answer not in ANSWERS or body.operating_answer not in ANSWERS:
        raise AppError(422, "VALIDATION_ERROR", "Jawaban harus YES, PARTIAL, atau NO")
    comment = (body.comment or "").strip() or None
    if comment is None and (body.design_answer != "YES" or body.operating_answer != "YES"):
        raise AppError(422, "VALIDATION_ERROR", "Jawaban selain YES wajib disertai keterangan")
    sa = ControlSelfAssessment(control_id=c.id, design_answer=body.design_answer,
                               operating_answer=body.operating_answer, comment=comment, submitted_by=user.id)
    db.add(sa)
    db.flush()
    audit(db, user.id, "SELF_ASSESSMENT_SUBMITTED", "control_self_assessment", sa.id,
          after={"control_id": str(c.id), "design": body.design_answer, "operating": body.operating_answer})
    db.commit()
    return ResponseWrapper(data={"id": str(sa.id)})