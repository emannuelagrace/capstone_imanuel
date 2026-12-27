"""Tata kelola: jejak audit append-only, pemisahan tugas (SoD), persetujuan maker-checker, dan BLOCKED_SOD."""
import logging
from typing import Any, Iterable, Optional

from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.platform.models import Approval, AuditEvent, SodBlock
from app.shared.errors import AppError
from app.shared.observability import count_event, current_correlation_id, request_ip, request_session_id, request_user_agent

log = logging.getLogger("rcip.governance")
# Akun milik sistem (mis. agen AI). Aksinya dicatat sebagai SYSTEM, bukan USER (R-04).
_SYSTEM_ACTORS: set[str] = set()


def register_system_actor(user_id) -> None:
    _SYSTEM_ACTORS.add(str(user_id))


def is_system_actor(user_id) -> bool:
    return str(user_id) in _SYSTEM_ACTORS


@event.listens_for(AuditEvent, "before_insert")
def _fill_audit_context(_mapper, _conn, ev: AuditEvent) -> None:
    """Lengkapi SETIAP baris audit (juga yang dibuat langsung) dengan IP, sesi, alasan, dan pemicu aktor SYSTEM."""
    if ev.actor_id and is_system_actor(ev.actor_id):
        ev.actor_type = "SYSTEM"
    ev.ip = ev.ip or request_ip.get()
    ev.session_id = ev.session_id or request_session_id.get()
    ev.user_agent = ev.user_agent or request_user_agent.get()
    if not ev.reason and isinstance(ev.after_state, dict):
        r = next((ev.after_state.get(k) for k in ("reason", "justification", "rationale") if ev.after_state.get(k)), None)
        ev.reason = str(r) if r else None
    if ev.actor_type == "SYSTEM" and not ev.triggering_event_id:
        ev.triggering_event_id = ev.correlation_id


def audit(db: Session, actor_id, action: str, object_type: str, object_id=None,
          before: Optional[dict] = None, after: Optional[dict] = None, correlation_id=None,
          reason: Optional[str] = None, object_version: Optional[int] = None, triggering_event_id=None) -> None:
    """Append-only (dilindungi trigger DB). Di-commit bersama transaksi pemanggil."""
    system = actor_id is None or is_system_actor(actor_id)
    db.add(AuditEvent(actor_type="SYSTEM" if system else "USER", actor_id=actor_id, action=action,
                      object_type=object_type, object_id=object_id, before_state=before, after_state=after,
                      correlation_id=correlation_id or current_correlation_id(), reason=reason,
                      object_version=object_version, triggering_event_id=triggering_event_id))


def _record_sod_violation(checker_id, message: str, object_type: Optional[str], object_id) -> None:
    """Percobaan pelanggaran SoD ditolak, tetapi percobaannya sendiri tetap tercatat (sesi terpisah karena transaksi utama batal)."""
    from app.shared.database import SessionLocal
    count_event("sod_violation_blocked")
    try:
        with SessionLocal() as s:
            audit(s, checker_id, "SOD_VIOLATION_BLOCKED", object_type or "approval", object_id, after={"message": message})
            s.commit()
    except Exception:  # noqa: BLE001 - kegagalan mencatat tidak boleh membuat pelanggaran lolos
        log.exception("Gagal mencatat SOD_VIOLATION_BLOCKED")


def enforce_maker_checker(checker_id, maker_id, last_editor_id=None, object_type: Optional[str] = None, object_id=None) -> None:
    """Checker tidak boleh sama dengan Maker maupun Penyunting Terakhir (SoD)."""
    message = None
    if str(checker_id) == str(maker_id):
        message = "Checker tidak boleh sama dengan Maker"
    elif last_editor_id is not None and str(checker_id) == str(last_editor_id):
        message = "Checker tidak boleh sama dengan Penyunting Terakhir"
    if message:
        _record_sod_violation(checker_id, message, object_type, object_id)
        raise AppError(403, "SOD_VIOLATION", message)


# ---------- BLOCKED_SOD (FRD §4.3 butir 2, §5.10) ----------
def eligible_checkers(db: Session, capability: str, exclude: Iterable) -> list:
    from app.platform.notify import users_with
    skip = {str(x) for x in exclude if x}
    return [u for u in users_with(db, capability, "A") if str(u.id) not in skip]


def open_block(db: Session, object_type: str, object_id) -> Optional[SodBlock]:
    return db.scalar(select(SodBlock).where(SodBlock.object_type == object_type, SodBlock.object_id == object_id,
                                            SodBlock.state == "BLOCKED_SOD"))


def submit_for_approval(db: Session, object_type: str, object_id, capability: str, makers: Iterable, actor_id,
                        title: str, link: Optional[str] = None) -> bool:
    """Dipanggil saat objek diajukan. Ada penyetuju memenuhi syarat → mereka diberi notifikasi (True).
    Tidak ada → objek masuk BLOCKED_SOD dan Administrator diminta mengalihkannya (False). Tidak pernah ada override."""
    from app.platform.notify import notify, notify_role
    makers = [str(m) for m in makers if m]
    people = eligible_checkers(db, capability, makers)
    if people:
        notify(db, [u.id for u in people], "APPROVAL_REQUESTED", f"Menunggu persetujuan Anda: {title}", link=link,
               object_type=object_type, object_id=object_id)
        return True
    if open_block(db, object_type, object_id) is None:
        db.add(SodBlock(object_type=object_type, object_id=object_id, capability=capability, maker_ids=makers))
        audit(db, actor_id, "BLOCKED_SOD", object_type, object_id,
              after={"capability": capability, "maker_ids": makers, "reason": "Tidak ada pemberi persetujuan yang memenuhi syarat"})
        notify_role(db, "user_admin", "U", "BLOCKED_SOD", f"Perlu pengalihan persetujuan: {title}",
                    "Tidak ada pemberi persetujuan yang memenuhi syarat pemisahan tugas.", link="admin",
                    object_type=object_type, object_id=object_id)
    return False


def record_approval(db: Session, *, object_type: str, object_id, control_point: int, maker_id,
                    last_editor_id, checker_id, outcome: str, reason: Optional[str], snapshot: dict[str, Any]) -> Approval:
    enforce_maker_checker(checker_id, maker_id, last_editor_id, object_type, object_id)
    if open_block(db, object_type, object_id):
        raise AppError(409, "BLOCKED_SOD", "Objek ini belum punya pemberi persetujuan yang memenuhi syarat; "
                       "Administrator Sistem harus mengalihkannya dulu")
    assigned = db.scalar(select(SodBlock).where(SodBlock.object_type == object_type, SodBlock.object_id == object_id,
                                                SodBlock.state == "REASSIGNED"))
    if assigned:
        if str(assigned.assigned_checker_id) != str(checker_id):
            raise AppError(403, "NOT_ASSIGNED_CHECKER", "Persetujuan objek ini sudah dialihkan ke pemberi persetujuan lain")
        assigned.state = "RESOLVED"
    ap = Approval(object_type=object_type, object_id=object_id, control_point=control_point, maker_id=maker_id,
                  last_editor_id=last_editor_id, checker_id=checker_id, outcome=outcome, reason=reason,
                  object_state_snapshot=snapshot)
    db.add(ap)
    return ap
