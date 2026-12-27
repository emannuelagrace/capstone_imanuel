import hashlib
import hmac
import secrets
import uuid
from datetime import datetime, timedelta, timezone

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
import jwt
from sqlalchemy.orm import Session

from app.platform.models import AppUser, UserSession
from app.shared.config import settings
from app.shared.database import get_db
from app.shared.errors import AppError

bearer = HTTPBearer(auto_error=False)


_argon = PasswordHasher()  # Argon2id dengan parameter bawaan argon2-cffi (TRD §11.3)


def hash_password(password: str) -> str:
    return _argon.hash(password)


def needs_rehash(stored: str) -> bool:
    """True untuk hash PBKDF2 lama atau parameter Argon2 lama → diperbarui saat login berikutnya berhasil."""
    return not stored.startswith("$argon2id$") or _argon.check_needs_rehash(stored)


def verify_password(password: str, stored: str) -> bool:
    if stored.startswith("$argon2"):
        try:
            return _argon.verify(stored, password)
        except (VerificationError, InvalidHashError):
            return False
    try:  # hash PBKDF2 lama tetap diterima agar akun yang sudah ada tidak terkunci
        _, iterations, salt, digest = stored.split("$")
        calc = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), int(iterations))
        return hmac.compare_digest(calc.hex(), digest)
    except ValueError:
        return False


def create_token(user: AppUser, session_id=None) -> str:
    exp = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    return jwt.encode({"sub": str(user.id), "role": user.role, "roles": (user.roles or [user.role]), "exp": exp,
                       "jti": str(uuid.uuid4()), "sid": str(session_id) if session_id else None},
                      settings.JWT_SECRET_KEY, algorithm=settings.JWT_ALGORITHM)


def _hash_refresh(secret: str) -> str:
    return hashlib.sha256(secret.encode()).hexdigest()


def open_session(db: Session, user: AppUser, ip=None, user_agent=None) -> tuple[UserSession, str]:
    """Buat sesi baru. Refresh token = '<id sesi>.<rahasia>'; hanya hash rahasianya yang disimpan."""
    secret = secrets.token_urlsafe(48)
    s = UserSession(user_id=user.id, refresh_hash=_hash_refresh(secret), ip=ip, user_agent=user_agent,
                    expires_at=datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS))
    db.add(s)
    db.flush()
    return s, f"{s.id}.{secret}"


def rotate_session(db: Session, refresh_token: str) -> tuple[AppUser, UserSession, str]:
    """Tukar refresh token dengan yang baru. Token lama yang dipakai ulang = tanda pencurian → sesi dicabut."""
    from app.platform.governance import audit
    denied = AppError(401, "SESSION_EXPIRED", "Sesi berakhir; silakan masuk kembali")
    try:
        sid, secret = refresh_token.split(".", 1)
        s = db.get(UserSession, uuid.UUID(sid), with_for_update=True)
    except ValueError:
        raise denied
    now = datetime.now(timezone.utc)
    if s is None or s.revoked_at:
        raise denied
    user = db.get(AppUser, s.user_id)
    reason = None
    if s.expires_at <= now:
        reason = "EXPIRED"
    elif not hmac.compare_digest(s.refresh_hash, _hash_refresh(secret)):
        reason = "REFRESH_TOKEN_REUSED"
    elif user is None or not user.is_active:
        reason = "ACCOUNT_DISABLED"
    if reason:
        s.revoked_at, s.revoke_reason = now, reason
        audit(db, s.user_id, "SESSION_EXPIRED", "auth", s.user_id, after={"reason": reason, "session_id": str(s.id)})
        db.commit()
        raise denied
    secret = secrets.token_urlsafe(48)
    s.refresh_hash, s.last_used_at = _hash_refresh(secret), now
    return user, s, f"{s.id}.{secret}"


def revoke_sessions(db: Session, user_id, reason: str) -> int:
    n = 0
    for s in db.query(UserSession).filter(UserSession.user_id == user_id, UserSession.revoked_at.is_(None)):
        s.revoked_at, s.revoke_reason = datetime.now(timezone.utc), reason
        n += 1
    return n


def current_user(cred: HTTPAuthorizationCredentials = Depends(bearer), db: Session = Depends(get_db)) -> AppUser:
    if cred is None:
        raise AppError(401, "UNAUTHENTICATED", "Token tidak ditemukan")
    try:
        claims = jwt.decode(cred.credentials, settings.JWT_SECRET_KEY, algorithms=[settings.JWT_ALGORITHM])
        user = db.get(AppUser, uuid.UUID(claims["sub"]))
    except (jwt.PyJWTError, ValueError, KeyError):
        raise AppError(401, "UNAUTHENTICATED", "Token tidak valid atau kedaluwarsa")
    if user is None:
        raise AppError(401, "UNAUTHENTICATED", "Pengguna tidak ditemukan")
    if not user.is_active:  # akun dinonaktifkan Administrator → token yang sudah terbit pun langsung tidak berlaku
        raise AppError(401, "UNAUTHENTICATED", "Akun dinonaktifkan")
    if claims.get("sid"):  # denylist: sesi yang sudah logout/dicabut membuat token aksesnya langsung tidak berlaku
        s = db.get(UserSession, uuid.UUID(claims["sid"]))
        if s is None or s.revoked_at:
            raise AppError(401, "SESSION_REVOKED", "Sesi sudah diakhiri; silakan masuk kembali")
    return user


def require_roles(*roles):
    """Otorisasi server-side. Tanpa argumen = cukup terautentikasi."""
    allowed = {str(r) for r in roles}

    def dep(user: AppUser = Depends(current_user)) -> AppUser:
        user_roles = set(user.roles or [user.role])
        if allowed and not user_roles.intersection(allowed):
            raise AppError(403, "FORBIDDEN", f"Peran {sorted(user_roles)} tidak diizinkan untuk aksi ini")
        return user

    return dep