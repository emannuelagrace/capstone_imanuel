"""Pengambilan URL terkurasi (RKR-07, Q-04). BUKAN crawler: tidak ada penelusuran tautan dan tidak ada penemuan dokumen.

Dua pintu, keduanya untuk satu URL yang dipilih manusia:
  1. POST /corpus/documents/{id}/fetch         Analis mengambil satu URL sekarang juga.
  2. Daftar URL terkurasi (disetujui Manajer)  diperiksa sekali seminggu, paling banyak 15 URL, untuk versi baru.
Hasilnya selalu SEGMENTED_DRAFT; menerbitkan tetap keputusan Analis.

Pengaman: hanya sumber ACTIVE + awalan URL yang diizinkan, alamat IP privat ditolak (SSRF), robots.txt dihormati, jeda ≥ 5 detik
dan ≤ 100 permintaan per jam per host, 3 percobaan (jeda 2 s lalu 4 s), dan sumber ditangguhkan setelah 3 kegagalan berturut-turut."""
import hashlib
import ipaddress
import logging
import socket
import threading
import time
from collections import defaultdict, deque
from datetime import date, datetime, timezone
from pathlib import PurePosixPath
from typing import Optional
from urllib.parse import unquote, urljoin, urlsplit
from urllib.robotparser import RobotFileParser
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, sid, user_names
from app.corpus import services
from app.corpus.models import CuratedUrl, Document, DocumentVersion, RegulatorySource
from app.corpus.sources import normalise_url, require_active, url_allowed
from app.platform.governance import audit, enforce_maker_checker
from app.platform.models import AppUser
from app.platform.notify import notify_role
from app.platform.permissions import require
from app.shared.config import settings
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.filescan import scan_upload
from app.shared.schemas import ResponseWrapper
from app.shared.storage import put_object

log = logging.getLogger("rcip.fetcher")
router = APIRouter(prefix="/api/v1/corpus", tags=["corpus-fetch"])
MAX_BYTES, MIN_INTERVAL, MAX_PER_HOUR, MAX_WEEKLY, MAX_FAILURES = 100 * 1024 * 1024, 5.0, 100, 15, 3
RETRY_DELAYS = (2, 4)
_history: dict[str, deque] = defaultdict(deque)
_lock = threading.Lock()


def user_agent() -> str:
    return f"RCIP-Capstone/1.0 (+kontak: {settings.FETCH_CONTACT})"


def assert_public_host(url: str) -> None:
    """T6 (TRD §11.2): host harus teresolusi ke alamat publik; mencegah DNS yang mengarah ke jaringan internal."""
    host = urlsplit(url).hostname
    try:
        infos = socket.getaddrinfo(host, None)
    except (socket.gaierror, UnicodeError, TypeError):
        raise AppError(502, "FETCH_FAILED", f"Nama situs {host} tidak dapat ditemukan")
    for info in infos:
        if not ipaddress.ip_address(info[4][0].split("%")[0]).is_global:
            raise AppError(422, "URL_NOT_ALLOWED", f"Alamat jaringan privat ditolak: {host}")


def _throttle(host: str) -> None:
    with _lock:
        q, t = _history[host], time.monotonic()
        while q and t - q[0] > 3600:
            q.popleft()
        if len(q) >= MAX_PER_HOUR:
            raise AppError(429, "FETCH_RATE_LIMITED", f"Batas {MAX_PER_HOUR} permintaan per jam ke {host} tercapai; coba lagi nanti")
        wait = max(0.0, q[-1] + MIN_INTERVAL - t) if q else 0.0
        q.append(t + wait)
    if wait:
        time.sleep(wait)


def _robots_allows(client: httpx.Client, url: str) -> bool:
    rp = RobotFileParser()
    r = client.get(urljoin(url, "/robots.txt"))
    if r.status_code >= 500:
        return False
    rp.parse(r.text.splitlines() if r.status_code == 200 else [])
    return rp.can_fetch(user_agent(), url)


def _check(source: RegulatorySource, url: str) -> None:
    if not url_allowed(source, url):
        raise AppError(422, "URL_NOT_ALLOWED", f"URL tidak berada di bawah awalan yang diizinkan sumber '{source.name}'", {"url": url})
    assert_public_host(url)


def fetch(source: RegulatorySource, url: str) -> tuple[bytes, str]:
    """Unduh SATU URL. Pengalihan diperiksa ulang satu per satu terhadap allow-list dan alamat publik."""
    last: Exception | None = None
    with httpx.Client(headers={"User-Agent": user_agent()}, timeout=60, follow_redirects=False) as client:
        for attempt in range(len(RETRY_DELAYS) + 1):
            if attempt:
                time.sleep(RETRY_DELAYS[attempt - 1])
            try:
                current = url
                for _ in range(4):
                    _check(source, current)
                    if not _robots_allows(client, current):
                        raise AppError(422, "ROBOTS_DISALLOWED", "robots.txt situs ini melarang pengambilan URL tersebut; unggah berkasnya secara manual")
                    _throttle(urlsplit(current).hostname)
                    with client.stream("GET", current) as r:
                        if r.is_redirect:
                            current = normalise_url(urljoin(current, r.headers["location"]))
                            continue
                        r.raise_for_status()
                        data = bytearray()
                        for chunk in r.iter_bytes():
                            data += chunk
                            if len(data) > MAX_BYTES:
                                raise AppError(413, "FILE_TOO_LARGE", f"Berkas melebihi {MAX_BYTES // 1024 // 1024} MB")
                        return bytes(data), current
                raise AppError(502, "FETCH_FAILED", "Terlalu banyak pengalihan alamat")
            except httpx.HTTPStatusError as e:
                last = e
                if e.response.status_code < 500 and e.response.status_code != 429:
                    break  # 4xx tidak akan membaik dengan dicoba lagi
            except httpx.HTTPError as e:
                last = e
    raise AppError(502, "FETCH_FAILED", f"Gagal mengambil URL: {last}")


def _record_failure(db: Session, source: RegulatorySource, url: str, message: str) -> None:
    source.consecutive_failures = (source.consecutive_failures or 0) + 1
    audit(db, None, "FETCH_FAILED", "regulatory_source", source.id, after={"url": url, "reason": message, "consecutive": source.consecutive_failures})
    if source.consecutive_failures >= MAX_FAILURES and source.status == "ACTIVE":
        source.status = "SUSPENDED"
        audit(db, None, "SOURCE_SUSPENDED", "regulatory_source", source.id, before={"status": "ACTIVE"},
              after={"status": "SUSPENDED", "reason": f"{MAX_FAILURES} kegagalan pengambilan berturut-turut"})
        notify_role(db, "source_registry", "U", "SOURCE_SUSPENDED", f"Sumber ditangguhkan otomatis: {source.name}",
                    f"{MAX_FAILURES} kegagalan pengambilan berturut-turut. Terakhir: {message}", link="sumber",
                    object_type="regulatory_source", object_id=source.id)


def fetch_version(db: Session, doc: Document, url: str, effective_date: date, actor_id) -> dict:
    """Ambil URL lalu jalankan pipeline yang sama dengan unggahan manual. Tidak melakukan commit."""
    source = db.get(RegulatorySource, doc.source_id)
    require_active(source)
    url = normalise_url(url)
    try:
        data, final = fetch(source, url)
    except AppError as e:
        if e.code == "FETCH_FAILED":  # hanya gangguan pada situs yang dihitung; penolakan aturan bukan kesalahan situs
            _record_failure(db, source, url, e.message)
            db.commit()
        raise
    source.consecutive_failures = 0
    if b"%PDF-" not in data[:1024]:
        raise AppError(422, "INVALID_PDF", "URL harus menunjuk langsung ke berkas PDF, bukan halaman web")
    digest = hashlib.sha256(data).hexdigest()
    twin = db.execute(select(DocumentVersion, Document).join(Document, Document.id == DocumentVersion.document_id)
                      .where(DocumentVersion.sha256 == digest)).first()
    if twin:
        return {"status": "UNCHANGED", "sha256": digest, "existing_document": twin[1].canonical_number, "existing_version": twin[0].version_number}
    name = (unquote(PurePosixPath(urlsplit(final).path).name) or "regulasi.pdf")[:150]
    scan_upload(name, data)
    key = f"{doc.id}/{uuid4().hex}.pdf"
    dv, n = services.ingest_version(db, doc, "regulasi.pdf", data, effective_date, url, key, retrieved_at=datetime.now(timezone.utc))
    dv.file_name, dv.mime_type, dv.size_bytes, dv.uploaded_by = name, "application/pdf", len(data), actor_id
    if not put_object(key, data, content_type="application/pdf"):
        raise AppError(503, "STORAGE_UNAVAILABLE", "Berkas gagal disimpan")
    audit(db, actor_id, "VERSION_FETCHED", "document_version", dv.id, object_version=dv.version_number,
          after={"url": url, "final_url": final, "sha256": digest, "size_bytes": len(data), "provisions": n})
    return {"status": "DRAFT_CREATED", "version_id": str(dv.id), "version_number": dv.version_number, "provisions_created": n,
            "sha256": digest, "extraction_method": dv.extraction_method, "ocr_pages": dv.ocr_pages}


class FetchIn(BaseModel):
    url: str
    effective_date: date


class CuratedIn(BaseModel):
    document_id: str
    url: str


class DecisionIn(BaseModel):
    outcome: str
    reason: Optional[str] = None


@router.post("/documents/{doc_id}/fetch", response_model=ResponseWrapper[dict])
def fetch_document(doc_id: str, body: FetchIn, db: Session = Depends(get_db), user: AppUser = Depends(require("ingestion", "X"))):
    from app.corpus.sync import auto_export
    res = fetch_version(db, get_or_404(db, Document, doc_id), body.url, body.effective_date, user.id)
    db.commit()
    if res["status"] == "DRAFT_CREATED":
        auto_export(db, doc_id)
    return ResponseWrapper(data=res)


@router.get("/curated-urls", response_model=ResponseWrapper[list])
def list_curated(db: Session = Depends(get_db), _: AppUser = Depends(require("source_registry", "R"))):
    names = user_names(db)
    return ResponseWrapper(data=[{
        "id": str(c.id), "document_id": str(d.id), "document": d.canonical_number, "url": c.url, "state": c.state,
        "proposed_by": names.get(sid(c.proposed_by)), "proposed_by_id": sid(c.proposed_by), "approved_by": names.get(sid(c.approved_by)),
        "last_checked_at": iso(c.last_checked_at), "last_result": c.last_result}
        for c, d in db.execute(select(CuratedUrl, Document).join(Document, Document.id == CuratedUrl.document_id).order_by(CuratedUrl.proposed_at.desc())).all()])


@router.post("/curated-urls", response_model=ResponseWrapper[dict])
def propose_curated(body: CuratedIn, db: Session = Depends(get_db), user: AppUser = Depends(require("ingestion", "C"))):
    doc = get_or_404(db, Document, body.document_id)
    source, url = db.get(RegulatorySource, doc.source_id), normalise_url(body.url)
    require_active(source)
    if not url_allowed(source, url):
        raise AppError(422, "URL_NOT_ALLOWED", f"URL tidak berada di bawah awalan yang diizinkan sumber '{source.name}'")
    if db.scalar(select(CuratedUrl.id).where(CuratedUrl.url == url)):
        raise AppError(409, "DUPLICATE_URL", "URL ini sudah ada pada daftar terkurasi")
    c = CuratedUrl(document_id=doc.id, url=url, proposed_by=user.id)
    db.add(c)
    db.flush()
    audit(db, user.id, "CURATED_URL_PROPOSED", "curated_url", c.id, after={"url": url, "document_id": str(doc.id)})
    notify_role(db, "source_registry", "A", "APPROVAL_REQUESTED", f"URL terkurasi menunggu persetujuan: {doc.canonical_number}", url,
                link="sumber", object_type="curated_url", object_id=c.id)
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state})


@router.post("/curated-urls/{cid}/decision", response_model=ResponseWrapper[dict])
def decide_curated(cid: str, body: DecisionIn, db: Session = Depends(get_db), user: AppUser = Depends(require("source_registry", "A"))):
    c = get_or_404(db, CuratedUrl, cid)
    if c.state != "PENDING_APPROVAL":
        raise AppError(409, "INVALID_STATE", f"URL berstatus {c.state}")
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED" and not (body.reason or "").strip():
        raise AppError(422, "REASON_REQUIRED", "Alasan penolakan wajib diisi")
    enforce_maker_checker(user.id, c.proposed_by, None, "curated_url", c.id)
    if body.outcome == "APPROVED":
        active = db.scalar(select(func.count()).select_from(CuratedUrl).where(CuratedUrl.state == "ACTIVE")) or 0
        if active >= MAX_WEEKLY:
            raise AppError(409, "CURATED_LIMIT", f"Batas {MAX_WEEKLY} URL aktif tercapai; nonaktifkan salah satu dulu")
    c.state, c.approved_by, c.approved_at = ("ACTIVE" if body.outcome == "APPROVED" else "REJECTED"), user.id, now()
    audit(db, user.id, f"CURATED_URL_{body.outcome}", "curated_url", c.id, after={"state": c.state, "reason": body.reason})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state})


@router.post("/curated-urls/{cid}/disable", response_model=ResponseWrapper[dict])
def disable_curated(cid: str, db: Session = Depends(get_db), user: AppUser = Depends(require("source_registry", "U"))):
    c = get_or_404(db, CuratedUrl, cid)
    before, c.state = {"state": c.state}, "DISABLED"
    audit(db, user.id, "CURATED_URL_DISABLED", "curated_url", c.id, before=before, after={"state": c.state})
    db.commit()
    return ResponseWrapper(data={"id": str(c.id), "state": c.state})


def check_curated(db: Session) -> list[dict]:
    """Pekerjaan mingguan: periksa URL yang SUDAH disetujui (maks. 15). Berkas berubah → draf versi baru untuk ditinjau Analis."""
    out = []
    ids = db.scalars(select(CuratedUrl.id).where(CuratedUrl.state == "ACTIVE")
                     .order_by(CuratedUrl.last_checked_at.nullsfirst()).limit(MAX_WEEKLY)).all()
    for cid in ids:
        c = db.get(CuratedUrl, cid)
        doc = db.get(Document, c.document_id)
        try:
            # tanggal berlaku versi baru belum diketahui mesin: dipakai tanggal versi terakhir, wajib diperiksa Analis sebelum terbit
            last = db.scalar(select(DocumentVersion.effective_date).where(DocumentVersion.document_id == doc.id)
                             .order_by(DocumentVersion.version_number.desc()).limit(1)) or date.today()
            res = fetch_version(db, doc, c.url, last, None)
        except AppError as e:
            db.rollback()
            res = {"status": "FAILED", "error": e.message}
        except Exception as e:  # noqa: BLE001 - satu URL gagal tidak menghentikan yang lain
            db.rollback()
            log.exception("URL terkurasi gagal: %s", cid)
            res = {"status": "FAILED", "error": str(e)[:200]}
        c = db.get(CuratedUrl, cid)
        c.last_checked_at, c.last_result, c.last_sha256 = now(), res["status"], res.get("sha256") or c.last_sha256
        if res["status"] == "DRAFT_CREATED":
            notify_role(db, "document_version", "C", "CURATED_UPDATE", f"Berkas baru pada URL terkurasi: {doc.canonical_number}",
                        "Draf versi dibuat. Periksa teks dan tanggal berlakunya sebelum menerbitkan.", link="regulasi",
                        object_type="document_version", object_id=res["version_id"])
        db.commit()
        out.append({"url": c.url, **res})
    return out
