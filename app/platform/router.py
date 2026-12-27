import csv
import io
import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from datetime import date, datetime, timedelta, timezone

from app.platform.auth import (create_token, current_user, hash_password, needs_rehash, open_session, revoke_sessions,
                               rotate_session, verify_password)
from app.platform.governance import audit, eligible_checkers
from app.platform.models import AppUser, AuditEvent, Config, Notification, Outbox, SodBlock, UserSession
from app.platform.notify import notify
from app.platform.permissions import require
from app.shared import rbac_matrix as rbac
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper
from app.shared.vocabularies import AppRole
from app.shared.masking import mask_any
from app.shared.observability import client_ip, request_session_id

router = APIRouter(tags=["platform"])


class LoginRequest(BaseModel):
    username: str
    password: str


class RefreshRequest(BaseModel):
    refresh_token: str


def _login_payload(user: AppUser, session: UserSession, refresh_token: str) -> dict:
    from app.shared.config import settings
    roles = user.roles or [user.role]
    return {"access_token": create_token(user, session.id), "refresh_token": refresh_token,
            "expires_in": settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60, "role": user.role, "roles": roles,
            "username": user.username, "user_id": str(user.id)}


@router.post("/auth/login", response_model=ResponseWrapper[dict])
def login(body: LoginRequest, request: Request, db: Session = Depends(get_db)):
    """FR-GOV-001: 5 kegagalan berturut-turut mengunci akun 15 menit (auth.lockout_threshold / auth.lockout_minutes).
    Hitungan disimpan di database, jadi berlaku untuk semua proses API. Login berhasil maupun gagal diaudit."""
    from app.platform.config_service import get_value
    from app.shared.observability import count_event
    user = db.scalar(select(AppUser).where(AppUser.username == body.username).with_for_update())
    now = datetime.now(timezone.utc)
    if user and user.locked_until and user.locked_until > now:
        count_event("login_locked")
        minutes = int((user.locked_until - now).total_seconds() // 60) + 1
        raise AppError(429, "ACCOUNT_LOCKED", f"Akun dikunci karena login gagal berulang; coba lagi dalam {minutes} menit")
    if not user or not user.is_active or not verify_password(body.password, user.hashed_password):
        count_event("login_failed")
        reason = "UNKNOWN_USER" if not user else "ACCOUNT_DISABLED" if not user.is_active else "BAD_PASSWORD"
        db.add(AuditEvent(actor_type="SYSTEM", action="LOGIN_FAILURE", object_type="auth",  # nama event sesuai FRD FR-GOV-001
                          object_id=user.id if user else None, after_state={"username": body.username[:64], "reason": reason},
                          correlation_id=uuid.uuid4()))
        if user and user.is_active:
            user.failed_logins = (user.failed_logins or 0) + 1
            if user.failed_logins >= int(get_value(db, "auth.lockout_threshold")):
                user.failed_logins = 0
                user.locked_until = now + timedelta(minutes=int(get_value(db, "auth.lockout_minutes")))
                db.add(AuditEvent(actor_type="SYSTEM", action="ACCOUNT_LOCKED", object_type="auth", object_id=user.id,
                                  after_state={"username": user.username, "locked_until": user.locked_until.isoformat()},
                                  correlation_id=uuid.uuid4()))
        db.commit()
        raise AppError(401, "BAD_CREDENTIALS", "Username atau password salah")
    user.failed_logins, user.locked_until = 0, None
    if needs_rehash(user.hashed_password):  # hash PBKDF2 lama dinaikkan ke Argon2id tanpa mengganggu pengguna
        user.hashed_password = hash_password(body.password)
    session, refresh = open_session(db, user, client_ip(request), (request.headers.get("user-agent") or "")[:300] or None)
    count_event("login_success")
    db.add(AuditEvent(actor_type="USER", actor_id=user.id, action="LOGIN_SUCCESS", object_type="auth",
                      object_id=user.id, session_id=session.id, correlation_id=uuid.uuid4()))
    db.commit()
    return ResponseWrapper(data=_login_payload(user, session, refresh))


@router.post("/auth/refresh", response_model=ResponseWrapper[dict])
def refresh(body: RefreshRequest, db: Session = Depends(get_db)):
    """Tukar refresh token (sekali pakai) dengan token akses dan refresh token baru."""
    user, session, token = rotate_session(db, body.refresh_token)
    db.commit()
    return ResponseWrapper(data=_login_payload(user, session, token))


@router.post("/auth/logout", response_model=ResponseWrapper[dict])
def logout(db: Session = Depends(get_db), user: AppUser = Depends(current_user)):
    """Akhiri sesi ini; token akses dan refresh token-nya langsung tidak berlaku."""
    sid = request_session_id.get()
    s = db.get(UserSession, uuid.UUID(sid)) if sid else None
    if s and s.user_id == user.id and not s.revoked_at:
        s.revoked_at, s.revoke_reason = datetime.now(timezone.utc), "LOGOUT"
    audit(db, user.id, "LOGOUT", "auth", user.id)
    db.commit()
    return ResponseWrapper(data={"logged_out": True})


@router.get("/auth/me", response_model=ResponseWrapper[dict])
def me(user: AppUser = Depends(current_user)):
    roles = user.roles or [user.role]
    permissions = {}
    for role in roles:
        for cap, actions in rbac.for_role(role).items():
            permissions.setdefault(cap, {}).update(actions)
    return ResponseWrapper(data={"id": str(user.id), "username": user.username, "role": user.role,
                                 "roles": roles, "permissions": permissions})


@router.get("/users", response_model=ResponseWrapper[list])
def list_users(db: Session = Depends(get_db), _: AppUser = Depends(current_user)):
    """Direktori ringkas (id, username, peran) untuk pemilih pemilik/penanggung jawab di formulir.
    Hanya akun AKTIF. Ini BUKAN layar administrasi pengguna — itu /admin/users (baris 'Administrasi pengguna dan peran')."""
    rows = db.scalars(select(AppUser).where(AppUser.is_active.is_(True)).order_by(AppUser.username)).all()
    return ResponseWrapper(data=[{"id": str(u.id), "username": u.username, "role": u.role} for u in rows])


# ---------- Administrasi pengguna dan peran: IA = R, Administrator Sistem = C/R/U/D(soft) ----------
class UserCreateIn(BaseModel):
    username: str
    email: str
    password: str
    role: Optional[str] = None  # kompatibilitas klien lama
    roles: Optional[list[str]] = None
    justification: str = "Pembuatan akun baru"


class UserUpdateIn(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    role: Optional[str] = None
    roles: Optional[list[str]] = None
    is_active: Optional[bool] = None
    justification: Optional[str] = None


def _user_dto(u: AppUser) -> dict:
    roles = u.roles or [u.role]
    return {"id": str(u.id), "username": u.username, "email": u.email, "role": u.role, "roles": roles,
            "is_active": bool(u.is_active), "created_at": u.created_at.isoformat() if u.created_at else None}


def _check_role(role: str) -> str:
    if role not in {r.value for r in AppRole}:
        raise AppError(422, "BAD_ROLE", f"Peran harus salah satu: {', '.join(sorted(r.value for r in AppRole))}")
    return role


def _check_roles(roles: Optional[list[str]], fallback: Optional[str] = None) -> list[str]:
    selected = roles if roles is not None else ([fallback] if fallback else [])
    selected = list(dict.fromkeys(_check_role(r) for r in selected))
    if not selected:
        raise AppError(422, "ROLE_REQUIRED", "Pilih minimal satu peran")
    admin = AppRole.SYSTEM_ADMINISTRATOR.value
    auditor = AppRole.INTERNAL_AUDITOR.value
    decision_roles = {AppRole.COMPLIANCE_OFFICER.value, AppRole.COMPLIANCE_MANAGER.value}
    if admin in selected and decision_roles.intersection(selected):
        raise AppError(409, "SOD_ROLE_CONFLICT", "Administrator Sistem tidak dapat digabungkan dengan peran pengambilan keputusan kepatuhan")
    if auditor in selected:
        write_roles = [r for r in selected if any(rbac.allows(r, cap, action)
                       for cap in rbac.MATRIX for action in ("C", "U", "D", "A", "X"))]
        if write_roles:
            raise AppError(409, "SOD_ROLE_CONFLICT", "Auditor Internal tidak dapat digabungkan dengan peran yang memiliki kemampuan tulis")
    # Role utama dipilih deterministik agar UI lama tetap mengenali akun administrator/auditor.
    priority = {AppRole.SYSTEM_ADMINISTRATOR.value: 0, AppRole.INTERNAL_AUDITOR.value: 1}
    return sorted(selected, key=lambda role: priority.get(role, 2))


def _check_password(pw: str) -> str:
    if len(pw) < 8:
        raise AppError(422, "WEAK_PASSWORD", "Password minimal 8 karakter")
    return pw


def _active_admins(db: Session) -> int:
    users = db.scalars(select(AppUser).where(AppUser.is_active.is_(True))).all()
    return sum(AppRole.SYSTEM_ADMINISTRATOR.value in (u.roles or [u.role]) for u in users)


# Kewajiban berstatus ini wajib punya pemilik (CHECK ck_active_needs_owner di database)
_OWNER_REQUIRED_STATES = ("ACTIVE", "PENDING_APPROVAL", "PENDING_EFFECTIVE")


def _orphaned_assignments(db: Session, uid) -> list[dict]:
    """FR-GOV-002 (a) + krit. 3: setiap objek milik pengguna yang dinonaktifkan didaftar sebagai yatim.
    Pemiliknya dikosongkan, KECUALI kewajiban ACTIVE/PENDING_APPROVAL yang menurut database wajib berpemilik:
    pemiliknya dipertahankan dan objek ditandai needs_reassignment agar dialihkan secara administratif."""
    from app.compliance.models import Obligation, Control, Finding, RemediationAction
    found = []
    for model, field, label in ((Obligation, Obligation.owner_id, "obligation"),
                                (Control, Control.owner_id, "control"),
                                (Finding, Finding.owner_id, "finding"),
                                (RemediationAction, RemediationAction.owner_id, "remediation_action")):
        keep = model is Obligation
        if model is Control:  # kontrol tanpa pemilik tidak boleh berstatus aktif (BR-RCM-002-1)
            for c in db.scalars(select(Control).where(Control.owner_id == uid, Control.lifecycle_state == "ACTIVE")):
                c.lifecycle_state = "DRAFT"
        for obj in db.scalars(select(model).where(field == uid)).all():
            must_keep = keep and obj.state in _OWNER_REQUIRED_STATES
            found.append({"object_type": label, "object_id": str(obj.id), "owner_cleared": not must_keep,
                          "needs_reassignment": True})
            if not must_keep:
                obj.owner_id = None
            if model is Obligation:  # FR-AOM-007 (b): muncul di dasbor sebagai kesenjangan tata kelola
                obj.flags = sorted(set(obj.flags or []) | {"OWNER_VACANT"})
                audit(db, None, "OBLIGATION_OWNER_VACANT", "obligation", obj.id, after={"previous_owner_id": str(uid)})
    db.flush()
    return found


@router.get("/admin/users", response_model=ResponseWrapper[list])
def admin_list_users(db: Session = Depends(get_db), _: AppUser = Depends(require("user_admin", "R"))):
    return ResponseWrapper(data=[_user_dto(u) for u in db.scalars(select(AppUser).order_by(AppUser.username))])


@router.post("/admin/users", response_model=ResponseWrapper[dict])
def admin_create_user(body: UserCreateIn, db: Session = Depends(get_db), user: AppUser = Depends(require("user_admin", "C"))):
    username, email = body.username.strip(), body.email.strip().lower()
    if not username or not email:
        raise AppError(422, "REQUIRED", "Username dan email wajib diisi")
    if not body.justification.strip():
        raise AppError(422, "JUSTIFICATION_REQUIRED", "Justifikasi pembuatan akun wajib diisi")
    if db.scalar(select(AppUser.id).where((AppUser.username == username) | (AppUser.email == email))):
        raise AppError(409, "DUPLICATE", "Username atau email sudah dipakai")
    try:
        roles = _check_roles(body.roles, body.role)
    except AppError as exc:
        if exc.code == "SOD_ROLE_CONFLICT":
            audit(db, user.id, "SOD_CONFLICT_DETECTED", "app_user", None,
                  after={"username": username, "attempted_roles": body.roles or [body.role],
                         "justification": body.justification.strip()})
            db.commit()
        raise
    u = AppUser(username=username, email=email, hashed_password=hash_password(_check_password(body.password)),
                role=roles[0], roles=roles, is_active=True)
    db.add(u); db.flush()
    audit(db, user.id, "USER_CREATED", "app_user", u.id, after={"username": username, "roles_after": roles,
          "justification": body.justification.strip()})
    audit(db, user.id, "ROLE_GRANTED", "app_user", u.id, after={"roles_after": roles,
          "justification": body.justification.strip()})
    db.commit()
    return ResponseWrapper(data=_user_dto(u))


@router.patch("/admin/users/{uid}", response_model=ResponseWrapper[dict])
def admin_update_user(uid: str, body: UserUpdateIn, db: Session = Depends(get_db),
                      user: AppUser = Depends(require("user_admin", "U"))):
    try: u = db.get(AppUser, uuid.UUID(uid))
    except ValueError: u = None
    if u is None: raise AppError(404, "NOT_FOUND", "Pengguna tidak ditemukan")
    old_roles = list(u.roles or [u.role])
    try:
        new_roles = _check_roles(body.roles, body.role) if (body.roles is not None or body.role is not None) else old_roles
    except AppError as exc:
        if exc.code == "SOD_ROLE_CONFLICT":
            audit(db, user.id, "SOD_CONFLICT_DETECTED", "app_user", u.id,
                  before={"roles_before": old_roles},
                  after={"attempted_roles": body.roles or [body.role], "justification": (body.justification or "").strip()})
            db.commit()
        raise
    new_active = body.is_active if body.is_active is not None else bool(u.is_active)
    roles_changed = set(new_roles) != set(old_roles)
    active_changed = new_active != bool(u.is_active)
    if (roles_changed or active_changed) and not (body.justification or "").strip():
        raise AppError(422, "JUSTIFICATION_REQUIRED", "Perubahan peran/status akun wajib disertai justifikasi")
    if u.id == user.id and (roles_changed or not new_active):
        raise AppError(409, "SELF_LOCKOUT", "Anda tidak dapat mengubah peran atau menonaktifkan akun Anda sendiri")
    losing_admin = AppRole.SYSTEM_ADMINISTRATOR.value in old_roles and (AppRole.SYSTEM_ADMINISTRATOR.value not in new_roles or not new_active) and u.is_active
    if losing_admin and _active_admins(db) <= 1:
        raise AppError(409, "LAST_ADMIN", "Harus tersisa minimal satu Administrator Sistem aktif")
    before = {"roles": old_roles, "email": u.email, "is_active": bool(u.is_active)}
    changed = {}
    if body.email is not None:
        email = body.email.strip().lower()
        if email != u.email and db.scalar(select(AppUser.id).where(AppUser.email == email, AppUser.id != u.id)):
            raise AppError(409, "DUPLICATE", "Email sudah dipakai")
        if email != u.email: u.email = email; changed["email"] = email
    if roles_changed:
        u.roles = new_roles; u.role = new_roles[0]
        changed["roles_after"] = new_roles
    orphaned = []
    if active_changed:
        u.is_active = new_active; changed["is_active"] = new_active
        if not new_active:
            orphaned = _orphaned_assignments(db, u.id)
            revoke_sessions(db, u.id, "ACCOUNT_DISABLED")
    if body.password:
        u.hashed_password = hash_password(_check_password(body.password)); changed["password"] = "diatur ulang"
        revoke_sessions(db, u.id, "PASSWORD_RESET")
        u.failed_logins, u.locked_until = 0, None
    if not changed: raise AppError(422, "NO_CHANGE", "Tidak ada perubahan")
    reason = (body.justification or "").strip()
    if roles_changed:
        audit(db, user.id, "ROLE_GRANTED", "app_user", u.id, before={"roles_before": old_roles},
              after={"roles_after": new_roles, "justification": reason})
        revoked = sorted(set(old_roles) - set(new_roles))
        if revoked: audit(db, user.id, "ROLE_REVOKED", "app_user", u.id,
                          before={"roles_before": old_roles}, after={"roles_revoked": revoked, "justification": reason})
    action = "USER_DEACTIVATED" if changed.get("is_active") is False else "USER_UPDATED"
    audit(db, user.id, action, "app_user", u.id, before=before,
          after={**changed, "justification": reason, "orphaned_object_ids": orphaned})
    if orphaned:
        audit(db, user.id, "USER_ASSIGNMENTS_ORPHANED", "app_user", u.id,
              after={"orphaned_object_ids": orphaned, "justification": reason})
    db.commit()
    result = _user_dto(u); result["orphaned_object_ids"] = orphaned
    return ResponseWrapper(data=result)


@router.delete("/admin/users/{uid}", response_model=ResponseWrapper[dict])
def admin_delete_user(uid: str, justification: str, db: Session = Depends(get_db), user: AppUser = Depends(require("user_admin", "D"))):
    """D (soft): menonaktifkan akun, melepaskan assignment aktif, dan mempertahankan seluruh rekam historis."""
    return admin_update_user(uid, UserUpdateIn(is_active=False, justification=justification), db, user)


# ---------- Pemantauan dan eksekusi job sistem (FRD Administrator Sistem) ----------
@router.get("/admin/jobs", response_model=ResponseWrapper[dict])
def admin_jobs(db: Session = Depends(get_db), _: AppUser = Depends(require("system_config", "R"))):
    pending = db.scalar(select(func.count()).select_from(Outbox).where(Outbox.delivered_at.is_(None))) or 0
    rows = db.scalars(select(Outbox).order_by(Outbox.occurred_at.desc()).limit(50)).all()
    return ResponseWrapper(data={"queue": {"outbox_pending": int(pending), "recent_count": len(rows)},
        "recent": [{"id": str(row.id), "event_type": row.event_type, "attempts": row.attempts,
                    "status": "DELIVERED" if row.delivered_at else ("PENDING" if row.attempts == 0 else "RETRYING"),
                    "occurred_at": row.occurred_at.isoformat() if row.occurred_at else None,
                    "delivered_at": row.delivered_at.isoformat() if row.delivered_at else None}
                   for row in rows]})


@router.post("/admin/jobs/outbox/run", response_model=ResponseWrapper[dict])
def admin_run_outbox(user: AppUser = Depends(require("system_config", "X"))):
    """Memicu worker terjadwal; tidak memproses job di dalam request HTTP."""
    from app.worker import publish_outbox_events
    task = publish_outbox_events.delay()
    return ResponseWrapper(data={"task_id": task.id, "status": "QUEUED"})


# ---------- Jejak audit: RA/CO = R/own, LR/CM/IA = R (semua), Administrator = R/system ----------
# event "sistem": dibuat oleh SYSTEM, atau menyangkut objek platform (login, konfigurasi, akun, ekspor audit)
SYSTEM_OBJECT_TYPES = {"auth", "config", "app_user", "audit_event", "system_job"}


def _audit_query(db: Session, user: AppUser, limit: int, object_type: Optional[str], object_id: Optional[str],
                 action: Optional[str], actor: Optional[str], date_from: Optional[date] = None,
                 date_to: Optional[date] = None, before_id: Optional[int] = None):
    """FR-GOV-005 + matriks RBAC (baris 'Jejak audit'): IA/LR/CM membaca semua; Analis & Pejabat hanya event miliknya
    (R/own); Administrator hanya event sistem (R/system); Pemilik Kontrol & Eksekutif tidak punya akses."""
    roles = user.roles or [user.role]
    if not any(rbac.allows(role, "audit_trail", "R") for role in roles):
        raise AppError(403, "FORBIDDEN", f"Peran {roles} tidak diizinkan membaca jejak audit")
    scopes = {rbac.scope_of(role, "audit_trail", "R") for role in roles if rbac.allows(role, "audit_trail", "R")}
    scope = None if None in scopes else ("system" if "system" in scopes else ("own" if scopes == {"own"} else None))
    stmt = select(AuditEvent).order_by(AuditEvent.id.desc())
    if scope == "own":
        stmt = stmt.where(AuditEvent.actor_id == user.id)
    elif scope == "system":
        stmt = stmt.where((AuditEvent.actor_type == "SYSTEM") | (AuditEvent.object_type.in_(SYSTEM_OBJECT_TYPES)))
    if object_type:
        stmt = stmt.where(AuditEvent.object_type == object_type)
    if object_id:
        try:
            stmt = stmt.where(AuditEvent.object_id == uuid.UUID(object_id))
        except ValueError:
            raise AppError(422, "BAD_ID", "object_id bukan UUID valid")
    if date_from:
        stmt = stmt.where(AuditEvent.occurred_at >= date_from)
    if date_to:
        stmt = stmt.where(AuditEvent.occurred_at < date_to + timedelta(days=1))
    if before_id:  # paginasi: halaman berikutnya = event dengan id lebih kecil
        stmt = stmt.where(AuditEvent.id < before_id)
    if action:
        stmt = stmt.where(AuditEvent.action.ilike(f"%{action}%"))
    if actor:
        stmt = stmt.join(AppUser, AppUser.id == AuditEvent.actor_id).where(AppUser.username == actor)
    names = {str(u.id): u.username for u in db.scalars(select(AppUser))}
    rows = db.scalars(stmt.limit(min(limit, 1000))).all()
    return [{"id": r.id, "actor_id": str(r.actor_id) if r.actor_id else None,
             "actor": names.get(str(r.actor_id), "SYSTEM") if r.actor_id else "SYSTEM", "actor_type": r.actor_type,
             "action": r.action, "object_type": r.object_type,
             "object_id": str(r.object_id) if r.object_id else None, "before": r.before_state, "after": r.after_state,
             "correlation_id": str(r.correlation_id), "occurred_at": r.occurred_at.isoformat(), "reason": r.reason,
             "object_version": r.object_version, "ip": str(r.ip) if r.ip else None,
             "session_id": str(r.session_id) if r.session_id else None, "user_agent": r.user_agent,
             "triggering_event_id": str(r.triggering_event_id) if r.triggering_event_id else None} for r in rows]


@router.get("/audit", response_model=ResponseWrapper[list])
def audit_log(limit: int = 200, object_type: Optional[str] = None, object_id: Optional[str] = None,
              action: Optional[str] = None, actor: Optional[str] = None, date_from: Optional[date] = None,
              date_to: Optional[date] = None, before_id: Optional[int] = None,
              db: Session = Depends(get_db), user: AppUser = Depends(current_user)):
    return ResponseWrapper(data=_audit_query(db, user, limit, object_type, object_id, action, actor, date_from, date_to,
                                             before_id))


@router.get("/audit/export")
def audit_export(limit: int = 1000, object_type: Optional[str] = None, object_id: Optional[str] = None,
                 action: Optional[str] = None, actor: Optional[str] = None, date_from: Optional[date] = None,
                 date_to: Optional[date] = None,
                 db: Session = Depends(get_db), user: AppUser = Depends(current_user)):
    rows = _audit_query(db, user, limit, object_type, object_id, action, actor, date_from, date_to)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["id", "occurred_at", "actor", "action", "object_type", "object_id", "before", "after", "correlation_id",
                "reason", "object_version", "ip", "session_id", "triggering_event_id"])
    for r in rows:
        w.writerow([r["id"], r["occurred_at"], r["actor"], r["action"], r["object_type"], r["object_id"],
                    json.dumps(mask_any(r["before"]), ensure_ascii=False) if r["before"] else "",
                    json.dumps(mask_any(r["after"]), ensure_ascii=False) if r["after"] else "", r["correlation_id"],
                    r["reason"] or "", r["object_version"] or "", r["ip"] or "", r["session_id"] or "", r["triggering_event_id"] or ""])
    db.add(AuditEvent(actor_type="USER", actor_id=user.id, action="AUDIT_EXPORTED", object_type="audit_event",
                      after_state={"rows": len(rows)}, correlation_id=uuid.uuid4()))
    db.commit()
    return Response(content=buf.getvalue(), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="rcip_audit_trail.csv"'})


# ---------- notifikasi milik pengguna yang login ----------
@router.get("/notifications", response_model=ResponseWrapper[dict])
def my_notifications(unread_only: bool = False, limit: int = 50, db: Session = Depends(get_db),
                     user: AppUser = Depends(current_user)):
    stmt = select(Notification).where(Notification.user_id == user.id)
    if unread_only:
        stmt = stmt.where(Notification.read_at.is_(None))
    rows = db.scalars(stmt.order_by(Notification.created_at.desc()).limit(min(max(limit, 1), 200))).all()
    unread = db.scalar(select(func.count()).select_from(Notification).where(Notification.user_id == user.id,
                                                                            Notification.read_at.is_(None))) or 0
    return ResponseWrapper(data={"unread": unread, "items": [
        {"id": str(n.id), "kind": n.kind, "title": n.title, "body": n.body, "link": n.link,
         "created_at": n.created_at.isoformat(), "read_at": n.read_at.isoformat() if n.read_at else None} for n in rows]})


@router.post("/notifications/read", response_model=ResponseWrapper[dict])
def mark_read(notification_id: Optional[uuid.UUID] = None, db: Session = Depends(get_db), user: AppUser = Depends(current_user)):
    """Tandai satu notifikasi (atau semuanya bila notification_id kosong) sebagai sudah dibaca."""
    q = db.query(Notification).filter(Notification.user_id == user.id, Notification.read_at.is_(None))
    if notification_id:
        q = q.filter(Notification.id == notification_id)
    n = q.update({"read_at": datetime.now(timezone.utc)}, synchronize_session=False)
    db.commit()
    return ResponseWrapper(data={"marked": n})


# ---------- BLOCKED_SOD: hanya dialihkan ke penyetuju lain yang memenuhi syarat, tidak ada override ----------
class SodReassignIn(BaseModel):
    checker_id: uuid.UUID
    justification: str


@router.get("/admin/sod-blocks", response_model=ResponseWrapper[list])
def list_sod_blocks(db: Session = Depends(get_db), _: AppUser = Depends(require("user_admin", "R"))):
    names = {str(u.id): u.username for u in db.scalars(select(AppUser))}
    return ResponseWrapper(data=[{
        "id": str(b.id), "object_type": b.object_type, "object_id": str(b.object_id), "capability": b.capability,
        "makers": [names.get(m, m) for m in b.maker_ids or []], "state": b.state,
        "assigned_checker": names.get(str(b.assigned_checker_id)) if b.assigned_checker_id else None,
        "created_at": b.created_at.isoformat(), "justification": b.justification,
        "eligible": [{"id": str(u.id), "username": u.username} for u in eligible_checkers(db, b.capability, b.maker_ids or [])]
        if b.state == "BLOCKED_SOD" else []}
        for b in db.scalars(select(SodBlock).order_by(SodBlock.created_at.desc()).limit(200))])


@router.post("/admin/sod-blocks/{bid}/reassign", response_model=ResponseWrapper[dict])
def reassign_sod_block(bid: uuid.UUID, body: SodReassignIn, db: Session = Depends(get_db),
                       user: AppUser = Depends(require("user_admin", "U"))):
    b = db.get(SodBlock, bid)
    if b is None:
        raise AppError(404, "NOT_FOUND", "Blokir pemisahan tugas tidak ditemukan")
    if b.state != "BLOCKED_SOD":
        raise AppError(409, "INVALID_STATE", f"Blokir berstatus {b.state}")
    if not body.justification.strip():
        raise AppError(422, "JUSTIFICATION_REQUIRED", "Pengalihan wajib disertai justifikasi")
    if str(body.checker_id) not in {str(u.id) for u in eligible_checkers(db, b.capability, b.maker_ids or [])}:
        raise AppError(422, "CHECKER_NOT_ELIGIBLE", "Pengguna ini tidak berwenang menyetujui atau ikut membuat objek tersebut")
    b.state, b.assigned_checker_id, b.resolved_by = "REASSIGNED", body.checker_id, user.id
    b.justification, b.resolved_at = body.justification.strip(), datetime.now(timezone.utc)
    audit(db, user.id, "SOD_REASSIGNED", b.object_type, b.object_id,
          after={"checker_id": str(body.checker_id), "justification": b.justification})
    notify(db, [body.checker_id], "APPROVAL_REQUESTED", "Persetujuan dialihkan kepada Anda", b.justification,
           object_type=b.object_type, object_id=b.object_id)
    db.commit()
    return ResponseWrapper(data={"id": str(b.id), "state": b.state})


# ---------- FR-GOV-007 konfigurasi runtime ----------
class ConfigIn(BaseModel):
    value: float
    justification: str


@router.get("/config", response_model=ResponseWrapper[list])
def list_config(db: Session = Depends(get_db), _: AppUser = Depends(require("system_config", "R"))):
    names = {str(u.id): u.username for u in db.scalars(select(AppUser))}
    return ResponseWrapper(data=[{"key": c.key, "value": float(c.value), "default": float(c.default_value),
                                  "min": float(c.min_value), "max": float(c.max_value), "description": c.description,
                                  "updated_by": names.get(str(c.updated_by)) if c.updated_by else None,
                                  "updated_at": c.updated_at.isoformat() if c.updated_at else None}
                                 for c in db.scalars(select(Config).order_by(Config.key))])


@router.put("/config/{key}", response_model=ResponseWrapper[dict])
def update_config(key: str, body: ConfigIn, db: Session = Depends(get_db),
                  user: AppUser = Depends(require("system_config", "U"))):
    c = db.get(Config, key)
    if c is None:
        raise AppError(404, "NOT_FOUND", f"Kunci konfigurasi {key} tidak dikenal")
    if not body.justification.strip():
        raise AppError(422, "JUSTIFICATION_REQUIRED", "Perubahan konfigurasi wajib disertai justifikasi")
    if not (float(c.min_value) <= body.value <= float(c.max_value)):
        raise AppError(422, "CONFIG_OUT_OF_BOUNDS", f"Nilai {key} harus antara {float(c.min_value)} dan {float(c.max_value)}")
    before = float(c.value)
    c.value, c.updated_by, c.updated_at = body.value, user.id, datetime.now(timezone.utc)
    db.add(AuditEvent(actor_type="USER", actor_id=user.id, action="CONFIG_CHANGED", object_type="config",
                      before_state={"key": key, "value": before},
                      after_state={"key": key, "value": body.value, "justification": body.justification.strip()},
                      correlation_id=uuid.uuid4()))
    db.commit()
    return ResponseWrapper(data={"key": key, "value": body.value})


@router.get("/metrics", response_model=ResponseWrapper[dict])
def metrics(_: AppUser = Depends(require("system_config", "R"))):
    from app.shared.observability import snapshot
    return ResponseWrapper(data=snapshot())