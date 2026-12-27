"""FR-AOM-007 & FR-RCM-004: riwayat kepemilikan berbatas waktu, konfirmasi penerimaan, dan pengesahan Manajer."""
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, require_text, sid, user_names
from app.compliance.models import Control, Obligation, ObligationControlMap, OwnershipHistory
from app.platform.auth import current_user
from app.platform.config_service import get_value
from app.platform.governance import audit, enforce_maker_checker
from app.platform.models import AppUser
from app.platform.notify import notify, notify_role
from app.platform.permissions import require, require_any
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AppRole

router = APIRouter(prefix="/api/v1/compliance", tags=["ownership"])
KIND = {"obligation": Obligation, "control": Control}
ACTION = {"obligation": "OBLIGATION_OWNER", "control": "CONTROL_OWNER"}


def _regulatory_basis(db: Session, kind: str, obj) -> str:
    """Dasar regulasi yang selalu ikut di pemberitahuan (BR-RCM-004-1)."""
    from app.compliance.findings import _citation
    obs = [obj] if kind == "obligation" else db.scalars(select(Obligation).join(
        ObligationControlMap, ObligationControlMap.obligation_id == Obligation.id).where(
        ObligationControlMap.control_id == obj.id)).all()
    parts = []
    for o in obs[:5]:
        c = _citation(db, o)
        parts.append(f"{c['canonical_number']} {c['number_label']}: {(o.plain_language_summary or o.original_text)[:160]}")
    return "\n".join(parts) or "Belum dipetakan ke kewajiban."


def assign_owner(db: Session, kind: str, obj, owner_id, actor_id, reason: Optional[str] = None) -> Optional[OwnershipHistory]:
    """Satu-satunya jalan mengubah pemilik: menutup periode lama, membuka periode baru, memberi tahu keduanya."""
    owner = get_or_404(db, AppUser, owner_id)
    if not owner.is_active:
        raise AppError(422, "OWNER_INACTIVE", "Pemilik harus akun yang aktif")
    cur = db.scalar(select(OwnershipHistory).where(OwnershipHistory.object_type == kind, OwnershipHistory.object_id == obj.id,
                                                   OwnershipHistory.effective_to.is_(None)))
    if cur and str(cur.owner_id) == str(owner.id):
        obj.owner_id = owner.id
        return cur
    previous = cur.owner_id if cur else None
    if cur:
        cur.effective_to = now()
        db.flush()
    obj.owner_id = owner.id
    if kind == "obligation":
        obj.flags = [f for f in (obj.flags or []) if f != "OWNER_VACANT"]
    row = OwnershipHistory(object_type=kind, object_id=obj.id, owner_id=owner.id, assigned_by=actor_id, reassignment_reason=reason)
    db.add(row)
    db.flush()
    title = (obj.plain_language_summary or obj.original_text)[:120] if kind == "obligation" else obj.title
    audit(db, actor_id, f"{ACTION[kind]}_{'REASSIGNED' if previous else 'ASSIGNED'}", kind, obj.id,
          before={"owner_id": sid(previous)}, after={"owner_id": str(owner.id), "ownership_id": str(row.id)}, reason=reason)
    label = "kewajiban" if kind == "obligation" else "kontrol"
    notify(db, [owner.id], "OWNER_ASSIGNED", f"Anda ditetapkan sebagai pemilik {label}: {title}", _regulatory_basis(db, kind, obj),
           link="tenggat", object_type=kind, object_id=obj.id, dedupe_key=f"own:{row.id}")
    if previous:
        notify(db, [previous], "OWNER_REASSIGNED", f"Kepemilikan {label} dialihkan: {title}", reason or "", object_type=kind,
               object_id=obj.id, dedupe_key=f"own-prev:{row.id}")
    notify_role(db, f"{kind}_owner", "A", "OWNER_APPROVAL", f"Penetapan pemilik {label} perlu disahkan: {title}",
                f"Pemilik: {owner.username}", link="tenggat", object_type=kind, object_id=obj.id, dedupe_key=f"own-app:{row.id}")
    return row


def escalate_unacknowledged(db: Session) -> int:
    limit = now() - timedelta(days=int(get_value(db, "ownership.ack_days")))
    n = 0
    for r in db.scalars(select(OwnershipHistory).where(
            OwnershipHistory.effective_to.is_(None), OwnershipHistory.acknowledged_at.is_(None),
            OwnershipHistory.declined_at.is_(None), OwnershipHistory.escalated_at.is_(None), OwnershipHistory.effective_from < limit)):
        r.escalated_at = now()
        audit(db, None, "OWNER_ACK_OVERDUE", r.object_type, r.object_id, after={"ownership_id": str(r.id)})
        notify_role(db, f"{r.object_type}_owner", "A", "OWNER_ACK_OVERDUE", "Pemilik belum mengonfirmasi penerimaan",
                    f"Pemilik {db.get(AppUser, r.owner_id).username} belum mengonfirmasi.", link="tenggat",
                    object_type=r.object_type, object_id=r.object_id, dedupe_key=f"own-esc:{r.id}")
        n += 1
    return n


def _dto(db: Session, r: OwnershipHistory, names: dict) -> dict:
    obj = db.get(KIND[r.object_type], r.object_id)
    title = None if obj is None else (obj.plain_language_summary or obj.original_text[:160]) if r.object_type == "obligation" else obj.title
    return {"id": str(r.id), "object_type": r.object_type, "object_id": str(r.object_id), "title": title,
            "owner_id": str(r.owner_id), "owner": names.get(str(r.owner_id)), "assigned_by": names.get(sid(r.assigned_by)),
            "assigned_by_id": sid(r.assigned_by), "effective_from": iso(r.effective_from), "effective_to": iso(r.effective_to),
            "acknowledged_at": iso(r.acknowledged_at), "declined_at": iso(r.declined_at), "decline_reason": r.decline_reason,
            "approved_by": names.get(sid(r.approved_by)), "approved_at": iso(r.approved_at), "reason": r.reassignment_reason}


class ReassignIn(BaseModel):
    owner_id: str
    reason: str


class AckIn(BaseModel):
    outcome: Literal["ACKNOWLEDGED", "DECLINED"]
    reason: Optional[str] = None


@router.get("/ownership", response_model=ResponseWrapper[list])
def ownership_history(object_type: Literal["obligation", "control"], object_id: str, on_date: Optional[date] = None,
                      db: Session = Depends(get_db),
                      _: AppUser = Depends(require_any(("obligation_owner", "R"), ("control_owner", "R")))):
    """Riwayat pemilik. on_date menjawab "siapa pemiliknya pada tanggal itu"."""
    get_or_404(db, KIND[object_type], object_id)
    stmt = select(OwnershipHistory).where(OwnershipHistory.object_type == object_type, OwnershipHistory.object_id == object_id)
    if on_date:
        end = datetime.combine(on_date, time.max, tzinfo=timezone.utc)
        stmt = stmt.where(OwnershipHistory.effective_from <= end,
                          or_(OwnershipHistory.effective_to.is_(None), OwnershipHistory.effective_to > end))
    names = user_names(db)
    return ResponseWrapper(data=[_dto(db, r, names) for r in db.scalars(stmt.order_by(OwnershipHistory.effective_from.desc()))])


@router.get("/ownership/pending", response_model=ResponseWrapper[dict])
def ownership_pending(db: Session = Depends(get_db), user: AppUser = Depends(current_user)):
    """Penetapan yang menunggu konfirmasi SAYA, dan (untuk Manajer) yang menunggu pengesahan."""
    from app.platform.permissions import allows
    names = user_names(db)
    cur = select(OwnershipHistory).where(OwnershipHistory.effective_to.is_(None)).order_by(OwnershipHistory.effective_from.desc())
    mine = db.scalars(cur.where(OwnershipHistory.owner_id == user.id, OwnershipHistory.acknowledged_at.is_(None),
                                OwnershipHistory.declined_at.is_(None))).all()
    approve = db.scalars(cur.where(OwnershipHistory.approved_by.is_(None), OwnershipHistory.assigned_by.is_not(None),
                                   OwnershipHistory.assigned_by != user.id).limit(200)).all() \
        if allows(user, "obligation_owner", "A") else []
    officer = allows(user, "obligation_owner", "U")
    declined = db.scalars(cur.where(OwnershipHistory.declined_at.is_not(None))).all() if officer else []
    return ResponseWrapper(data={"to_acknowledge": [_dto(db, r, names) for r in mine],
                                 "to_approve": [_dto(db, r, names) for r in approve],
                                 "declined": [_dto(db, r, names) for r in declined]})


@router.post("/obligations/{ob_id}/owner", response_model=ResponseWrapper[dict])
def reassign_obligation(ob_id: str, body: ReassignIn, db: Session = Depends(get_db),
                        user: AppUser = Depends(require("obligation_owner", "U", only=[AppRole.COMPLIANCE_OFFICER]))):
    ob = get_or_404(db, Obligation, ob_id)
    if ob.state in ("AI_DRAFT", "SUPERSEDED", "RETIRED"):
        raise AppError(409, "INVALID_STATE", f"Pemilik tidak dapat ditetapkan pada kewajiban berstatus {ob.state}")
    row = assign_owner(db, "obligation", ob, body.owner_id, user.id, require_text(body.reason, "reason"))
    db.commit()
    return ResponseWrapper(data={"id": str(ob.id), "owner_id": sid(ob.owner_id), "ownership_id": str(row.id)})


@router.post("/ownership/{oid}/acknowledge", response_model=ResponseWrapper[dict])
def acknowledge(oid: str, body: AckIn, db: Session = Depends(get_db), user: AppUser = Depends(current_user)):
    r = get_or_404(db, OwnershipHistory, oid)
    if str(r.owner_id) != str(user.id):
        raise AppError(403, "OUT_OF_SCOPE", "Hanya pemilik yang ditetapkan yang dapat mengonfirmasi")
    if r.effective_to or r.acknowledged_at or r.declined_at:
        raise AppError(409, "INVALID_STATE", "Penetapan ini sudah tidak menunggu konfirmasi")
    if body.outcome == "ACKNOWLEDGED":
        r.acknowledged_at = now()
    else:
        r.declined_at, r.decline_reason = now(), require_text(body.reason, "reason")
        notify(db, [r.assigned_by], "OWNER_DECLINED", f"{user.username} menolak penetapan pemilik", r.decline_reason,
               link="tenggat", object_type=r.object_type, object_id=r.object_id, dedupe_key=f"own-dec:{r.id}")
    audit(db, user.id, f"{ACTION[r.object_type]}_{body.outcome}", r.object_type, r.object_id,
          after={"ownership_id": str(r.id), "reason": body.reason})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "outcome": body.outcome})


@router.post("/ownership/{oid}/approve", response_model=ResponseWrapper[dict])
def approve(oid: str, db: Session = Depends(get_db), user: AppUser = Depends(require("obligation_owner", "A"))):
    """Manajer Kepatuhan mengesahkan penetapan (≠ yang menetapkan)."""
    r = get_or_404(db, OwnershipHistory, oid)
    if r.approved_by or r.effective_to:
        raise AppError(409, "INVALID_STATE", "Penetapan ini sudah disahkan atau sudah berakhir")
    enforce_maker_checker(user.id, r.assigned_by, None, r.object_type, r.object_id)
    r.approved_by, r.approved_at = user.id, now()
    audit(db, user.id, f"{ACTION[r.object_type]}_APPROVED", r.object_type, r.object_id, after={"ownership_id": str(r.id)})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "approved_by": user.username})
