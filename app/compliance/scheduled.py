"""Pekerjaan harian modul kepatuhan. Semuanya idempoten dan tercatat sebagai aktor SYSTEM."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance import services
from app.compliance.common import today
from app.compliance.deadlines import activate_effective_obligations, refresh_occurrences
from app.compliance.evidence_requests import escalate_overdue
from app.compliance.models import Control, Evidence, Finding, RemediationAction
from app.compliance.ownership import escalate_unacknowledged
from app.platform.governance import audit
from app.platform.notify import notify, notify_role


def expire_evidence(db: Session) -> int:
    """Bukti yang masa berlakunya habis → EXPIRED; kontrolnya kembali membutuhkan bukti."""
    n = 0
    for e in db.scalars(select(Evidence).where(Evidence.state == "ACCEPTED", Evidence.valid_until < today())):
        e.state = "EXPIRED"
        audit(db, None, "EVIDENCE_EXPIRED", "evidence", e.id, before={"state": "ACCEPTED"},
              after={"state": "EXPIRED", "valid_until": e.valid_until.isoformat()})
        c = db.get(Control, e.control_id) if e.control_id else None
        notify(db, [c.owner_id if c else e.uploaded_by], "EVIDENCE_EXPIRED", f"Masa berlaku bukti habis: {e.filename}",
               c.title if c else "", link="kontrol-saya", object_type="evidence", object_id=e.id, dedupe_key=f"evexp:{e.id}")
        n += 1
    return n


def escalate_remediation(db: Session) -> int:
    """Tindakan remediasi yang lewat tenggat: ingatkan pemilik dan eskalasi ke Manajer (sekali per tenggat)."""
    n = 0
    for a, f in db.execute(select(RemediationAction, Finding).join(Finding, Finding.id == RemediationAction.finding_id).where(
            RemediationAction.state.in_(("OPEN", "IN_PROGRESS")), RemediationAction.due_date < today())).all():
        key, title = f"act:{a.id}:{a.due_date}", f"Tindakan remediasi lewat tenggat {a.due_date:%d-%m-%Y}"
        body = f"{a.description}\nTemuan: {f.title or f.description[:120]}"
        notify(db, [a.owner_id], "ACTION_OVERDUE", title, body, link=f"temuan/{f.id}", object_type="finding", object_id=f.id, dedupe_key=key)
        if notify_role(db, "finding", "A", "ACTION_ESCALATED", title, body, link=f"temuan/{f.id}", object_type="finding",
                       object_id=f.id, dedupe_key=f"{key}:esc"):
            audit(db, None, "ACTION_OVERDUE_ESCALATED", "remediation_action", a.id, after={"due_date": a.due_date.isoformat()})
            n += 1
    return n


def raise_gap_findings(db: Session) -> int:
    """BR-RCM-003-1: kewajiban aktif tanpa kontrol tidak boleh diam; temuannya dibuat otomatis."""
    created = services.scan_gaps_create_findings(db, None)
    for f in created:
        audit(db, None, "FINDING_AUTO_RAISED", "finding", f.id, after={"source_type": f.source_type})
        notify(db, [f.owner_id], "FINDING_RAISED", f"Temuan baru: {f.title}", f.description, link=f"temuan/{f.id}",
               object_type="finding", object_id=f.id, dedupe_key=f"find:{f.id}")
    return len(created)


def run_daily(db: Session) -> dict:
    out = {"obligations_activated": activate_effective_obligations(db)}
    db.commit()
    for name, fn in (("occurrences", refresh_occurrences), ("evidence_expired", expire_evidence),
                     ("evidence_requests_escalated", escalate_overdue), ("actions_escalated", escalate_remediation),
                     ("ownership_escalated", escalate_unacknowledged), ("gap_findings", raise_gap_findings)):
        out[name] = fn(db)
        db.commit()
    return out
