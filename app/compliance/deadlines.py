"""FR-AOM-008: kemunculan (tenggat) kewajiban aktif, daftar pengecualian, dan pengaktifan kewajiban saat peraturannya berlaku."""
import re
import uuid
from datetime import date, timedelta
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, require_text, sid, today, user_names
from app.compliance.models import Evidence, Obligation, ObligationControlMap, ObligationOccurrence
from app.compliance.obligation_schema import ABS_DATE, MONTHS, WINDOW
from app.platform.config_service import get_value
from app.platform.governance import audit
from app.platform.models import AppUser
from app.platform.notify import notify, notify_role
from app.platform.permissions import ensure_owner, own_only, require
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AppRole

router = APIRouter(prefix="/api/v1/compliance", tags=["deadlines"])
HORIZON_DAYS = 366
STEP = {"MONTHLY": 1, "QUARTERLY": 3, "SEMI_ANNUAL": 6, "ANNUAL": 12}
DAY_OF_MONTH = re.compile(r"tanggal\s+(\d{1,2})\b(?!\s+(?:" + "|".join(MONTHS) + "))", re.I)
OPEN = ("UPCOMING", "DUE", "OVERDUE")


def _month_start(d: date, add: int = 0) -> date:
    i = d.year * 12 + d.month - 1 + add
    return date(i // 12, i % 12 + 1, 1)


def _add_working_days(d: date, n: int) -> date:
    while n > 0:
        d += timedelta(days=1)
        n -= d.weekday() < 5
    return d


def _offset(end: date, amount: int, unit: str) -> date:
    unit = unit.lower()
    if unit == "hari kerja":
        return _add_working_days(end, amount)
    if unit.startswith("hari"):
        return end + timedelta(days=amount)
    if unit == "minggu":
        return end + timedelta(weeks=amount)
    if unit == "bulan":
        return _month_start(end, amount + 1) - timedelta(days=1)
    return end


def compute(ob: Obligation, start: date, end: date) -> list[tuple[date, str, list[str]]]:
    """Kemunculan antara start dan end: [(jatuh tempo, periode, penanda)]. Berbasis peristiwa/kontinu → tidak ada tanggal."""
    if ob.deadline_type == "ABSOLUTE_DATE" and ob.deadline_date:
        return [(ob.deadline_date, f"Tenggat {ob.deadline_date.isoformat()}", [])]
    if ob.deadline_type in ("RELATIVE_TO_EVENT", "NONE") or ob.frequency not in STEP:
        return []  # DAILY & CONTINUOUS dipantau lewat kontrol, bukan ratusan tanggal
    expr, step = ob.deadline_expression or "", STEP[ob.frequency]
    fixed, day, win = ABS_DATE.search(expr), DAY_OF_MONTH.search(expr), WINDOW.search(expr)
    counted = bool(re.search(r"paling\s+sedikit|kali\s+dalam", expr, re.I))  # "paling sedikit 1 kali dalam 1 tahun" bukan rentang
    out, cur = [], date(start.year - 1, 1, 1)
    while cur <= end:
        nxt = _month_start(cur, step)
        last, flags = nxt - timedelta(days=1), []
        if ob.frequency == "ANNUAL" and fixed:
            due = date(nxt.year, MONTHS[fixed.group(2).lower()], min(int(fixed.group(1)), 28 if fixed.group(2).lower() == "februari" else 31))
        elif day and not counted:
            d = int(day.group(1))
            due = min(nxt + timedelta(days=d - 1), _month_start(nxt, 1) - timedelta(days=1))
        elif win and not counted and win.group(2).lower() not in ("jam", "tahun"):
            due = _offset(last, int(win.group(1)), win.group(2))
            if win.group(2).lower() == "hari kerja":
                flags.append("LIBUR_NASIONAL_BELUM_DIHITUNG")
        else:
            due = last
        label = {1: f"{cur:%m-%Y}", 3: f"Triwulan {(cur.month - 1) // 3 + 1} {cur.year}",
                 6: f"Semester {(cur.month - 1) // 6 + 1} {cur.year}", 12: f"Tahun {cur.year}"}[step]
        if start <= due <= end and (ob.effective_date is None or last >= ob.effective_date) \
                and (ob.sunset_date is None or cur <= ob.sunset_date):
            out.append((due, label, flags))
        cur = nxt
    return out


def generate_for(db: Session, ob: Obligation) -> int:
    """Buat kemunculan 12 bulan ke depan (idempoten). Hanya untuk kewajiban ACTIVE (BR-AOM-008-2)."""
    if ob.state != "ACTIVE":
        return 0
    have = set(db.scalars(select(ObligationOccurrence.due_date).where(ObligationOccurrence.obligation_id == ob.id)))
    n = 0
    for due, label, flags in compute(ob, today(), today() + timedelta(days=HORIZON_DAYS)):
        if due in have:
            continue
        occ = ObligationOccurrence(obligation_id=ob.id, due_date=due, period_label=label, flags=flags)
        db.add(occ)
        db.flush()
        audit(db, None, "OCCURRENCE_GENERATED", "obligation_occurrence", occ.id,
              after={"obligation_id": str(ob.id), "due_date": due.isoformat(), "period": label})
        n += 1
    return n


def refresh_occurrences(db: Session) -> dict:
    """Pekerjaan harian: lengkapi kemunculan, perbarui status DUE/OVERDUE, kirim pengingat dan eskalasi."""
    out = {"generated": 0, "due": 0, "overdue": 0}
    for ob in db.scalars(select(Obligation).where(Obligation.state == "ACTIVE")):
        out["generated"] += generate_for(db, ob)
    soon = today() + timedelta(days=int(get_value(db, "obligation.reminder_days")))
    rows = db.execute(select(ObligationOccurrence, Obligation).join(Obligation, Obligation.id == ObligationOccurrence.obligation_id)
                      .where(ObligationOccurrence.status.in_(OPEN), ObligationOccurrence.due_date <= soon)).all()
    for occ, ob in rows:
        new = "OVERDUE" if occ.due_date < today() else "DUE"
        text = (ob.plain_language_summary or ob.original_text)[:200]
        if occ.status != new:
            occ.status = new
            if new == "OVERDUE":
                audit(db, None, "OCCURRENCE_OVERDUE", "obligation_occurrence", occ.id, after={"due_date": occ.due_date.isoformat()})
                notify_role(db, "obligation", "A", "OBLIGATION_OVERDUE", f"Kewajiban lewat tenggat {occ.due_date:%d-%m-%Y}", text,
                            link="tenggat", object_type="obligation", object_id=ob.id, dedupe_key=f"occ-esc:{occ.id}")
        out["overdue" if new == "OVERDUE" else "due"] += 1
        notify(db, [ob.owner_id], f"OBLIGATION_{new}",
               f"Kewajiban {'lewat tenggat' if new == 'OVERDUE' else 'segera jatuh tempo'}: {occ.due_date:%d-%m-%Y}", text,
               link="tenggat", object_type="obligation", object_id=ob.id, dedupe_key=f"occ:{occ.id}:{new}")
    return out


def activate_effective_obligations(db: Session) -> int:
    """PENDING_EFFECTIVE → ACTIVE saat tanggal berlaku tiba (E7.3)."""
    from app.platform.events import publish
    n = 0
    for ob in db.scalars(select(Obligation).where(Obligation.state == "PENDING_EFFECTIVE", Obligation.effective_date <= today())):
        ob.state = "ACTIVE"
        audit(db, None, "OBLIGATION_ACTIVATED", "obligation", ob.id, before={"state": "PENDING_EFFECTIVE"},
              after={"state": "ACTIVE", "effective_date": iso(ob.effective_date)})
        publish(db, "OBLIGATION_ACTIVATED", {"obligation_id": str(ob.id)})
        n += 1
    return n


class OccurrenceDecisionIn(BaseModel):
    status: Literal["MET", "NOT_MET"]
    evidence_id: Optional[uuid.UUID] = None
    note: Optional[str] = None


@router.get("/occurrences", response_model=ResponseWrapper[dict])
def list_occurrences(status: Optional[str] = None, days: int = 90, db: Session = Depends(get_db),
                     user: AppUser = Depends(require("obligation", "R"))):
    """Tenggat mendatang/terlambat + dua daftar pengecualian: tenggat tak terurai dan kewajiban berbasis peristiwa."""
    from app.compliance.findings import _citation
    names = user_names(db)
    own = own_only(user, "obligation", "R")
    stmt = (select(ObligationOccurrence, Obligation).join(Obligation, Obligation.id == ObligationOccurrence.obligation_id)
            .where(ObligationOccurrence.due_date <= today() + timedelta(days=min(max(days, 1), 400)))
            .order_by(ObligationOccurrence.due_date))
    stmt = stmt.where(ObligationOccurrence.status == status) if status else stmt.where(ObligationOccurrence.status.in_(OPEN))
    base = select(Obligation).where(Obligation.state == "ACTIVE")
    if own:
        stmt, base = stmt.where(Obligation.owner_id == user.id), base.where(Obligation.owner_id == user.id)
    brief = lambda o: {"obligation_id": str(o.id), "summary": o.plain_language_summary, "owner": names.get(sid(o.owner_id)),  # noqa: E731
                       "owner_id": sid(o.owner_id), "citation": _citation(db, o), "deadline_expression": o.deadline_expression}
    active = db.scalars(base).all()
    return ResponseWrapper(data={
        "occurrences": [{"id": str(c.id), "due_date": iso(c.due_date), "period": c.period_label, "status": c.status,
                         "flags": c.flags or [], "note": c.note, "evidence_id": sid(c.evidence_id), **brief(o)}
                        for c, o in db.execute(stmt.limit(500)).all()],
        "unparsed": [brief(o) for o in active if "DEADLINE_UNPARSED" in (o.flags or [])],
        "event_driven": [{**brief(o), "trigger_condition": o.trigger_condition, "response_window": o.response_window}
                         for o in active if o.deadline_type == "RELATIVE_TO_EVENT"]})


@router.post("/occurrences/{oid}/decision", response_model=ResponseWrapper[dict])
def decide_occurrence(oid: str, body: OccurrenceDecisionIn, db: Session = Depends(get_db),
                      user: AppUser = Depends(require("obligation", "U", only=[AppRole.COMPLIANCE_OFFICER]))):
    """Pejabat menandai kemunculan terpenuhi (wajib menunjuk bukti yang sudah diterima) atau tidak terpenuhi (alasan wajib)."""
    occ = get_or_404(db, ObligationOccurrence, oid)
    if occ.status not in OPEN:
        raise AppError(409, "INVALID_STATE", f"Kemunculan sudah berstatus {occ.status}")
    if body.status == "MET":
        ev = get_or_404(db, Evidence, body.evidence_id) if body.evidence_id else None
        if ev is None or ev.state != "ACCEPTED":
            raise AppError(422, "EVIDENCE_REQUIRED", "Kemunculan terpenuhi harus menunjuk bukti berstatus DITERIMA")
        if not db.get(ObligationControlMap, (occ.obligation_id, ev.control_id)):
            raise AppError(422, "EVIDENCE_UNRELATED", "Bukti harus berasal dari kontrol yang terpetakan ke kewajiban ini")
        occ.evidence_id = ev.id
    else:
        require_text(body.note, "note")
    before = {"status": occ.status}
    occ.status, occ.note, occ.decided_by, occ.decided_at = body.status, body.note, user.id, now()
    audit(db, user.id, f"OCCURRENCE_{body.status}", "obligation_occurrence", occ.id, before=before,
          after={"status": occ.status, "evidence_id": sid(occ.evidence_id), "reason": body.note})
    db.commit()
    return ResponseWrapper(data={"id": str(occ.id), "status": occ.status})


@router.get("/obligations/{ob_id}/occurrences", response_model=ResponseWrapper[list])
def obligation_occurrences(ob_id: str, db: Session = Depends(get_db), user: AppUser = Depends(require("obligation", "R"))):
    ob = get_or_404(db, Obligation, ob_id)
    ensure_owner(user, "obligation", "R", ob.owner_id, "kewajiban ini")
    return ResponseWrapper(data=[{"id": str(c.id), "due_date": iso(c.due_date), "period": c.period_label, "status": c.status,
                                  "flags": c.flags or [], "note": c.note} for c in db.scalars(
        select(ObligationOccurrence).where(ObligationOccurrence.obligation_id == ob.id).order_by(ObligationOccurrence.due_date))])
