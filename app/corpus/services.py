import hashlib
import uuid
from dataclasses import dataclass, field  # untuk class Extraction (wadah hasil ekstraksi)
from datetime import date

import pymupdf  # PyMuPDF
from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.corpus.amendments import parse_instructions
from app.corpus.diff_engine import compare_texts, pair_renumbered, renumber_html
from app.corpus.models import (Change, ChangeSet, Document, DocumentVersion, Provision, ProvisionVersion,
                               RegulatorySource)
from app.corpus.segmenter import Segment, segment_text
from app.shared.errors import AppError
from app.shared.schemas import (CitationResolveResponse, DocumentDetailDTO, DocumentVersionDetailDTO,
                                ResolvedCitationDTO, SourceDTO)
from app.shared.vocabularies import ChangeType, DocumentStatus, VersionState


# ---------------- OCR (FR-RKM-004) ----------------
# Halaman dengan karakter di bawah ambang ini dianggap gambar hasil pindaian → dibaca ulang lewat OCR
MIN_CHARS_PER_PAGE = 50
# Coba bahasa Indonesia + Inggris dulu; bila paket bahasa "ind" tidak terpasang, pakai Inggris saja
OCR_LANGUAGES = ("ind+eng", "eng")


# Struktur data hasil ekstraksi: teks mentah, metode (TEXT_LAYER, OCR, atau PLAIN_TEXT), dan nomor halaman yang dibaca lewat OCR.
@dataclass
class Extraction:
    """Hasil ekstraksi: teks mentah + cara memperolehnya + halaman mana yang lewat OCR."""
    text: str
    method: str = "TEXT_LAYER"  # TEXT_LAYER | OCR | PLAIN_TEXT
    ocr_pages: list[int] = field(default_factory=list)


# OCR satu halaman: PyMuPDF merender halaman menjadi gambar 200 dpi, lalu dibaca oleh Tesseract (bahasa Indonesia + Inggris; bila paket bahasa Indonesia tidak ada, pakai Inggris saja).
def _ocr_page(page) -> tuple[str, str | None]:
    """Baca satu halaman PDF lewat Tesseract. Kembalikan (teks, pesan galat terakhir bila semua bahasa gagal)."""
    error = None
    for lang in OCR_LANGUAGES:  # coba "ind+eng" dulu, lalu "eng"
        try:
            # PyMuPDF merender halaman menjadi gambar 200 dpi lalu menyerahkannya ke Tesseract;
            # full=True = seluruh halaman di-OCR (bukan hanya bagian gambar)
            tp = page.get_textpage_ocr(language=lang, dpi=200, full=True)
            # ambil teks dari hasil OCR (textpage) dengan cara yang sama seperti PDF biasa
            return page.get_text("text", textpage=tp), None
        except Exception as exc:  # Tesseract / paket bahasa tidak terpasang
            error = str(exc)[:200]  # simpan pesan galat (dipotong 200 karakter) lalu coba bahasa berikutnya
    return "", error  # semua bahasa gagal → teks kosong + alasan galat


# Ekstraksi PDF per halaman. Halaman dengan kurang dari 50 karakter (MIN_CHARS_PER_PAGE) dianggap hasil scan, lalu dibaca ulang lewat OCR.
def _extract_pdf_pages(doc) -> Extraction:
    """Ambil lapisan teks per halaman; halaman yang (hampir) kosong dialihkan ke OCR."""
    pages: list[str] = []      # teks setiap halaman, urut
    ocr_pages: list[int] = []  # nomor halaman (mulai 1) yang teksnya berasal dari OCR
    ocr_error = None           # galat OCR terakhir (bila Tesseract bermasalah)
    for i, page in enumerate(doc):
        txt = page.get_text("text")  # 1) coba lapisan teks bawaan PDF (cepat & akurat)
        if len(txt.strip()) < MIN_CHARS_PER_PAGE:  # 2) hampir kosong → kemungkinan halaman hasil scan
            ocr_txt, err = _ocr_page(page)          # 3) baca ulang halaman sebagai gambar lewat OCR
            ocr_error = err or ocr_error
            if len(ocr_txt.strip()) > len(txt.strip()):  # pakai OCR hanya bila hasilnya lebih banyak
                txt = ocr_txt
                ocr_pages.append(i + 1)
        pages.append(txt)

    # seluruh halaman tetap kosong → tidak ada yang bisa disegmentasi, tolak dengan pesan yang jelas
    if not any(p.strip() for p in pages):
        raise AppError(
            422,
            "OCR_UNAVAILABLE" if ocr_error else "NO_TEXT",
            "PDF tidak memiliki lapisan teks dan OCR tidak berhasil. Pastikan image api sudah dibangun ulang "
            "(Tesseract terpasang), atau unggah versi .txt hasil transkripsi.",
            {"detail": ocr_error} if ocr_error else None
        )
    # gabungkan semua halaman; metode = OCR bila minimal satu halaman dibaca lewat OCR
    return Extraction(text="\n".join(pages), method="OCR" if ocr_pages else "TEXT_LAYER", ocr_pages=ocr_pages)


# Pintu masuk ekstraksi: memvalidasi berkas (kosong, bukan PDF, rusak, atau berpassword ditolak), lalu membaca PDF atau TXT dan mengembalikan objek Extraction.
def extract_text(filename: str, data: bytes) -> Extraction:  # mengembalikan Extraction (teks, cara memperoleh, halaman OCR)
    suffix = (
        filename.lower().rsplit(".", 1)[-1]
        if "." in filename else ""
    )

    # Validasi file kosong
    if not data:
        raise AppError(
            422,
            "EMPTY_FILE",
            "Berkas yang diunggah kosong"
        )

    # Membaca PDF
    if suffix == "pdf":

        if b"%PDF-" not in data[:1024]:
            raise AppError(
                422,
                "INVALID_PDF",
                "Berkas bukan PDF yang valid"
            )

        try:
            with pymupdf.open(
                stream=data,
                filetype="pdf"
            ) as doc:

                # Memeriksa PDF yang dilindungi password
                if doc.needs_pass:
                    raise AppError(
                        422,
                        "PDF_PASSWORD_PROTECTED",
                        "PDF dilindungi kata sandi."
                    )

                # Mengekstrak teks per halaman; halaman pindaian dibaca lewat OCR
                return _extract_pdf_pages(doc)

        except AppError:
            raise

        except Exception as exc:
            raise AppError(
                422,
                "INVALID_PDF",
                "PDF rusak atau tidak dapat dibaca. "
                "Coba ekspor ulang PDF lalu unggah kembali."
            ) from exc

    # Membaca file TXT
    if suffix == "txt":
        try:
            # berkas .txt tidak perlu OCR; dibungkus Extraction agar bentuk hasilnya sama dengan PDF
            return Extraction(text=data.decode("utf-8-sig"), method="PLAIN_TEXT")

        except UnicodeDecodeError as exc:
            raise AppError(
                422,
                "INVALID_TEXT_FILE",
                "File TXT harus menggunakan encoding UTF-8."
            ) from exc

    raise AppError(
        415,
        "UNSUPPORTED_FILE",
        "Hanya berkas .pdf atau .txt yang didukung"
    )


DEFAULT_PERMITTED_USE = "Dokumen regulasi publik; dipakai untuk keperluan akademik capstone dengan sitasi sumber resmi."


# Mengambil sumber regulasi (registri OJK/BI/JDIH) atau membuatnya bila belum ada.
# Dipakai oleh seed dan sinkronisasi korpus tim.
def get_or_create_source(db: Session, name: str, category: str, issuer: str, base_url: str) -> RegulatorySource:
    """Dipakai seed & kompatibilitas lama. Sumber ACTIVE wajib punya pernyataan penggunaan (aturan DB migrasi 006)."""
    src = db.scalar(select(RegulatorySource).where(RegulatorySource.name == name))
    if not src:
        src = RegulatorySource(name=name, category=category, issuer_name=issuer, base_url=base_url, status="ACTIVE",
                               permitted_use_statement=DEFAULT_PERMITTED_USE, url_allow_list=[base_url])
        db.add(src)
        db.flush()
    return src


# Menyimpan hasil segmentasi ke database: provision menyimpan identitas pasal (tetap lintas versi), provision_version menyimpan teks pasal pada versi ini beserta confidence dan tanda OCR.
def persist_segments(
    db: Session,
    dv: DocumentVersion,
    segments: list[Segment],
    low_confidence: bool = False  # True bila teks berasal dari OCR → wajib dikonfirmasi analis
) -> int:

    # 1. Kelompokkan segmen berdasarkan provision_key
    grouped_segments = {}

    for seg in segments:
        key = seg.provision_key

        if not key:
            raise AppError(
                422,
                "INVALID_PROVISION_KEY",
                "Segmen memiliki identitas pasal kosong."
            )

        if key not in grouped_segments:
            grouped_segments[key] = {
                "number_label": seg.number_label,
                "provision_type": seg.provision_type,  # PASAL atau PENJELASAN
                "hierarchical_path": seg.hierarchical_path,
                "namespace": seg.namespace,
                "texts": [],
                "confidence": seg.confidence
            }

        grouped_segments[key]["texts"].append(seg.text)

        grouped_segments[key]["confidence"] = max(
            grouped_segments[key]["confidence"],
            seg.confidence
        )

    # 2. Simpan satu ProvisionVersion untuk setiap pasal
    for seq, (key, item) in enumerate(
        grouped_segments.items(),
        start=1
    ):

        prov = db.scalar(
            select(Provision).where(
                Provision.document_id == dv.document_id,
                Provision.provision_key == key
            )
        )

        if not prov:
            prov = Provision(
                document_id=dv.document_id,
                provision_key=key,
                provision_type=item["provision_type"],
                number_label=item["number_label"],
                hierarchical_path=item["hierarchical_path"],
                namespace=item["namespace"]
            )

            db.add(prov)
            db.flush()

        # Gabungkan teks jika pasal ditemukan lebih dari sekali
        combined_text = "\n\n".join(
            text.strip()
            for text in item["texts"]
            if text and text.strip()
        )

        db.add(
            ProvisionVersion(
                provision_id=prov.id,
                document_version_id=dv.id,
                sequence=seq,
                text=combined_text,
                segmentation_confidence=item["confidence"],
                low_confidence_text=low_confidence  # tanda OCR disimpan per pasal
            )
        )

    db.flush()

    return len(grouped_segments)


# Fungsi utama unggah dokumen: extract_text -> segment_text -> persist_segments.
# Hasilnya versi baru berstatus SEGMENTED_DRAFT yang masih bisa dikoreksi analis.
def ingest_version(db: Session, document: Document, filename: str, data: bytes, effective_date: date,
                   origin_url: str, object_key: str, retrieved_at=None) -> tuple[DocumentVersion, int]:
    # ex.text = teks mentah, ex.method = cara memperoleh, ex.ocr_pages = halaman OCR
    ex = extract_text(filename, data)
    segments = segment_text(ex.text)  # pecah teks menjadi pasal-pasal
    if not segments:
        raise AppError(422, "NO_PROVISIONS_FOUND",
                       "Tidak ada Pasal (atau bagian bernomor romawi untuk Surat Edaran) yang terdeteksi pada dokumen")
    next_no = (db.scalar(select(func.max(DocumentVersion.version_number))
                         .where(DocumentVersion.document_id == document.id)) or 0) + 1
    dv = DocumentVersion(document_id=document.id, version_number=next_no, sha256=hashlib.sha256(data).hexdigest(),
                         origin_url=origin_url, canonical_text_ref=object_key, effective_date=effective_date,
                         state=VersionState.PARSING.value,
                         extraction_method=ex.method,  # disimpan agar UI & auditor tahu teks ini dari OCR atau bukan
                         ocr_pages=ex.ocr_pages)
    if retrieved_at is not None:  # BR-RKM-002-1: tanggal pengambilan dari sumber
        dv.retrieved_at = retrieved_at
    db.add(dv)
    db.flush()
    # bila ada halaman OCR, semua pasal versi ini ditandai "perlu konfirmasi analis"
    n = persist_segments(db, dv, segments, low_confidence=bool(ex.ocr_pages))
    dv.state = VersionState.SEGMENTED_DRAFT.value
    return dv, n


# Publikasi versi: ditolak bila masih ada pasal OCR yang belum dikonfirmasi. 
# Bila lolos, versi menjadi PUBLISHED (dikunci trigger database) dan status dokumen ditetapkan IN_FORCE, atau NOT_YET_IN_FORCE bila tanggal berlakunya di masa depan.
def publish_version(db: Session, dv: DocumentVersion) -> None:
    if dv.state not in (VersionState.SEGMENTED_DRAFT.value, VersionState.UNDER_CORRECTION.value):
        raise AppError(409, "INVALID_STATE", f"Versi berstatus {dv.state} tidak dapat dipublikasikan")
    # FR-RKM-004: teks hasil OCR wajib dikonfirmasi/dikoreksi analis sebelum versi dibekukan
    # hitung pasal versi ini yang masih bertanda low_confidence_text = true
    pending = db.scalar(select(func.count()).select_from(ProvisionVersion).where(
        ProvisionVersion.document_version_id == dv.id, ProvisionVersion.low_confidence_text.is_(True)))
    if pending:  # masih ada yang belum diperiksa → tolak publikasi (409) dan sebutkan jumlahnya
        raise AppError(409, "LOW_CONFIDENCE_UNCONFIRMED",
                       f"{pending} pasal hasil OCR belum dikonfirmasi; klik Konfirmasi teks atau Koreksi teks dulu",
                       {"pending": pending})
    doc = db.get(Document, dv.document_id)
    missing = [label for value, label in ((doc.enacted_date, "tanggal penetapan"), (doc.promulgated_date, "tanggal pengundangan")) if not value]
    if missing:  # FR-RKM-007/008: versi terbit imutabel, jadi tanggal hukumnya harus lengkap lebih dulu
        raise AppError(422, "PUBLICATION_METADATA_REQUIRED", f"Lengkapi {' dan '.join(missing)} pada data dokumen sebelum menerbitkan",
                       {"fields": [f for f in ("enacted_date", "promulgated_date") if not getattr(doc, f)]})
    dv.state = VersionState.PUBLISHED.value
    # Status hukum hasil relasi (dicabut, diubah, digantikan) atau override Analis TIDAK hilang karena versi teks baru terbit
    if doc.status_basis in ("RELATIONSHIP", "MANUAL_OVERRIDE") and doc.status not in ("DRAFT", "UNKNOWN"):
        return
    set_date_status(doc, dv.effective_date)


def set_date_status(doc: Document, effective: date) -> None:
    """FR-RKM-007/010: status menurut tanggal berlaku; masa depan → NOT_YET_IN_FORCE."""
    doc.status = (DocumentStatus.NOT_YET_IN_FORCE if effective > date.today() else DocumentStatus.IN_FORCE).value
    doc.status_basis, doc.status_justification, doc.transitional_note = "DATE", None, None
    doc.status_changed_at = func.now()


STATUS_BY_RELATION = {"REVOKES": "REVOKED", "SUPERSEDES": "SUPERSEDED", "PARTIALLY_REVOKES": "PARTIALLY_REVOKED", "AMENDS": "AMENDED"}


def derive_status(db: Session, doc: Document) -> None:
    """Hitung ulang status setelah sebuah relasi ditarik: relasi terkonfirmasi yang tersisa, atau tanggal berlaku bila tidak ada."""
    from app.corpus.models import Relationship
    left = set(db.scalars(select(Relationship.relation_type).where(Relationship.target_document_id == doc.id,
                                                                   Relationship.state.in_(("CONFIRMED", "RETRACTION_REQUESTED")))))
    for rel, status in STATUS_BY_RELATION.items():
        if rel in left:
            doc.status, doc.status_basis, doc.status_changed_at = status, "RELATIONSHIP", func.now()
            return
    latest = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.state == "PUBLISHED")
                       .order_by(DocumentVersion.version_number.desc()).limit(1))
    if latest:
        set_date_status(doc, latest.effective_date)
    else:
        doc.status, doc.status_basis = "UNKNOWN", None


# Dijalankan Celery worker setiap jam: dokumen NOT_YET_IN_FORCE yang tanggal berlakunya sudah tiba diubah menjadi IN_FORCE, dan dicatat di jejak audit sebagai aksi sistem.
def activate_due_documents(db: Session) -> list[str]:
    """FR-RKM-010: dokumen NOT_YET_IN_FORCE otomatis menjadi IN_FORCE saat tanggal berlakunya tiba."""
    from app.platform.governance import audit
    activated = []
    for doc in db.scalars(select(Document).where(Document.status == DocumentStatus.NOT_YET_IN_FORCE.value)):
        latest = db.scalar(select(DocumentVersion).where(
            DocumentVersion.document_id == doc.id, DocumentVersion.state == VersionState.PUBLISHED.value)
            .order_by(DocumentVersion.version_number.desc()).limit(1))
        if latest and latest.effective_date <= date.today():
            doc.status = DocumentStatus.IN_FORCE.value
            doc.status_basis, doc.status_changed_by, doc.status_changed_at = "DATE", None, func.now()
            # actor_id None = principal sistem; dasar perubahan = tanggal berlaku
            audit(db, None, "STATUS_AUTO_TRANSITIONED", "document", doc.id,
                  before={"status": DocumentStatus.NOT_YET_IN_FORCE.value},
                  after={"status": doc.status, "basis": "DATE", "effective_date": str(latest.effective_date)})
            activated.append(str(doc.id))
    return activated


# Saat versi baru dipublikasikan, otomatis membuat ChangeSet terhadap versi terbit sebelumnya.
# Tidak membuat duplikat bila pasangan versi itu sudah pernah dibandingkan.
def auto_changeset(db: Session, dv: DocumentVersion) -> ChangeSet | None:
    """FR-RCI-001: versi baru terbit → ChangeSet otomatis terhadap versi terbit sebelumnya."""
    prev = db.scalar(select(DocumentVersion).where(
        DocumentVersion.document_id == dv.document_id, DocumentVersion.state == VersionState.PUBLISHED.value,
        DocumentVersion.version_number < dv.version_number).order_by(DocumentVersion.version_number.desc()).limit(1))
    if prev is None:
        return None  # versi pertama: belum ada pembanding
    if db.scalar(select(ChangeSet).where(ChangeSet.base_version_id == prev.id, ChangeSet.new_version_id == dv.id)):
        return None  # sudah pernah dibandingkan
    cs, _ = compute_changes(db, prev, dv)
    return cs

# Resolusi sitasi: mengubah provision_version_id menjadi detail lengkap (nomor dokumen, pasal, versi, status, teks). 
# Dipakai untuk memeriksa sitasi wajib dan menampilkan teks pasal saat sitasi diklik.
def resolve_citations(db: Session, ids: list[str]) -> CitationResolveResponse:
    valid: dict[str, uuid.UUID] = {}
    for s in ids:
        try:
            valid[s] = uuid.UUID(s)
        except ValueError:
            pass
    rows = {}
    if valid:
        stmt = (select(ProvisionVersion, Provision, DocumentVersion, Document, RegulatorySource)
                .join(Provision, ProvisionVersion.provision_id == Provision.id)
                .join(DocumentVersion, ProvisionVersion.document_version_id == DocumentVersion.id)
                .join(Document, DocumentVersion.document_id == Document.id)
                .join(RegulatorySource, RegulatorySource.id == Document.source_id)
                .where(ProvisionVersion.id.in_(list(valid.values()))))
        rows = {str(r[0].id): r for r in db.execute(stmt).all()}
    resolved, unresolved = [], []
    for s in ids:
        r = rows.get(str(valid.get(s))) if s in valid else None
        if not r:
            unresolved.append(s)
            continue
        pv, p, dv, d, src = r
        resolved.append(ResolvedCitationDTO(
            provision_version_id=str(pv.id), text=pv.text, number_label=p.number_label,
            provision_type=p.provision_type, hierarchical_path=p.hierarchical_path, provision_namespace=p.namespace,
            segmentation_confidence=float(pv.segmentation_confidence), corrected_by_human=pv.corrected_by_human,
            source=SourceDTO(category=src.category, name=src.name, origin_url=dv.origin_url,
                             retrieved_at=dv.retrieved_at.isoformat() if dv.retrieved_at else None),
            document_version=DocumentVersionDetailDTO(id=str(dv.id), version_number=dv.version_number,
                                                     effective_date=str(dv.effective_date),
                                                     is_partial=dv.is_partial, state=dv.state),
            document=DocumentDetailDTO(id=str(d.id), canonical_number=d.canonical_number,
                                       instrument_type=d.instrument_type, issuer=d.issuer,
                                       title_id=d.title_id, status=d.status, is_synthetic=d.is_synthetic)))
    return CitationResolveResponse(resolved=resolved, unresolved=unresolved)


# Pencarian pasal dengan full-text search PostgreSQL (bahasa Indonesia).
# Hanya mencari di versi yang sudah PUBLISHED, diurutkan berdasarkan relevansi.
def search_provisions(db: Session, q: str, limit: int = 10) -> list[dict]:
    rows = db.execute(text("""
        SELECT pv.id, pv.text, p.number_label, d.canonical_number, dv.version_number,
               ts_rank(pv.text_search, plainto_tsquery('indonesian', :q)) AS rank
        FROM corpus.provision_version pv
        JOIN corpus.provision p ON p.id = pv.provision_id
        JOIN corpus.document_version dv ON dv.id = pv.document_version_id
        JOIN corpus.document d ON d.id = dv.document_id
        WHERE dv.state = 'PUBLISHED' AND pv.text_search @@ plainto_tsquery('indonesian', :q)
        ORDER BY rank DESC LIMIT :n"""), {"q": q, "n": limit}).all()
    return [{"provision_version_id": str(r.id), "text": r.text, "number_label": r.number_label,
             "canonical_number": r.canonical_number, "version_number": r.version_number,
             "rank": float(r.rank)} for r in rows]


# Membandingkan dua versi satu dokumen per pasal. Pasal dipasangkan lewat provision_id (Pasal 5 lama ↔ Pasal 5 baru), lalu tiap pasangan dibandingkan dengan compare_texts().
# Hasilnya TEXT_MODIFIED, PROVISION_ADDED, atau PROVISION_DELETED, berstatus DETECTED.
def compute_changes(db: Session, base: DocumentVersion, new: DocumentVersion, correlation_id=None) -> tuple[ChangeSet, list[Change]]:
    if base.document_id != new.document_id:
        raise AppError(422, "DIFFERENT_DOCUMENTS", "Kedua versi harus dari dokumen yang sama")
    # E5.2: satu versi hasil OCR dan yang lain teks asli → perbedaan bisa berasal dari kualitas baca, bukan isi hukumnya
    artefact = (base.extraction_method == "OCR") != (new.extraction_method == "OCR")
    cs = ChangeSet(base_version_id=base.id, new_version_id=new.id, flags=["PARSE_ARTEFACT_SUSPECTED"] if artefact else [])
    db.add(cs)
    db.flush()
    bmap = {pv.provision_id: pv for pv in db.scalars(select(ProvisionVersion).where(ProvisionVersion.document_version_id == base.id))}
    nmap = {pv.provision_id: pv for pv in db.scalars(select(ProvisionVersion).where(ProvisionVersion.document_version_id == new.id))}
    changes: list[Change] = []
        # FR-RCI-002 krit. 4: teks sama tetapi nomor pasal berubah → PROVISION_RENUMBERED (bukan TEXT_MODIFIED / hapus + tambah)
    same = {p for p in bmap.keys() & nmap.keys() if compare_texts(bmap[p].text, nmap[p].text)["change_type"] is None}
    labels = dict(db.execute(select(Provision.id, Provision.number_label)
                             .where(Provision.id.in_(list(bmap.keys() | nmap.keys())))).all())
    for b, n in pair_renumbered([v for p, v in bmap.items() if p not in same], [v for p, v in nmap.items() if p not in same]):
        c = Change(change_set_id=cs.id, provision_id=n.provision_id, base_pv_id=b.id, new_pv_id=n.id, similarity=1,
                   change_type=ChangeType.PROVISION_RENUMBERED.value, is_material=False, review_state="DETECTED",
                   diff_html=renumber_html(labels.get(b.provision_id, ""), labels.get(n.provision_id, ""), n.text))
        db.add(c)
        changes.append(c)
        del bmap[b.provision_id], nmap[n.provision_id]  # sudah dipasangkan; sisanya dibandingkan seperti biasa
    for pid in bmap.keys() | nmap.keys():
        b, n = bmap.get(pid), nmap.get(pid)
        if b and n:
            r = compare_texts(b.text, n.text)
            if r["change_type"] is None:
                continue
            c = Change(change_set_id=cs.id, provision_id=pid, base_pv_id=b.id, new_pv_id=n.id,
                       change_type=ChangeType.TEXT_MODIFIED.value, similarity=r["similarity"],
                       is_material=r["is_material"], diff_html=r["diff_html"], review_state="DETECTED")
        elif n:
            c = Change(change_set_id=cs.id, provision_id=pid, new_pv_id=n.id, similarity=0,
                       change_type=ChangeType.PROVISION_ADDED.value, is_material=True, review_state="DETECTED")
        else:
            c = Change(change_set_id=cs.id, provision_id=pid, base_pv_id=b.id, similarity=0,
                       change_type=ChangeType.PROVISION_DELETED.value, is_material=True, review_state="DETECTED")
        db.add(c)
        changes.append(c)
    db.flush()
    # W5: deteksi tidak memicu apa pun di hilir; hanya MATERIAL_CONFIRMED (titik kendali #1) yang memicu.
    return cs, changes


def compute_amendment_changes(db: Session, cs: ChangeSet, base: DocumentVersion, new: DocumentVersion) -> list[Change]:
    """FR-RCI-001 (b), SM-04: baca instruksi pada Pasal I/II peraturan perubahan dan terapkan ke pasal dokumen yang diubah.
    Butir yang tidak terbaca tetap muncul sebagai perubahan yang harus ditinjau manusia, tidak pernah hilang diam-diam."""
    import html
    rows = db.execute(select(ProvisionVersion, Provision).join(Provision, Provision.id == ProvisionVersion.provision_id)
                      .where(ProvisionVersion.document_version_id == base.id, Provision.provision_type == "PASAL")).all()
    targets = {p.number_label.upper(): (pv, p) for pv, p in rows}
    out: list[Change] = []
    amending = db.execute(select(ProvisionVersion, Provision).join(Provision, Provision.id == ProvisionVersion.provision_id)
                          .where(ProvisionVersion.document_version_id == new.id, Provision.namespace == "AMENDING",
                                 Provision.provision_type == "PASAL").order_by(ProvisionVersion.sequence)).all()
    last = amending[-1][0].id if len(amending) > 1 else None
    for apv, aprov in amending:
        if apv.id == last:
            continue  # pasal romawi terakhir = ketentuan mulai berlaku
        for ins in parse_instructions(apv.text):
            hit = targets.get((ins.target or "").upper())
            info = {"number": ins.number, "action": ins.action, "target_label": ins.target, "new_text": ins.new_text, "source": ins.source[:4000]}
            c = Change(change_set_id=cs.id, new_pv_id=apv.id, review_state="DETECTED", instruction=info, similarity=0, is_material=True)
            if ins.action == "MODIFY" and hit:
                r = compare_texts(hit[0].text, ins.new_text)
                if r["change_type"] is None:
                    continue  # bunyinya sama persis dengan versi dasar
                c.provision_id, c.base_pv_id, c.change_type = hit[1].id, hit[0].id, ChangeType.TEXT_MODIFIED.value
                c.similarity, c.is_material, c.diff_html = r["similarity"], r["is_material"], r["diff_html"]
            elif ins.action == "DELETE" and hit:
                c.provision_id, c.base_pv_id, c.change_type = hit[1].id, hit[0].id, ChangeType.PROVISION_DELETED.value
                c.diff_html = f"<del>{html.escape(hit[0].text)}</del>"
            elif ins.action in ("INSERT", "MODIFY"):
                c.provision_id, c.change_type = aprov.id, ChangeType.PROVISION_ADDED.value
                c.diff_html = f"<ins>{html.escape(ins.target or '')}: {html.escape(ins.new_text or '')}</ins>"
                if ins.action == "MODIFY":
                    info["flag"] = "TARGET_NOT_FOUND"  # pasal yang diubah tidak ada pada versi dasar di korpus
            else:
                info["flag"] = "UNPARSED" if ins.action == "UNPARSED" else "TARGET_NOT_FOUND"
                c.provision_id, c.change_type, c.diff_html = aprov.id, ChangeType.TEXT_MODIFIED.value, html.escape(ins.source[:4000])
            db.add(c)
            out.append(c)
    if any((c.instruction or {}).get("flag") for c in out):
        cs.flags = [*(cs.flags or []), "INSTRUCTION_NEEDS_MANUAL_REVIEW"]
    db.flush()
    return out
