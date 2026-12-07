"""Password akun demo: masing-masing akun punya password sendiri = nama pengguna + "123" (mis. analyst → analyst123).
Mudah diingat saat demo, tetapi tidak lagi sama untuk semua peran.

Menjalankan modul ini memperbarui akun demo yang MASIH memakai password lama "demo1234" (aman dijalankan berulang;
akun yang passwordnya sudah diganti lewat aplikasi tidak disentuh):
    docker compose exec api python -m seed.demo_passwords
"""
import logging

from sqlalchemy import select, text

from app.platform.auth import hash_password, verify_password
from app.platform.models import AppUser

log = logging.getLogger("rcip.seed")

OLD_PASSWORD = "demo1234"


def demo_password(username: str) -> str:
    """Password demo untuk satu akun: nama pengguna + 123."""
    return f"{username}123"


def apply_demo_passwords(db) -> list[str]:
    """Ganti password lama "demo1234" menjadi password per akun. Mengembalikan daftar akun yang diperbarui."""
    db.execute(text("SET LOCAL rcip.seeding = 'on'"))
    changed = []
    for u in db.scalars(select(AppUser)).all():
        if u.hashed_password and verify_password(OLD_PASSWORD, u.hashed_password):
            u.hashed_password = hash_password(demo_password(u.username))
            changed.append(u.username)
    db.flush()
    return changed


def main() -> None:
    from app.shared.database import SessionLocal
    logging.basicConfig(level=logging.INFO)
    db = SessionLocal()
    try:
        changed = apply_demo_passwords(db)
        db.commit()
    finally:
        db.close()
    if changed:
        log.info("Password diperbarui (nama pengguna + 123): %s", ", ".join(sorted(changed)))
    else:
        log.info("Tidak ada akun yang masih memakai password lama.")


if __name__ == "__main__":
    main()
