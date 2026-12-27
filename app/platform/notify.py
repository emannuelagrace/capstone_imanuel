"""Notifikasi dalam aplikasi. Ditulis dalam transaksi yang sama dengan kejadiannya."""
from typing import Iterable, Optional

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.platform.models import AppUser, Notification
from app.shared import rbac_matrix as M


def users_with(db: Session, capability: str, action: str) -> list[AppUser]:
    """Pengguna aktif yang perannya memegang aksi tersebut pada matriks RBAC."""
    return [u for u in db.scalars(select(AppUser).where(AppUser.is_active.is_(True)))
            if any(M.allows(r, capability, action) for r in (u.roles or [u.role]))]


def notify(db: Session, user_ids: Iterable, kind: str, title: str, body: str = "", *, link: Optional[str] = None,
           object_type: Optional[str] = None, object_id=None, dedupe_key: Optional[str] = None) -> int:
    """Kirim ke beberapa pengguna. dedupe_key yang sama tidak dikirim dua kali ke orang yang sama."""
    sent = 0
    for uid in {str(u) for u in user_ids if u}:
        res = db.execute(pg_insert(Notification).values(
            user_id=uid, kind=kind, title=title[:200], body=(body or "")[:1000], link=link, object_type=object_type,
            object_id=object_id, dedupe_key=dedupe_key).on_conflict_do_nothing(constraint="ux_notification_dedupe"))
        sent += res.rowcount or 0
    return sent


def notify_role(db: Session, capability: str, action: str, kind: str, title: str, body: str = "", **kw) -> int:
    return notify(db, [u.id for u in users_with(db, capability, action)], kind, title, body, **kw)
