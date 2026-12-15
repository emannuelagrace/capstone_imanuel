"""API agen AI: jalankan putaran, status, 'kotak masuk' titik kendali manusia, persetujuan massal.
Persetujuan massal memanggil fungsi endpoint yang SAMA dengan UI biasa, jadi maker-checker/RBAC/trigger DB tetap berlaku."""
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, Depends
from pydantic import BaseModel
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.agent import pipeline
from app.compliance import applicability as A, router as CR
from app.compliance.models import ApplicabilityDecision, Assessment, ComplianceReport, Control, Evidence, Finding, Obligation
from app.corpus import review
from app.corpus.models import Change, DocumentVersion, TaxonomyLabel
from app.corpus.router import publish
from app.platform.governance import audit
from app.platform.models import AppUser
from app.platform.permissions import allows, require
from app.shared.config import settings
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper

router = APIRouter(prefix="/api/v1/agent", tags=["agent"])


class RunIn(BaseModel):
    stages: Optional[list[str]] = None


class BatchIn(BaseModel):
    ids: list[str]
    owner_id: Optional[str] = None


def _bg(run_id: str, stages):
    pipeline.execute_run(run_id, stages)


@router.post("/run", response_model=ResponseWrapper[dict])
def run(body: RunIn, bg: BackgroundTasks, db: Session = Depends(get_db),
        user: AppUser = Depends(require("ingestion", "X"))):
    if not settings.AGENT_ENABLED:
        raise AppError(503, "AGENT_DISABLED", "Agen AI dimatikan (AGENT_ENABLED=false)")
    valid = {n for n, _ in pipeline.STAGES}
    if body.stages and not set(body.stages) <= valid:
        raise AppError(422, "BAD_STAGE", f"Tahap harus salah satu dari: {', '.join(sorted(valid))}")
    rid = pipeline.start_run(db, "MANUAL", user.id)
    bg.add_task(_bg, rid, body.stages)
    return ResponseWrapper(data={"run_id": rid, "status": "RUNNING"})


@router.get("/runs", response_model=ResponseWrapper[list])
def runs(db: Session = Depends(get_db), _: AppUser = Depends(require("dashboard", "R"))):
    rows = db.execute(text("SELECT id::text, trigger, status, started_at, finished_at, result "
                           "FROM platform.agent_run ORDER BY started_at DESC LIMIT 10")).all()
    return ResponseWrapper(data=[{"id": r[0], "trigger": r[1], "status": r[2], "started_at": r[3].isoformat(),
                                  "finished_at": r[4].isoformat() if r[4] else None, "result": r[5]} for r in rows])


def _n(db: Session, model, *where) -> int:
    return db.scalar(select(func.count()).select_from(model).where(*where)) or 0


@router.get("/inbox", response_model=ResponseWrapper[list])
def inbox(db: Session = Depends(get_db), _: AppUser = Depends(require("dashboard", "R"))):
    """Titik kendali manusia yang menunggu setelah AI bekerja."""
    g = [
        ("publish_version", "Versi regulasi menunggu terbit", "REGULATORY_ANALYST", "regulasi", _n(db, DocumentVersion, DocumentVersion.state == "SEGMENTED_DRAFT")),
        ("confirm_label", "Label klasifikasi usulan AI", "REGULATORY_ANALYST", "katalog", _n(db, TaxonomyLabel, TaxonomyLabel.state == "SUGGESTED", TaxonomyLabel.source == "LLM")),
        ("validate_change", "Perubahan menunggu validasi", "REGULATORY_ANALYST", "perubahan", _n(db, Change, Change.review_state.in_(("DETECTED", "IN_REVIEW")))),
        ("approve_applicability", "Keberlakuan menunggu persetujuan", "COMPLIANCE_MANAGER", "keberlakuan", _n(db, ApplicabilityDecision, ApplicabilityDecision.state == "PENDING_APPROVAL")),
        ("applicability_review", "Keberlakuan butuh tinjauan Pejabat", "COMPLIANCE_OFFICER", "keberlakuan", _n(db, ApplicabilityDecision, ApplicabilityDecision.state == "IN_ASSESSMENT")),
        ("validate_obligation", "Draf kewajiban menunggu validasi", "COMPLIANCE_OFFICER", "kewajiban", _n(db, Obligation, Obligation.state == "AI_DRAFT")),
        ("approve_obligation", "Kewajiban menunggu persetujuan", "COMPLIANCE_MANAGER", "kewajiban", _n(db, Obligation, Obligation.state == "PENDING_APPROVAL")),
        ("approve_control", "Kontrol usulan AI menunggu pemilik", "COMPLIANCE_OFFICER", "kontrol", _n(db, Control, Control.review_state == "PROPOSED")),
        ("review_evidence", "Bukti menunggu tinjauan", "COMPLIANCE_OFFICER", "kontrol", _n(db, Evidence, Evidence.state == "SUBMITTED")),
        ("submit_assessment", "Draf asesmen menunggu diajukan", "COMPLIANCE_OFFICER", "asesmen", _n(db, Assessment, Assessment.state == "CONCLUDED")),
        ("signoff_assessment", "Asesmen menunggu sign-off", "COMPLIANCE_MANAGER", "asesmen", _n(db, Assessment, Assessment.state == "PENDING_SIGNOFF")),
        ("close_finding", "Temuan menunggu validasi penutupan", "COMPLIANCE_MANAGER", "temuan", _n(db, Finding, Finding.state == "PENDING_CLOSURE_VALIDATION")),
        ("report_draft", "Draf laporan menunggu ajuan/terbit", "COMPLIANCE_MANAGER", "laporan", _n(db, ComplianceReport, ComplianceReport.state.in_(("DRAFT", "PENDING_APPROVAL")))),
    ]
    return ResponseWrapper(data=[{"key": k, "label": l, "role": r, "route": rt, "count": c} for k, l, r, rt, c in g])


# gerbang -> (kapabilitas, huruf), peran yang dipersempit, fungsi (endpoint yang sama dengan UI biasa)
GATES = {
    "publish_version": (("document_version", "C"), None, lambda db, u, i, b: publish(i, db, u)),
    "confirm_label": (("taxonomy", "U"), None, lambda db, u, i, b: review.confirm_label(i, db, u)),
    "approve_applicability": (("applicability", "A"), None,
                              lambda db, u, i, b: A.decide(i, A.DecisionIn(outcome="APPROVED"), db, u)),
    "validate_obligation": (("obligation", "U"), {"COMPLIANCE_OFFICER"},
                            lambda db, u, i, b: CR.validate(i, CR.ValidateIn(owner_id=b.owner_id), db, u)),
    "approve_obligation": (("obligation", "A"), None,
                           lambda db, u, i, b: CR.decide(i, CR.DecisionIn(outcome="APPROVED"), db, u)),
}


@router.post("/batch/{gate}", response_model=ResponseWrapper[list])
def batch(gate: str, body: BatchIn, db: Session = Depends(get_db), user: AppUser = Depends(require("dashboard", "R"))):
    """Setujui item TERPILIH sekaligus. Draf berkeyakinan rendah ditolak di sini; buka satu per satu."""
    if gate not in GATES:
        raise AppError(404, "UNKNOWN_GATE", f"Gerbang tidak dikenal: {gate}")
    (cap, act), only, fn = GATES[gate]
    roles = set(user.roles or [user.role])
    if not allows(user, cap, act) or (only and not roles & only):
        raise AppError(403, "FORBIDDEN", "Peran Anda tidak berwenang pada gerbang ini")
    if gate == "validate_obligation" and not body.owner_id:
        raise AppError(422, "OWNER_REQUIRED", "Pilih pemilik kewajiban")
    out = []
    for i in body.ids[:50]:
        try:
            ob = db.get(Obligation, i) if gate == "validate_obligation" else None
            if ob and ob.low_confidence:
                raise AppError(422, "LOW_CONFIDENCE_REVIEW_REQUIRED", "Keyakinan rendah: tinjau satu per satu")
            fn(db, user, i, body)
            out.append({"id": i, "ok": True})
        except AppError as e:
            db.rollback()
            out.append({"id": i, "ok": False, "error": e.message})
    return ResponseWrapper(data=out)


@router.post("/controls/approve", response_model=ResponseWrapper[list])
def approve_controls(body: BatchIn, db: Session = Depends(get_db), user: AppUser = Depends(require("control_owner", "U"))):
    """Pejabat menetapkan pemilik + mengesahkan kontrol usulan AI; baru setelah ini kontrol menutup gap."""
    if not body.owner_id:
        raise AppError(422, "OWNER_REQUIRED", "Pilih pemilik kontrol")
    if not db.get(AppUser, body.owner_id):
        raise AppError(404, "NOT_FOUND", "Pemilik tidak ditemukan")
    out = []
    for i in body.ids[:50]:
        c = db.get(Control, i)
        if not c or c.review_state != "PROPOSED":
            out.append({"id": i, "ok": False, "error": "bukan kontrol PROPOSED"})
            continue
        c.owner_id, c.review_state, c.reviewed_by = body.owner_id, "APPROVED", user.id
        audit(db, user.id, "CONTROL_AI_APPROVED", "control", c.id, after={"owner_id": body.owner_id})
        out.append({"id": i, "ok": True})
    db.commit()
    return ResponseWrapper(data=out)