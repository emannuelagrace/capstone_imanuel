"""Pemeriksaan keamanan berkas unggahan (FR-EVR-002 (a), FR-RKM-002, E11.2).

Dua lapis:
1. Pemeriksaan statis (selalu jalan): ekstensi berbahaya, tanda tangan executable, dan string uji EICAR di SELURUH isi berkas.
2. ClamAV lewat protokol INSTREAM bila CLAMAV_HOST diisi (docker-compose menyediakan layanan `clamav`).
   Bila ClamAV wajib (CLAMAV_REQUIRED=true) tetapi tidak dapat dihubungi, unggahan ditolak, bukan diloloskan.
Berkas yang gagal tidak pernah ditulis ke penyimpanan."""
import logging
import socket
import struct

from app.shared.config import settings
from app.shared.errors import AppError

log = logging.getLogger("rcip.filescan")
BLOCKED_EXT = {".exe", ".dll", ".bat", ".cmd", ".com", ".msi", ".ps1", ".sh", ".js", ".vbs", ".jar", ".scr", ".apk"}
SIGNATURES = {b"MZ": "Windows executable", b"\x7fELF": "ELF executable", b"#!": "skrip shell"}
EICAR = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"
CHUNK = 64 * 1024


def clamav_scan(data: bytes) -> str | None:
    """Kembalikan nama ancaman, atau None bila bersih. OSError bila clamd tidak dapat dihubungi."""
    with socket.create_connection((settings.CLAMAV_HOST, settings.CLAMAV_PORT), timeout=30) as s:
        s.sendall(b"zINSTREAM\0")
        for i in range(0, len(data), CHUNK):
            part = data[i:i + CHUNK]
            s.sendall(struct.pack(">I", len(part)) + part)
        s.sendall(struct.pack(">I", 0))
        reply = b""
        while not reply.endswith(b"\0"):
            got = s.recv(4096)
            if not got:
                break
            reply += got
    msg = reply.rstrip(b"\0").decode("utf-8", "replace")
    if msg.endswith("FOUND"):
        return msg.split(":", 1)[-1].replace("FOUND", "").strip()
    if not msg.endswith("OK"):
        raise OSError(f"Jawaban ClamAV tidak dikenal: {msg[:120]}")
    return None


def scan_upload(filename: str, data: bytes) -> None:
    name = filename.lower()
    ext = name[name.rfind("."):] if "." in name else ""
    if ext in BLOCKED_EXT:
        raise AppError(422, "SCAN_FAILED", f"Jenis berkas {ext} tidak diizinkan")
    for sig, label in SIGNATURES.items():
        if data.startswith(sig):
            raise AppError(422, "SCAN_FAILED", f"Berkas dikarantina: terdeteksi {label}")
    if EICAR in data:
        raise AppError(422, "SCAN_FAILED", "Berkas dikarantina: terdeteksi tanda uji malware (EICAR)")
    if not settings.CLAMAV_HOST:
        return
    try:
        threat = clamav_scan(data)
    except OSError as e:
        log.warning("ClamAV tidak dapat dihubungi: %s", e)
        if settings.CLAMAV_REQUIRED:
            raise AppError(503, "SCANNER_UNAVAILABLE", "Pemindai malware tidak tersedia; unggahan ditolak. Coba lagi nanti.")
        return
    if threat:
        raise AppError(422, "SCAN_FAILED", f"Berkas dikarantina: terdeteksi {threat}")
