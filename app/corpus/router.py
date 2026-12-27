from typing import Optional
from urllib.parse import quote
import hashlib

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel
import uuid  # untuk object_id audit dokumen/versi yang dihapus

from datetime import date, datetime, time, timezone
from sqlalchemy import func, select  # func.count() untuk menghitung rujukan
from sqlalchemy.exc import DBAPIError  # menangkap penolakan foreign key / trigger DB
from sqlalchemy.orm import Session
from pathlib import Path
from uuid import uuid4

from app.corpus import catalog, services
from app.corpus.units import as_dicts
from app.corpus.models import (Change, ChangeSet, Document, DocumentVersion, Provision, ProvisionVersion, RegulatorySource,
                               TaxonomyLabel, VersionWithdrawal)
from app.corpus.sources import get_source, normalise_url, require_active, url_allowed
from app.platform.auth import current_user
from app.platform.events import publish as publish_event
from app.platform.governance import audit
from app.platform.models import AppUser
from app.platform.permissions import allows, require, require_any
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import CitationResolveRequest, CitationResolveResponse, ResponseWrapper
from app.shared.storage import get_object, object_exists, put_object
from app.shared.vocabularies import InstrumentType, VersionState

router = APIRouter(tags=["corpus"])
# Otorisasi memakai matriks RBAC (app/shared/rbac_matrix.py): tiap endpoint menyebut kapabilitas + huruf aksi tabel.


class DocumentCreate(BaseModel):
    canonical_number: str
    instrument_type: InstrumentType = InstrumentType.POJK   # kosakata tertutup (DQ-02)
    issuer: str = "Otoritas Jasa Keuangan"
    title_id: str
    source_id: Optional[str] = None  # sumber terdaftar (menu Sumber regulasi); wajib ACTIVE
    source_category: str = "OJK"     # kompatibilitas lama: dipakai bila source_id kosong
    base_url: str = "https://www.ojk.go.id"
    # metadata katalog (opsional)
    year: Optional[int] = None               # bila kosong, diambil dari akhir nomor regulasi
    enacted_date: Optional[date] = None      # tanggal penetapan
    promulgated_date: Optional[date] = None  # tanggal pengundangan
    gazette_ref: Optional[str] = None        # rujukan lembaran/berita negara
    is_synthetic: bool = False               # teks buatan untuk demo, selalu ditandai di layar dan laporan
    unverified_source: bool = False          # RKR-06: belum dapat diverifikasi pada portal resmi → memblokir laporan

class DocumentUpdate(BaseModel):
    """Ubah data dokumen. Nomor regulasi hanya boleh diubah selama belum ada versi yang pernah terbit.
    Field katalog (tahun, tanggal, lembaran) boleh dikosongkan dengan mengirim null."""
    canonical_number: Optional[str] = None
    title_id: Optional[str] = None
    instrument_type: Optional[InstrumentType] = None
    unverified_source: Optional[bool] = None
    issuer: Optional[str] = None
    year: Optional[int] = None
    enacted_date: Optional[date] = None
    promulgated_date: Optional[date] = None
    gazette_ref: Optional[str] = None


class VersionUpdate(BaseModel):
    effective_date: date


def _check_year(year: Optional[int]) -> None:
    if year is not None and not 1945 <= year <= 2100:
        raise AppError(422, "BAD_YEAR", "Tahun harus antara 1945 dan 2100", {"field": "year"})


def _doc_snapshot(doc: Document) -> dict:
    """Isi data dokumen yang bisa diubah, aman untuk jejak audit (tanggal → teks)."""
    return {"canonical_number": doc.canonical_number, "title_id": doc.title_id, "instrument_type": doc.instrument_type,
            "issuer": doc.issuer, "year": doc.year,
            "enacted_date": str(doc.enacted_date) if doc.enacted_date else None,
            "promulgated_date": str(doc.promulgated_date) if doc.promulgated_date else None,
            "gazette_ref": doc.gazette_ref, "unverified_source": doc.unverified_source}


class ProvisionCorrection(BaseModel):
    text: str


class ChangeRequest(BaseModel):
    base_version_id: str
    new_version_id: str


def _get(db: Session, model, id_):
    try:
        obj = db.get(model, id_)
    except Exception:  # id bukan UUID valid
        db.rollback()
        obj = None
    if obj is None:
        raise AppError(404, "NOT_FOUND", f"{model.__name__} tidak ditemukan")
    return obj


def _share(db: Session, doc_id=None) -> None:
    """Ekspor otomatis dokumen ke data/korpus setelah perubahan tersimpan, agar bisa dibagikan ke tim lewat Git.
    doc_id kosong = dokumen baru saja dihapus (tulis penanda hapus)."""
    from app.corpus.sync import auto_export
    auto_export(db, doc_id)


@router.post("/api/v1/citations/resolve", response_model=ResponseWrapper[CitationResolveResponse])
def resolve(payload: CitationResolveRequest, db: Session = Depends(get_db), _: AppUser = Depends(current_user)):
    """KONTRAK ANTAR-MODUL (dibekukan Minggu 4)."""
    return ResponseWrapper(data=services.resolve_citations(db, payload.provision_version_ids))


@router.post("/api/v1/corpus/documents", response_model=ResponseWrapper[dict])
def create_document(body: DocumentCreate, db: Session = Depends(get_db),
                    user: AppUser = Depends(require("source_registry", "C"))):  # Registri Regulatory Source: C = RA, Admin
    number, title = catalog.normalise_number(body.canonical_number), catalog.normalise_title(body.title_id)
    if not number or not title:
        raise AppError(422, "VALIDATION_ERROR", "Nomor regulasi dan judul wajib diisi", {"field": "canonical_number"})
    _check_year(body.year)
    number = catalog.qualify_number(number, body.instrument_type.value)
    # FR-RKM-008 (c): nomor yang sama setelah dinormalisasi diblokir, dan dokumen yang sudah ada disebutkan
    twin = catalog.find_same_number(db, number)
    if twin:
        raise AppError(409, "DUPLICATE", f"Nomor regulasi sudah terdaftar: {twin.canonical_number} — {twin.title_id}",
                       {"existing_document_id": str(twin.id), "existing_document": twin.canonical_number,
                        "existing_title": twin.title_id})
    if body.source_id:  # FR-RKM-001: dokumen terikat ke sumber terdaftar yang ACTIVE
        src = get_source(db, body.source_id)
    else:  # kompatibilitas lama (seed, tes): sumber dicari/dibuat dari kategori
        src = services.get_or_create_source(db, body.source_category, body.source_category, body.issuer, body.base_url)
    require_active(src)
    doc = Document(source_id=src.id, canonical_number=number, instrument_type=body.instrument_type.value,
                   is_synthetic=body.is_synthetic, unverified_source=body.unverified_source,
                   issuer=body.issuer, title_id=title, year=body.year or catalog.extract_year(number),
                   enacted_date=body.enacted_date, promulgated_date=body.promulgated_date,
                   gazette_ref=(body.gazette_ref or "").strip() or None)
    db.add(doc)
    db.flush()
    from app.corpus.review import suggest_labels
    suggest_labels(db, doc)
    audit(db, user.id, "DOCUMENT_CREATED", "document", doc.id, after={"source": src.name})
    db.commit()
    _share(db, doc.id)  # dokumen baru langsung terlihat oleh tim setelah di-push
    return ResponseWrapper(data={"id": str(doc.id)})


@router.get("/api/v1/corpus/documents", response_model=ResponseWrapper[list])
def list_documents(db: Session = Depends(get_db),
                   user: AppUser = Depends(require_any(("source_registry", "R"), ("document_version", "R")))):
    # Registri sumber + Document Version: dapat dibaca semua peran kecuali Pemilik Bisnis/Kontrol (yang memakai Pencarian korpus)
    out = []
    sources = {s.id: s for s in db.scalars(select(RegulatorySource))}
    # permintaan tarik versi yang menunggu Manajer, per versi
    pending_wd = {w.document_version_id: w for w in db.scalars(select(VersionWithdrawal).where(VersionWithdrawal.state == "PENDING"))}
    # urutkan dari dokumen yang paling baru didaftarkan; bila waktunya sama, urut nomor regulasi
    for d in db.scalars(select(Document).order_by(Document.created_at.desc(), Document.canonical_number)):
        vs = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == d.id)
                        .order_by(DocumentVersion.version_number)).all()
        labels = [{"dimension": lb.dimension, "value": lb.value, "state": lb.state}
                  for lb in db.scalars(select(TaxonomyLabel).where(TaxonomyLabel.document_id == d.id,
                                                                   TaxonomyLabel.state != "REMOVED"))
                  ] if allows(user, "taxonomy", "R") else []  # label hanya untuk peran yang berhak membaca Taxonomy
        src = sources.get(d.source_id)
        out.append({"id": str(d.id), "canonical_number": d.canonical_number, "title_id": d.title_id,
                    "status": d.status, "instrument_type": d.instrument_type, "issuer": d.issuer, "labels": labels,
                    "created_at": d.created_at.isoformat() if d.created_at else None,
                    "year": d.year, "enacted_date": str(d.enacted_date) if d.enacted_date else None,
                    "promulgated_date": str(d.promulgated_date) if d.promulgated_date else None,
                    "gazette_ref": d.gazette_ref, "is_synthetic": d.is_synthetic, "unverified_source": d.unverified_source,
                    # FR-RKM-008 (a): nomor yang tidak sesuai pola jenis instrumen diterima, tetapi ditandai
                    "number_anomaly": catalog.number_anomaly(d.canonical_number, d.instrument_type),
                                        # FR-RKM-010: dasar status (relasi / tanggal / override manual) beserta justifikasinya
                    "status_basis": d.status_basis, "status_justification": d.status_justification,
                    "transitional_note": d.transitional_note,
                    "status_changed_at": d.status_changed_at.isoformat() if d.status_changed_at else None,
                    "source": {"id": str(src.id), "name": src.name, "status": src.status} if src else None,
                    "versions": [{"id": str(v.id), "version_number": v.version_number, "state": v.state,
                                  "effective_date": str(v.effective_date),
                                  # cara teks versi diperoleh → UI menampilkan "teks via OCR"
                                  "extraction_method": v.extraction_method,
                                  # provenans (FR-RKM-002): asal & berkas aslinya
                                  "origin_url": v.origin_url, "file_name": v.file_name,
                                  "size_bytes": v.size_bytes, "has_file": object_exists(v.canonical_text_ref),
                                  "retrieved_at": v.retrieved_at.date().isoformat() if v.retrieved_at else None,
                                  "withdrawal": _withdrawal_dto(pending_wd[v.id]) if v.id in pending_wd else None}
                                 for v in vs]})
    return ResponseWrapper(data=out)


@router.post("/api/v1/corpus/documents/{doc_id}/versions",
             response_model=ResponseWrapper[dict])
async def upload_version(
    doc_id: str,
    file: UploadFile = File(...),
    effective_date: date = Form(...),
    origin_url: str = Form(...),  # FR-RKM-002: URL asal wajib, juga untuk unggahan manual
    retrieved_at: Optional[date] = Form(None),  # BR-RKM-002-1: tanggal pengambilan wajib (dicek di bawah agar pesannya jelas)
    db: Session = Depends(get_db),
    user: AppUser = Depends(require("ingestion", "X"))  # Ingestion dokumen: X = Analis Regulasi, Administrator Sistem
):
    doc = _get(db, Document, doc_id)

    # 0. Provenans: URL asal wajib berformat http(s); sumber dokumen harus ACTIVE
    if not origin_url.strip():
        raise AppError(422, "ORIGIN_URL_REQUIRED", "URL asal wajib diisi, juga untuk unggahan manual",
                       {"field": "origin_url"})
    origin_url = normalise_url(origin_url)
    if retrieved_at is None:
        raise AppError(422, "RETRIEVED_AT_REQUIRED", "Tanggal pengambilan berkas wajib diisi (BR-RKM-002-1)",
                       {"field": "retrieved_at"})
    if retrieved_at > date.today():
        raise AppError(422, "RETRIEVED_AT_FUTURE", "Tanggal pengambilan tidak boleh di masa depan", {"field": "retrieved_at"})
    source = db.get(RegulatorySource, doc.source_id)
    require_active(source)

    # 1. Validasi nama dan ekstensi file
    original_name = (file.filename or "").replace("\\", "/")
    filename = Path(original_name).name
    suffix = Path(filename).suffix.lower()

    if suffix not in {".pdf", ".txt"}:
        raise AppError(
            415,
            "UNSUPPORTED_FILE",
            "Format unggahan harus PDF atau TXT"
        )

    # 2. Membaca isi file
    data = await file.read()

    if not data:
        raise AppError(
            422,
            "EMPTY_FILE",
            "Berkas yang diunggah kosong"
        )

    # 3. Membatasi ukuran file maksimal 100 MB
    if len(data) > 100 * 1024 * 1024:
        raise AppError(
            413,
            "FILE_TOO_LARGE",
            "Ukuran berkas maksimum adalah 100 MB"
        )

    # 4. Memeriksa signature PDF
    if suffix == ".pdf" and b"%PDF-" not in data[:1024]:
        raise AppError(
            422,
            "INVALID_PDF",
            "Berkas tidak memiliki signature PDF yang valid"
        )

    # 4a. Pemindaian malware, sama dengan unggahan bukti
    from app.shared.filescan import scan_upload
    scan_upload(filename, data)

    # 4b. FR-RKM-002: berkas yang identik byte-per-byte sudah ada di korpus → tolak sebagai duplikat
    digest = hashlib.sha256(data).hexdigest()
    twin = db.execute(select(DocumentVersion, Document).join(Document, Document.id == DocumentVersion.document_id)
                      .where(DocumentVersion.sha256 == digest)).first()
    if twin:
        tv, td = twin
        audit(db, user.id, "DUPLICATE_SUSPECTED", "document", doc.id,
              after={"sha256": digest, "existing_document": td.canonical_number, "existing_version": tv.version_number})
        db.commit()
        raise AppError(409, "DUPLICATE_SUSPECTED",
                       f"Berkas yang sama persis sudah ada: {td.canonical_number} versi {tv.version_number}",
                       {"existing_document_id": str(td.id), "existing_version_id": str(tv.id),
                        "existing_document": td.canonical_number, "existing_version": tv.version_number})

    # 5. Membuat nama objek penyimpanan yang unik
    safe_doc = "".join(
        c if c.isalnum() or c in "-_" else "_"
        for c in doc.canonical_number
    )

    key = f"{safe_doc}/{uuid4().hex}{suffix}"

    content_type = (
        "application/pdf"
        if suffix == ".pdf"
        else "text/plain; charset=utf-8"
    )

    # 6. Ekstraksi teks dan segmentasi pasal
    dv, n = services.ingest_version(
        db,
        doc,
        filename,
        data,
        effective_date,
         origin_url,
        key,
        retrieved_at=datetime.combine(retrieved_at, time.min, tzinfo=timezone.utc)
    )


    # 6b. Provenans berkas (FR-RKM-002)
    dv.file_name, dv.mime_type, dv.size_bytes, dv.uploaded_by = filename, content_type, len(data), user.id

    # 7. Menyimpan file ke storage
    if not put_object(key, data, content_type=content_type):
        db.rollback()
        raise AppError(
            503,
            "STORAGE_UNAVAILABLE",
            "Berkas gagal disimpan. Periksa konfigurasi "
            "dan hak akses storage."
        )

    # 8. Mencatat aktivitas upload
    audit(
        db,
        user.id,
        "VERSION_INGESTED",
        "document_version",
        dv.id,
        after={"provisions": n, "method": dv.extraction_method,  # catat juga cara teks diperoleh
               "origin_url": origin_url, "file": filename, "sha256": digest, "size_bytes": len(data)}
    )
    # FR-RKM-004: catat di jejak audit bahwa OCR dipakai dan di halaman mana
    if dv.ocr_pages:
        audit(db, user.id, "OCR_INVOKED", "document_version", dv.id, after={"pages": dv.ocr_pages})

        # 9. Menyimpan transaksi database
    db.commit()
    _share(db, doc.id)  # versi draf ikut dibagikan ke tim (data/korpus)

    return ResponseWrapper(
        data={
            "version_id": str(dv.id),
            "version_number": dv.version_number,
            "provisions_created": n,
            "state": dv.state,
            "extraction_method": dv.extraction_method,  # dipakai UI untuk menampilkan notifikasi OCR
            "ocr_pages": dv.ocr_pages,
            # URL asal di luar awalan yang diizinkan sumber → diterima, tetapi UI memberi peringatan
            "origin_outside_source": not url_allowed(source, origin_url)
        }
    )


@router.get("/api/v1/corpus/versions/{version_id}/file")
def version_file(version_id: str, db: Session = Depends(get_db),
                 _: AppUser = Depends(require("document_version", "R"))):  # Document Version: R = semua kecuali Pemilik
    """Berkas asli (PDF/TXT) sebuah versi, untuk dibandingkan dengan teks pasal (mis. memeriksa hasil OCR)."""
    dv = _get(db, DocumentVersion, version_id)
    data = get_object(dv.canonical_text_ref) if dv.canonical_text_ref else None
    if data is None:
        raise AppError(404, "FILE_NOT_STORED", "Berkas asli versi ini tidak tersimpan (mis. data sintetis)")
    name = dv.file_name or Path(dv.canonical_text_ref).name
    media = dv.mime_type or ("application/pdf" if name.lower().endswith(".pdf") else "text/plain; charset=utf-8")
    # inline: dibuka di tab browser, bukan langsung diunduh
    return Response(content=data, media_type=media,
                    headers={"Content-Disposition": f"inline; filename*=UTF-8''{quote(name)}"})


@router.patch("/api/v1/corpus/documents/{doc_id}", response_model=ResponseWrapper[dict])
def update_document(doc_id: str, body: DocumentUpdate, db: Session = Depends(get_db),
                    user: AppUser = Depends(require("doc_status", "U"))):  # data dokumen: U = Analis Regulasi
    """Perbaiki judul/jenis/penerbit kapan saja; nomor regulasi hanya selama belum pernah terbit
    (versi terbit sudah disitasi kewajiban & laporan dengan nomor itu)."""
    doc = _get(db, Document, doc_id)
    before = _doc_snapshot(doc)
    core = body.model_dump(exclude_none=True, include={"canonical_number", "title_id", "instrument_type", "issuer"}, mode="json")
    changes: dict = {k: v.strip() for k, v in core.items()}
    if any(not v for v in changes.values()):
        raise AppError(422, "VALIDATION_ERROR", "Isian tidak boleh kosong", {"fields": [k for k, v in changes.items() if not v]})
    if "title_id" in changes:
        changes["title_id"] = catalog.normalise_title(changes["title_id"])
    if "canonical_number" in changes:
        changes["canonical_number"] = catalog.qualify_number(catalog.normalise_number(changes["canonical_number"]),
                                                             changes.get("instrument_type") or doc.instrument_type)
    # field katalog: hanya yang dikirim; null = kosongkan
    sent = body.model_fields_set
    if "year" in sent:
        _check_year(body.year)
        changes["year"] = body.year
    for f in ("enacted_date", "promulgated_date"):
        if f in sent:
            changes[f] = getattr(body, f)
    if body.unverified_source is not None:
        changes["unverified_source"] = body.unverified_source
    if "gazette_ref" in sent:
        changes["gazette_ref"] = (body.gazette_ref or "").strip() or None
    new_number = changes.get("canonical_number")
    if new_number and new_number != doc.canonical_number:
        frozen = db.scalar(select(func.count()).select_from(DocumentVersion).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.state.in_(("PUBLISHED", "WITHDRAWN"))))
        if frozen:
            raise AppError(409, "NUMBER_FROZEN", "Nomor regulasi tidak dapat diubah karena dokumen pernah terbit")
        twin = catalog.find_same_number(db, new_number, exclude_id=doc.id)
        if twin:
            raise AppError(409, "DUPLICATE", f"Nomor regulasi sudah terdaftar: {twin.canonical_number} — {twin.title_id}",
                           {"existing_document_id": str(twin.id), "existing_document": twin.canonical_number,
                            "existing_title": twin.title_id})
    for k, v in changes.items():
        setattr(doc, k, v)
    after = _doc_snapshot(doc)
    if after == before:
        return ResponseWrapper(data={"id": str(doc.id), "changed": False})
    audit(db, user.id, "DOCUMENT_UPDATED", "document", doc.id, before=before, after=after)
    db.commit()
    _share(db, doc.id)  # perubahan (termasuk ganti nomor) ikut dibagikan ke tim
    return ResponseWrapper(data={"id": str(doc.id), "changed": True})


@router.get("/api/v1/corpus/versions/{version_id}/provisions", response_model=ResponseWrapper[list])
def list_provisions(version_id: str, db: Session = Depends(get_db),
                    _: AppUser = Depends(require("document_version", "R"))):
    _get(db, DocumentVersion, version_id)
    rows = db.execute(select(ProvisionVersion, Provision)
                      .join(Provision, Provision.id == ProvisionVersion.provision_id)
                      .where(ProvisionVersion.document_version_id == version_id)
                      .order_by(ProvisionVersion.sequence)).all()
    return ResponseWrapper(data=[{"provision_version_id": str(pv.id), "number_label": p.number_label,
                                  "path": p.hierarchical_path, "text": pv.text,
                                  "confidence": float(pv.segmentation_confidence),
                                  "corrected_by_human": pv.corrected_by_human,
                                  "low_confidence_text": pv.low_confidence_text,  # true → badge "Teks OCR" di UI
                                  "namespace": p.namespace,           # AMENDING = instruksi peraturan perubahan
                                  "units": as_dicts(pv.text)          # ayat/huruf/angka yang dapat disitasi
                                  } for pv, p in rows])


@router.patch("/api/v1/corpus/provision-versions/{pv_id}", response_model=ResponseWrapper[dict])
def correct_provision(pv_id: str, body: ProvisionCorrection, db: Session = Depends(get_db),
                      user: AppUser = Depends(require("provision_correction", "U"))):  # Koreksi segmentasi: U = Analis
    pv = _get(db, ProvisionVersion, pv_id)
    dv = db.get(DocumentVersion, pv.document_version_id)
    if dv.state not in (VersionState.SEGMENTED_DRAFT.value, VersionState.UNDER_CORRECTION.value):
        raise AppError(409, "VERSION_IMMUTABLE", "Versi yang sudah dipublikasikan tidak dapat diubah")
    # validasi + koreksi sekaligus menghapus tanda OCR
    if not body.text.strip():  # cegah pasal tersimpan kosong
        raise AppError(422, "EMPTY_TEXT", "Teks pasal tidak boleh kosong")
    before = {"text": pv.text, "low_confidence_text": pv.low_confidence_text}  # nilai lama untuk jejak audit
    # koreksi manual sekaligus menandai teks OCR sudah diperiksa analis
    pv.text, pv.corrected_by_human, pv.low_confidence_text = body.text, True, False
    pv.segmentation_confidence = 1.0  # FR-RKM-006 BR-3: koreksi manusia → keyakinan 1.0
    dv.state = VersionState.UNDER_CORRECTION.value  # versi berstatus "sedang dikoreksi" (masih draf)
    audit(db, user.id, "PROVISION_CORRECTED", "provision_version", pv.id, before=before, after={"text": body.text})
    if before["low_confidence_text"]:
        _text_confirmed_event(db, dv, pv, user)
    db.commit()
    _share(db, dv.document_id)  # koreksi teks ikut dibagikan ke tim
    return ResponseWrapper(data={"id": str(pv.id)})


def _text_confirmed_event(db: Session, dv: DocumentVersion, pv: ProvisionVersion, user: AppUser) -> None:
    db.flush()
    left = db.scalar(select(func.count()).select_from(ProvisionVersion).where(
        ProvisionVersion.document_version_id == dv.id, ProvisionVersion.low_confidence_text.is_(True))) or 0
    publish_event(db, "PROVISION_TEXT_CONFIRMED", {
        "provision_version_id": str(pv.id), "version_id": str(dv.id), "remaining": left,
        "document": db.get(Document, dv.document_id).canonical_number}, user)


# Tombol "Konfirmasi teks" di UI memanggil endpoint ini (khusus Analis)
@router.post("/api/v1/corpus/provision-versions/{pv_id}/confirm-text", response_model=ResponseWrapper[dict])
def confirm_text(pv_id: str, db: Session = Depends(get_db),
                 user: AppUser = Depends(require("provision_correction", "U"))):
    """FR-RKM-004: analis menyatakan teks hasil OCR sudah sesuai PDF aslinya (tanpa mengubah teks)."""
    pv = _get(db, ProvisionVersion, pv_id)              # pasal yang dikonfirmasi (404 bila tidak ada)
    dv = db.get(DocumentVersion, pv.document_version_id)  # versi dokumennya
    # hanya versi draf yang boleh diubah; versi terbit sudah beku
    if dv.state not in (VersionState.SEGMENTED_DRAFT.value, VersionState.UNDER_CORRECTION.value):
        raise AppError(409, "VERSION_IMMUTABLE", "Versi yang sudah dipublikasikan tidak dapat diubah")
    # pasal yang bukan dari OCR (atau sudah dikonfirmasi) tidak perlu dikonfirmasi lagi
    if not pv.low_confidence_text:
        raise AppError(409, "NOTHING_TO_CONFIRM", "Pasal ini bukan teks OCR yang menunggu konfirmasi")
    # hapus tanda OCR + tandai sudah diperiksa manusia; teks pasal tidak diubah
    pv.low_confidence_text, pv.corrected_by_human = False, True
    audit(db, user.id, "TEXT_CONFIRMED_BY_ANALYST", "provision_version", pv.id)  # siapa mengonfirmasi, kapan
    _text_confirmed_event(db, dv, pv, user)
    db.commit()
    _share(db, dv.document_id)  # konfirmasi OCR ikut dibagikan ke tim
    return ResponseWrapper(data={"id": str(pv.id), "low_confidence_text": False})


@router.post("/api/v1/corpus/versions/{version_id}/publish", response_model=ResponseWrapper[dict])
def publish(version_id: str, db: Session = Depends(get_db),
            user: AppUser = Depends(require("document_version", "C"))):  # menerbitkan = membuat Document Version imutabel
    dv = _get(db, DocumentVersion, version_id)
    services.publish_version(db, dv)
    doc = db.get(Document, dv.document_id)
    audit(db, user.id, "VERSION_PUBLISHED", "document_version", dv.id, object_version=dv.version_number)
    publish_event(db, "DOCUMENT_VERSION_PUBLISHED", {"version_id": str(dv.id), "document_id": str(doc.id), "document": doc.canonical_number,
                                                     "version_number": dv.version_number, "effective_date": str(dv.effective_date)}, user)
    cs = services.auto_changeset(db, dv)  # FR-RCI-001: perbandingan otomatis dengan versi terbit sebelumnya
    if cs:
        cs.created_by, cs.trigger_type = user.id, "NEW_VERSION_PUBLISHED"
        audit(db, user.id, "CHANGESET_CREATED", "change_set", cs.id, after={"trigger": "NEW_VERSION_PUBLISHED"})
        if not db.scalar(select(func.count()).select_from(Change).where(Change.change_set_id == cs.id)):
            audit(db, user.id, "CHANGESET_CLOSED_NO_CHANGE", "change_set", cs.id)  # FR-RCI-001 (a)
    db.commit()
    _share(db, dv.document_id)  # status terbit ikut dibagikan ke tim
    return ResponseWrapper(data={"version_id": str(dv.id), "state": dv.state,
                                 "change_set_id": str(cs.id) if cs else None})

@router.get("/api/v1/corpus/search", response_model=ResponseWrapper[list])
def search(q: str, limit: int = Query(10, ge=1, le=50), instrument_type: Optional[str] = None,
           status: Optional[str] = None, year: Optional[int] = Query(None, ge=1945, le=2100),
           issuer: Optional[str] = None, as_of: Optional[date] = None, db: Session = Depends(get_db),
           _: AppUser = Depends(require("corpus_search", "R"))):  # Pencarian korpus: semua peran
    return ResponseWrapper(data=catalog.search_provisions(db, q, limit, instrument_type=instrument_type or None,
                                                          status=status or None, year=year, issuer=issuer or None,
                                                          as_of=as_of))


@router.get("/api/v1/corpus/catalog", response_model=ResponseWrapper[dict])
def catalog_search(q: Optional[str] = None, instrument_type: Optional[str] = None, status: Optional[str] = None,
                   year: Optional[int] = Query(None, ge=1945, le=2100), issuer: Optional[str] = None,
                   label: Optional[str] = None, sort: str = Query("newest", pattern="^(newest|oldest|title)$"),
                   limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0), db: Session = Depends(get_db),
                   _: AppUser = Depends(require("corpus_search", "R"))):
    return ResponseWrapper(data=catalog.search_documents(
        db, q, instrument_type=instrument_type or None, status=status or None, year=year, issuer=issuer or None,
        label=label or None, sort=sort, limit=limit, offset=offset))


@router.get("/api/v1/corpus/facets", response_model=ResponseWrapper[dict])
def catalog_facets(db: Session = Depends(get_db), _: AppUser = Depends(require("corpus_search", "R"))):
    return ResponseWrapper(data=catalog.facets(db))


@router.get("/api/v1/corpus/documents/{doc_id}", response_model=ResponseWrapper[dict])
def get_document(doc_id: str, db: Session = Depends(get_db), _: AppUser = Depends(require("corpus_search", "R"))):
    return ResponseWrapper(data=catalog.document_detail(db, _get(db, Document, doc_id)))


@router.get("/api/v1/corpus/documents/{doc_id}/as-of", response_model=ResponseWrapper[dict])
def document_as_of(doc_id: str, as_of: date, db: Session = Depends(get_db),
                   _: AppUser = Depends(require("corpus_search", "R"))):
    return ResponseWrapper(data=catalog.provisions_as_of(db, _get(db, Document, doc_id), as_of))


@router.patch("/api/v1/corpus/versions/{version_id}", response_model=ResponseWrapper[dict])
def update_version(version_id: str, body: VersionUpdate, db: Session = Depends(get_db),
                   user: AppUser = Depends(require("ingestion", "X"))):  # sama dengan hak unggah versi
    """Perbaiki tanggal berlaku versi yang MASIH DRAF. Versi terbit imutabel: tarik lalu unggah ulang."""
    dv = _get(db, DocumentVersion, version_id)
    if dv.state not in (VersionState.SEGMENTED_DRAFT.value, VersionState.UNDER_CORRECTION.value):
        raise AppError(409, "VERSION_FROZEN", f"Versi berstatus {dv.state}; hanya versi draf yang tanggalnya dapat diubah. "
                       "Untuk versi terbit: tarik versi lalu unggah ulang.")
    if dv.effective_date != body.effective_date:
        before = dv.effective_date
        dv.effective_date = body.effective_date
        audit(db, user.id, "VERSION_DATE_CHANGED", "document_version", dv.id,
              before={"effective_date": str(before)}, after={"effective_date": str(body.effective_date)})
        db.commit()
        _share(db, dv.document_id)
    return ResponseWrapper(data={"version_id": str(dv.id), "effective_date": str(dv.effective_date)})

class OriginUrlIn(BaseModel):
    origin_url: str


@router.patch("/api/v1/corpus/versions/{version_id}/origin-url", response_model=ResponseWrapper[dict])
def fill_origin_url(version_id: str, body: OriginUrlIn, db: Session = Depends(get_db),
                    user: AppUser = Depends(require("ingestion", "C"))):  # sama dengan hak unggah versi: Analis
    """Lengkapi URL asal versi lama yang belum tercatat. Sekali terisi URL http(s), URL dikunci."""
    dv = _get(db, DocumentVersion, version_id)
    current = (dv.origin_url or "").strip()
    if current.lower().startswith(("http://", "https://")):
        raise AppError(409, "ORIGIN_URL_LOCKED", "URL asal sudah tercatat dan tidak dapat diubah")
    url = normalise_url(body.origin_url)  # 422 INVALID_URL bila bukan http(s)
    doc = _get(db, Document, str(dv.document_id))
    source = get_source(db, str(doc.source_id))
    dv.origin_url = url
    audit(db, user.id, "VERSION_ORIGIN_URL_FILLED", "document_version", dv.id,
          before={"origin_url": current or None}, after={"origin_url": url})
    db.commit()
    _share(db, dv.document_id)
    return ResponseWrapper(data={"version_id": str(dv.id), "origin_url": url,
                                 "origin_outside_source": not url_allowed(source, url)})

@router.post("/api/v1/corpus/changes", response_model=ResponseWrapper[dict])
def compute(body: ChangeRequest, db: Session = Depends(get_db),
            user: AppUser = Depends(require("change_detection", "X"))):  # Eksekusi deteksi perubahan: X = Analis, Admin
    base, new = _get(db, DocumentVersion, body.base_version_id), _get(db, DocumentVersion, body.new_version_id)
    if base.state != "PUBLISHED" or new.state != "PUBLISHED":
        raise AppError(409, "VERSION_NOT_PUBLISHED", "Kedua versi harus berstatus PUBLISHED (W5)")
    existing = db.scalar(select(ChangeSet).where(ChangeSet.base_version_id == base.id, ChangeSet.new_version_id == new.id))
    if existing:  # idempoten: tampilkan changeset yang sudah ada beserta status reviunya
        from app.corpus.review import get_changeset
        data = get_changeset(str(existing.id), db, user).data
        return ResponseWrapper(data={"change_set_id": str(existing.id), "changes": data["changes"], "existing": True})
    cs, changes = services.compute_changes(db, base, new)
    cs.created_by = user.id
    audit(db, user.id, "CHANGESET_COMPUTED", "change_set", cs.id, after={"changes": len(changes)})
    if not changes:  # FR-RCI-001 (a): versi identik → ChangeSet tetap tercatat dan langsung ditutup NO_CHANGE
        audit(db, user.id, "CHANGESET_CLOSED_NO_CHANGE", "change_set", cs.id)
    prov = {p.id: p for p in db.scalars(select(Provision).where(Provision.document_id == base.document_id))}
    out = [{"id": str(c.id), "review_state": c.review_state or "DETECTED", "provision": prov[c.provision_id].number_label, "change_type": c.change_type,
            "similarity": float(c.similarity or 0), "is_material": c.is_material, "diff_html": c.diff_html}
           for c in changes]
    db.commit()
    return ResponseWrapper(data={"change_set_id": str(cs.id), "changes": sorted(out, key=lambda x: x["provision"])})


# ---------- hapus & tarik (korpus dan versi korpus) ----------
class WithdrawRequest(BaseModel):
    """Isi body untuk tarik versi: alasan wajib (dicatat di jejak audit)."""
    reason: str


def _version_refs(db: Session, dv: DocumentVersion) -> dict:
    """Hitung rekaman kepatuhan yang menyitasi versi ini; selama masih ada, versi tidak boleh hilang dari korpus."""
    from app.compliance.models import ApplicabilityDecision, Obligation
    pv_ids = select(ProvisionVersion.id).where(ProvisionVersion.document_version_id == dv.id)
    return {
        "kewajiban": db.scalar(select(func.count()).select_from(Obligation)
                               .where(Obligation.primary_citation_id.in_(pv_ids))) or 0,
        "keputusan_keberlakuan": db.scalar(select(func.count()).select_from(ApplicabilityDecision)
                                           .where(ApplicabilityDecision.target_version_id == dv.id)) or 0,
        "perbandingan_versi": db.scalar(select(func.count()).select_from(ChangeSet).where(
            (ChangeSet.base_version_id == dv.id) | (ChangeSet.new_version_id == dv.id))) or 0,
    }


def _block_if_referenced(refs: dict, what: str) -> None:
    used = {k: v for k, v in refs.items() if v}
    if used:
        detail = ", ".join(f"{v} {k.replace('_', ' ')}" for k, v in used.items())
        raise AppError(409, "STILL_REFERENCED", f"{what} masih dirujuk oleh {detail}", used)


def _delete_draft_version(db: Session, dv: DocumentVersion) -> int:
    # Urutan: hapus teks pasal versi ini → hapus identitas pasal yatim → hapus versinya (urutan FK)
    """Hapus versi draf beserta pasalnya; identitas pasal (Provision) yang tidak dipakai versi lain ikut dihapus."""
    pvs = db.scalars(select(ProvisionVersion).where(ProvisionVersion.document_version_id == dv.id)).all()
    prov_ids = {pv.provision_id for pv in pvs}
    for pv in pvs:
        db.delete(pv)
    db.flush()
    for pid in prov_ids:
        if not db.scalar(select(ProvisionVersion.id).where(ProvisionVersion.provision_id == pid).limit(1)):
            db.delete(db.get(Provision, pid))
    db.delete(dv)
    db.flush()
    return len(pvs)


@router.delete("/api/v1/corpus/versions/{version_id}", response_model=ResponseWrapper[dict])
def delete_version(version_id: str, db: Session = Depends(get_db),
                   user: AppUser = Depends(require("ingestion", "X"))):  # membatalkan ingestion draf = aksi X pada Ingestion
    """Hanya versi DRAF yang dapat dihapus. Versi terbit imutabel (trigger DB) → gunakan 'tarik versi'."""
    dv = _get(db, DocumentVersion, version_id)
    # 1) versi terbit/ditarik dikunci trigger DB → tolak
    if dv.state in (VersionState.PUBLISHED.value, VersionState.WITHDRAWN.value):
        raise AppError(409, "VERSION_IMMUTABLE",
                       "Versi yang sudah terbit tidak dapat dihapus; gunakan 'Tarik versi' agar riwayatnya tetap dapat diaudit")
    # 2) tolak bila masih dipakai keputusan keberlakuan/kewajiban/perbandingan
    _block_if_referenced(_version_refs(db, dv), f"Versi {dv.version_number}")
    # 3) simpan ringkasan sebelum dihapus untuk jejak audit
    snapshot = {"document_id": str(dv.document_id), "version_number": dv.version_number, "sha256": dv.sha256,
                "state": dv.state, "origin_url": dv.origin_url}
    try:
        n = _delete_draft_version(db, dv)
    except DBAPIError as e:
        db.rollback()
        raise AppError(409, "STILL_REFERENCED", f"Versi masih dirujuk data lain: {str(e.orig).splitlines()[0]}")
    audit(db, user.id, "VERSION_DELETED", "document_version", uuid.UUID(version_id), before={**snapshot, "provisions": n})
    db.commit()
    _share(db, snapshot["document_id"])  # penanda hapus agar laptop lain ikut menghapus draf ini
    return ResponseWrapper(data={"deleted_version_id": version_id, "provisions_deleted": n})

def _withdrawal_dto(w: VersionWithdrawal, names: dict | None = None) -> dict:
    names = names or {}
    return {"id": str(w.id), "version_id": str(w.document_version_id), "state": w.state, "reason": w.reason,
            "requested_by_id": str(w.requested_by), "requested_by": names.get(str(w.requested_by)),
            "requested_at": w.requested_at.isoformat() if w.requested_at else None,
            "decided_by": names.get(str(w.decided_by)) if w.decided_by else None,
            "decided_at": w.decided_at.isoformat() if w.decided_at else None,
            "decision_reason": w.decision_reason, "impact": w.impact or {}}


def _flag_downstream_of_withdrawn(db: Session, dv: DocumentVersion, actor_id) -> dict:
    """TRD CF-01 / §8.6 VERSION_WITHDRAWN: objek yang menyitasi versi yang ditarik DITANDAI untuk ditinjau,
    tidak dihapus dan tidak disunting. Kewajiban & keputusan keberlakuan → REVIEW_REQUIRED."""
    from app.compliance.models import ApplicabilityDecision, Obligation
    pv_ids = select(ProvisionVersion.id).where(ProvisionVersion.document_version_id == dv.id)
    impact = {"obligations": [], "applicability_decisions": []}
    for ob in db.scalars(select(Obligation).where(Obligation.primary_citation_id.in_(pv_ids),
                                                  Obligation.state.notin_(("RETIRED", "SUPERSEDED", "REVIEW_REQUIRED")))):
        audit(db, actor_id, "OBLIGATION_REVIEW_REQUIRED", "obligation", ob.id,
              before={"state": ob.state}, after={"state": "REVIEW_REQUIRED", "withdrawn_version_id": str(dv.id)})
        ob.state = "REVIEW_REQUIRED"
        impact["obligations"].append(str(ob.id))
    for d in db.scalars(select(ApplicabilityDecision).where(ApplicabilityDecision.target_version_id == dv.id,
                                                            ApplicabilityDecision.state == "APPROVED")):
        d.state = "REVIEW_REQUIRED"
        audit(db, actor_id, "APPLICABILITY_REVIEW_REQUIRED", "applicability_decision", d.id,
              after={"withdrawn_version_id": str(dv.id)})
        impact["applicability_decisions"].append(str(d.id))
    return impact

@router.post("/api/v1/corpus/versions/{version_id}/withdraw", response_model=ResponseWrapper[dict])
def withdraw_version(version_id: str, body: WithdrawRequest, db: Session = Depends(get_db),
                     user: AppUser = Depends(require("doc_status", "U"))):  # Perubahan status dokumen: U = Analis
    """FRD transisi PUBLISHED → WITHDRAWN: Analis MENGAJUKAN penarikan (alasan wajib); versi baru ditarik setelah
    Manajer Kepatuhan menyetujui. Teks tidak berubah; objek hilir ditandai saat disetujui (TRD CF-01)."""
    dv = _get(db, DocumentVersion, version_id)
    if dv.state != VersionState.PUBLISHED.value:
        raise AppError(409, "INVALID_STATE", f"Hanya versi terbit yang dapat ditarik (status sekarang {dv.state})")
    if not body.reason.strip():
        raise AppError(422, "REASON_REQUIRED", "Alasan penarikan wajib diisi", {"field": "reason"})
    if db.scalar(select(VersionWithdrawal.id).where(VersionWithdrawal.document_version_id == dv.id,
                                                    VersionWithdrawal.state == "PENDING")):
        raise AppError(409, "WITHDRAWAL_PENDING", "Penarikan versi ini sudah diajukan dan menunggu Manajer Kepatuhan")
    w = VersionWithdrawal(document_version_id=dv.id, reason=body.reason.strip(), requested_by=user.id)
    db.add(w)
    db.flush()
    audit(db, user.id, "VERSION_WITHDRAWAL_REQUESTED", "document_version", dv.id,
          after={"withdrawal_id": str(w.id), "reason": w.reason, "references": _version_refs(db, dv)})
    db.commit()
    return ResponseWrapper(data={"version_id": str(dv.id), "state": dv.state, "withdrawal": _withdrawal_dto(w)})


@router.get("/api/v1/corpus/withdrawals", response_model=ResponseWrapper[list])
def list_withdrawals(state: Optional[str] = None, db: Session = Depends(get_db),
                     user: AppUser = Depends(require("doc_status", "R"))):
    """Daftar permintaan tarik versi (bawaan semua; ?state=PENDING untuk antrian Manajer)."""
    from app.compliance.common import user_names
    names = user_names(db)
    q = select(VersionWithdrawal).order_by(VersionWithdrawal.requested_at.desc())
    if state:
        q = q.where(VersionWithdrawal.state == state)
    out = []
    for w in db.scalars(q):
        dv = db.get(DocumentVersion, w.document_version_id)
        doc = db.get(Document, dv.document_id)
        out.append({**_withdrawal_dto(w, names), "document_id": str(doc.id), "document": doc.canonical_number,
                    "title": doc.title_id, "version_number": dv.version_number, "references": _version_refs(db, dv)})
    return ResponseWrapper(data=out)


class WithdrawalDecision(BaseModel):
    outcome: str            # APPROVED | REJECTED
    reason: Optional[str] = None


@router.post("/api/v1/corpus/withdrawals/{wid}/decision", response_model=ResponseWrapper[dict])
def decide_withdrawal(wid: str, body: WithdrawalDecision, db: Session = Depends(get_db),
                      user: AppUser = Depends(require("doc_status", "A"))):  # A = Manajer Kepatuhan
    """Manajer Kepatuhan memutuskan penarikan (maker-checker: bukan pengaju). Disetujui → versi WITHDRAWN dan
    objek hilir ditandai REVIEW_REQUIRED; ditolak → alasan wajib, versi tetap terbit."""
    from app.platform.governance import enforce_maker_checker
    w = _get(db, VersionWithdrawal, wid)
    if w.state != "PENDING":
        raise AppError(409, "INVALID_STATE", f"Permintaan penarikan berstatus {w.state}")
    if body.outcome not in ("APPROVED", "REJECTED"):
        raise AppError(422, "BAD_OUTCOME", "outcome harus APPROVED atau REJECTED")
    if body.outcome == "REJECTED" and not (body.reason or "").strip():
        raise AppError(422, "REASON_REQUIRED", "Alasan penolakan wajib diisi", {"field": "reason"})
    enforce_maker_checker(user.id, w.requested_by, None, "version_withdrawal", w.id)
    dv = db.get(DocumentVersion, w.document_version_id)
    w.decided_by, w.decided_at, w.decision_reason = user.id, datetime.now(timezone.utc), (body.reason or "").strip() or None
    doc = db.get(Document, dv.document_id)
    if body.outcome == "REJECTED":
        w.state = "REJECTED"
        audit(db, user.id, "VERSION_WITHDRAWAL_REJECTED", "document_version", dv.id,
              after={"withdrawal_id": str(w.id), "reason": w.decision_reason})
    else:
        if dv.state != VersionState.PUBLISHED.value:
            raise AppError(409, "INVALID_STATE", f"Versi berstatus {dv.state}")
        w.state = "APPROVED"
        # trigger DB hanya mengizinkan PUBLISHED → WITHDRAWN (teks pasal tidak berubah)
        dv.state = VersionState.WITHDRAWN.value
        db.flush()
        w.impact = _flag_downstream_of_withdrawn(db, dv, user.id)
        if not db.scalar(select(DocumentVersion.id).where(DocumentVersion.document_id == doc.id,
                                                          DocumentVersion.state == VersionState.PUBLISHED.value).limit(1)):
            # FRD §5.4: DRAFT berarti belum pernah terbit. Dokumen yang pernah terbit lalu seluruh versi
            # terbitnya ditarik → UNKNOWN (RKR-19, BR-RKM-010-2: tidak dapat disitasi dalam laporan yang diterbitkan)
            before_status = doc.status
            doc.status = "UNKNOWN"
            doc.status_basis, doc.status_justification, doc.transitional_note = None, None, None
            doc.status_changed_by, doc.status_changed_at = user.id, datetime.now(timezone.utc)
            audit(db, user.id, "DOCUMENT_STATUS_CHANGED", "document", doc.id, before={"status": before_status},
                  after={"status": "UNKNOWN", "reason": "Seluruh versi terbit telah ditarik"})
        publish_event(db, "VERSION_WITHDRAWN", {"version_id": str(dv.id), "document_id": str(doc.id), "document": doc.canonical_number,
                                                "version_number": dv.version_number, "impact": w.impact}, user)
        audit(db, user.id, "VERSION_WITHDRAWN", "document_version", dv.id,
              before={"state": "PUBLISHED"}, after={"state": dv.state, "reason": w.reason,
                                                   "requested_by": str(w.requested_by), "impact": w.impact})
    db.commit()
    if body.outcome == "APPROVED":
        _share(db, dv.document_id)  # penarikan ikut dibagikan ke tim
    return ResponseWrapper(data={"withdrawal": _withdrawal_dto(w), "version_id": str(dv.id), "state": dv.state,
                                 "document_status": doc.status})

class StatusOverrideIn(BaseModel):
    status: str
    justification: str = ""
    transitional_note: Optional[str] = None


# FR-RKM-010 (b): status yang boleh ditetapkan manual (DRAFT tidak: itu turunan dari belum adanya versi terbit)
OVERRIDABLE_STATUSES = {"IN_FORCE", "NOT_YET_IN_FORCE", "AMENDED", "PARTIALLY_REVOKED", "REVOKED", "SUPERSEDED",
                        "SUPERSEDED_WITH_TRANSITION", "UNKNOWN"}


@router.post("/api/v1/corpus/documents/{doc_id}/status", response_model=ResponseWrapper[dict])
def override_status(doc_id: str, body: StatusOverrideIn, db: Session = Depends(get_db),
                    user: AppUser = Depends(require("doc_status", "U"))):  # Perubahan status dokumen: U = Analis
    """FR-RKM-010 (b): Analis menetapkan status berbeda dari usulan sistem dengan justifikasi wajib.
    Dicatat sebagai MANUAL_OVERRIDE (audit STATUS_OVERRIDE_RECORDED) sehingga terbedakan dari status turunan."""
    doc = _get(db, Document, doc_id)
    if body.status not in OVERRIDABLE_STATUSES:
        raise AppError(422, "INVALID_STATUS", f"Status {body.status} tidak dapat ditetapkan secara manual")
    if not db.scalar(select(func.count()).select_from(DocumentVersion).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.state == VersionState.PUBLISHED.value)):
        raise AppError(409, "NO_PUBLISHED_VERSION", "Status hanya dapat ditetapkan untuk dokumen yang memiliki versi terbit")
    justification = (body.justification or "").strip()
    if not justification:
        raise AppError(422, "JUSTIFICATION_REQUIRED", "Override status wajib disertai justifikasi (BR-RKM-010-1)")
    note = (body.transitional_note or "").strip() or None
    if body.status == "SUPERSEDED_WITH_TRANSITION" and not note:
        raise AppError(422, "TRANSITION_NOTE_REQUIRED", "SUPERSEDED_WITH_TRANSITION wajib disertai catatan transisi (BR-RKM-010-3)")
    if body.status == doc.status:
        raise AppError(409, "STATUS_UNCHANGED", f"Status dokumen sudah {doc.status}")
    before = {"status": doc.status, "basis": doc.status_basis}
    doc.status, doc.status_basis, doc.status_justification = body.status, "MANUAL_OVERRIDE", justification
    doc.transitional_note = note if body.status == "SUPERSEDED_WITH_TRANSITION" else None
    doc.status_changed_by, doc.status_changed_at = user.id, datetime.now(timezone.utc)
    audit(db, user.id, "STATUS_OVERRIDE_RECORDED", "document", doc.id, before=before,
          after={"status": doc.status, "basis": "MANUAL_OVERRIDE", "justification": justification,
                 "transitional_note": doc.transitional_note})
    publish_event(db, "DOCUMENT_STATUS_CHANGED", {"document_id": str(doc.id), "document": doc.canonical_number, "status": doc.status,
                                                  "affected_provision_version_ids": []}, user)
    db.commit()
    return ResponseWrapper(data={"id": str(doc.id), "status": doc.status, "status_basis": doc.status_basis})

@router.delete("/api/v1/corpus/documents/{doc_id}", response_model=ResponseWrapper[dict])
def delete_document(doc_id: str, db: Session = Depends(get_db),
                    user: AppUser = Depends(require("source_registry", "D"))):  # D hanya Administrator Sistem
    """Dokumen hanya dapat dihapus bila belum pernah terbit (semua versinya draf) dan tidak dirujuk relasi."""
    from app.corpus.models import Relationship
    doc = _get(db, Document, doc_id)
    versions = db.scalars(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)).all()
    # 1) dokumen yang pernah terbit tidak boleh hilang dari riwayat
    if any(v.state in (VersionState.PUBLISHED.value, VersionState.WITHDRAWN.value) for v in versions):
        raise AppError(409, "DOCUMENT_HAS_PUBLISHED_VERSION",
                       "Dokumen yang pernah terbit tidak dapat dihapus karena teksnya bisa sudah disitasi; tarik versinya saja")
    rels = db.scalars(select(Relationship).where((Relationship.source_document_id == doc.id)
                                                 | (Relationship.target_document_id == doc.id))).all()
    # 2) relasi terkonfirmasi (mis. mencabut dokumen lain) tidak boleh putus
    if any(r.state == "CONFIRMED" for r in rels):
        raise AppError(409, "STILL_REFERENCED", "Dokumen masih memiliki relasi terkonfirmasi dengan dokumen lain")
    for v in versions:
        _block_if_referenced(_version_refs(db, v), f"Versi {v.version_number}")
    snapshot = {"canonical_number": doc.canonical_number, "title_id": doc.title_id, "versions": len(versions)}
    # 3) hapus berurutan: relasi usulan → label → versi draf & pasalnya → identitas pasal → dokumen
    try:
        for r in rels:
            db.delete(r)
        for lb in db.scalars(select(TaxonomyLabel).where(TaxonomyLabel.document_id == doc.id)):
            db.delete(lb)
        for v in versions:
            _delete_draft_version(db, v)
        for p in db.scalars(select(Provision).where(Provision.document_id == doc.id)):
            db.delete(p)
        db.flush()
        db.delete(doc)
        db.flush()
    except DBAPIError as e:
        db.rollback()
        raise AppError(409, "STILL_REFERENCED", f"Dokumen masih dirujuk data lain: {str(e.orig).splitlines()[0]}")
    audit(db, user.id, "DOCUMENT_DELETED", "document", uuid.UUID(doc_id), before=snapshot)
    db.commit()
    _share(db)  # penanda hapus dokumen untuk laptop lain
    return ResponseWrapper(data={"deleted_document_id": doc_id})