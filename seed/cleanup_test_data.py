"""Hapus HANYA data buatan tes / uji coba dari database website, data lain tetap utuh.

    python -m seed.cleanup_test_data           # pratinjau: hanya menampilkan apa yang akan dihapus
    python -m seed.cleanup_test_data --apply   # benar-benar menghapus

Dokumen UJI COBA MANUAL (bukan peraturan asli, mis. diunggah saat mencoba aplikasi) disebut nomornya:

    python -m seed.cleanup_test_data --nomor "8/POJK.03/2026" --nomor "NOMOR 10 TAHUN 2026" --alasan "dokumen uji coba, bukan peraturan asli"
    (tambahkan --apply setelah pratinjau benar)

Kenapa tidak lewat tombol di aplikasi: FRD prinsip 4 dan §8 ("penghapusan adalah cacat") berlaku untuk rekaman
regulasi & kepatuhan yang sah — versi terbit cukup DITARIK, tidak dihapus. Dokumen uji coba bukan rekaman regulasi,
jadi dibersihkan sebagai pekerjaan pemeliharaan data (di luar alur aplikasi), dan pembersihannya sendiri tetap
dicatat di jejak audit (TEST_DATA_PURGED). Folder dokumen tersebut di data/korpus ikut dihapus agar tidak
diimpor kembali; anggota tim lain menjalankan perintah yang sama setelah git pull.

Yang dihapus:
  1. Dokumen tes: nomor regulasi berpola  POJK TEST/xxxxxx, POJK GOV/xxxxxx, POJK OCR/xxxxxx, ZZZ UJI/xxxxxx
     (xxxxxx = 6 karakter heksadesimal acak yang dibuat tes, jadi dokumen buatan manusia tidak ikut terhapus)
  2. Semua yang bergantung pada dokumen itu (versi, pasal, perubahan, keberlakuan, kewajiban, risiko, kontrol,
     bukti, asesmen, temuan, remediasi), ditelusuri otomatis lewat foreign key
  3. Kontrol yang HANYA dipetakan ke kewajiban tes (kontrol yang juga dipakai kewajiban lain tetap aman)
  4. Laporan yang isinya memuat kewajiban tes (laporan itu tidak lagi valid tanpa kewajibannya)

Yang TIDAK dihapus: jejak audit, catatan persetujuan, dan log AI. Ketiganya append-only (prinsip auditabilitas).

Pengaman:
  - bawaan mode pratinjau; penghapusan hanya dengan --apply
  - semua dalam SATU transaksi; sebelum commit, seluruh foreign key diperiksa. Bila ada rujukan yang
    putus, transaksi dibatalkan dan database kembali seperti semula.
"""
import argparse
import re
import sys
from collections import defaultdict

from sqlalchemy import text

from app.shared.database import SessionLocal

# 6 karakter heksadesimal = uuid4().hex[:6] yang dipakai tes
TEST_DOC_REGEX = r"^(POJK TEST|POJK GOV|POJK OCR|ZZZ UJI)/[0-9a-f]{6}(/|$)"


def _fk_graph(db):
    """Daftar foreign key ke kolom `id`: (tabel anak, kolom anak, tabel induk). Dibaca langsung dari katalog
    PostgreSQL, jadi tabel baru di migrasi berikutnya otomatis ikut ditelusuri."""
    rows = db.execute(text("""
        SELECT c.conrelid::regclass::text, a.attname, c.confrelid::regclass::text
        FROM pg_constraint c
        JOIN pg_attribute a  ON a.attrelid = c.conrelid  AND a.attnum = c.conkey[1]
        JOIN pg_attribute af ON af.attrelid = c.confrelid AND af.attnum = c.confkey[1]
        WHERE c.contype = 'f' AND af.attname = 'id'
          AND c.connamespace::regnamespace::text IN ('corpus', 'compliance')""")).all()
    return [(child, col, parent) for child, col, parent in rows]


def _has_id(db, table: str) -> bool:
    schema, name = table.split(".")
    return bool(db.scalar(text("""SELECT 1 FROM information_schema.columns
        WHERE table_schema = :s AND table_name = :t AND column_name = 'id'"""), {"s": schema, "t": name}))


def _expand(db, fks, todo: dict[str, set]) -> None:
    """Tambahkan ke `todo` semua baris yang (langsung/tidak langsung) merujuk baris yang akan dihapus."""
    changed = True
    while changed:  # ulangi sampai tidak ada baris baru (fixpoint)
        changed = False
        for child, col, parent in fks:
            ids = todo.get(parent)
            if not ids or not _has_id(db, child):
                continue
            found = {r[0] for r in db.execute(text(f"SELECT id FROM {child} WHERE {col} = ANY(:ids)"),
                                              {"ids": list(ids)})}
            new = found - todo[child]
            if new:
                todo[child] |= new
                changed = True


def number_key(raw: str | None) -> str:
    """Kunci pembanding nomor: spasi & huruf besar/kecil diabaikan, "No./Nomor N Tahun YYYY" diseragamkan,
    awalan jenis instrumen di depan angka dibuang ("POJK 8/POJK.03/2026" = "8/pojk.03/2026")."""
    n = re.sub(r"\s*/\s*", "/", re.sub(r"\s+", " ", (raw or "").strip())).lower()
    m = re.match(r"^(?:no\.?|nomor)\s*(\d+)\s+tahun\s+(\d{4})$", n)
    if m:
        return f"nomor {m.group(1)} tahun {m.group(2)}"
    m = re.match(r"^(uu|pp|pojk|seojk|pbi|padg|padk|pdk)\s+(?=\d)", n)
    if m and m.group(1) in n[m.end():]:
        n = n[m.end():]
    return n


def _manual_docs(db, numbers: list[str]) -> tuple[set, list[str]]:
    """Dokumen uji coba manual yang disebut nomornya (dibandingkan setelah dinormalisasi)."""
    wanted = {number_key(n): n for n in numbers}
    found, ids = set(), set()
    for did, num in db.execute(text("SELECT id, canonical_number FROM corpus.document")):
        if number_key(num) in wanted:
            ids.add(did)
            found.add(number_key(num))
    missing = [n for k, n in wanted.items() if k not in found]
    return ids, missing


def collect(db, numbers: list[str] | None = None) -> dict[str, set]:
    fks = _fk_graph(db)
    todo: dict[str, set] = defaultdict(set)

    # 1) dokumen tes otomatis + dokumen uji coba manual yang disebut nomornya
    todo["corpus.document"] = {r[0] for r in db.execute(
        text("SELECT id FROM corpus.document WHERE canonical_number ~ :re"), {"re": TEST_DOC_REGEX})}
    if numbers:
        todo["corpus.document"] |= _manual_docs(db, numbers)[0]
    _expand(db, fks, todo)

    # 3) kontrol yang semua pemetaannya ke kewajiban tes
    if todo["compliance.obligation"]:
        todo["compliance.control"] |= {r[0] for r in db.execute(text("""
            SELECT m.control_id FROM compliance.obligation_control_map m
            GROUP BY m.control_id
            HAVING bool_and(m.obligation_id = ANY(:ob))"""), {"ob": list(todo["compliance.obligation"])})}
        _expand(db, fks, todo)

    # 4) laporan yang memuat kewajiban tes (+ rantai revisinya)
    reports = set()
    for oid in todo["compliance.obligation"]:
        reports |= {r[0] for r in db.execute(text(
            "SELECT id FROM compliance.compliance_report WHERE payload::text LIKE :p"), {"p": f"%{oid}%"})}
    while True:  # laporan lama yang superseded_by-nya menunjuk laporan yang dihapus ikut dihapus
        more = {r[0] for r in db.execute(text(
            "SELECT id FROM compliance.compliance_report WHERE superseded_by = ANY(:ids)"), {"ids": list(reports)})} - reports
        if not more:
            break
        reports |= more
    todo["compliance.compliance_report"] |= reports
    return {k: v for k, v in todo.items() if v}


def _dangling(db) -> list[str]:
    """Cari foreign key yang menunjuk baris yang sudah tidak ada (di seluruh skema aplikasi)."""
    bad = []
    rows = db.execute(text("""
        SELECT c.conrelid::regclass::text, a.attname, c.confrelid::regclass::text, af.attname
        FROM pg_constraint c
        JOIN pg_attribute a  ON a.attrelid = c.conrelid  AND a.attnum = c.conkey[1]
        JOIN pg_attribute af ON af.attrelid = c.confrelid AND af.attnum = c.confkey[1]
        WHERE c.contype = 'f'""")).all()
    for child, col, parent, pcol in rows:
        n = db.scalar(text(f"""SELECT count(*) FROM {child} ch WHERE ch.{col} IS NOT NULL
            AND NOT EXISTS (SELECT 1 FROM {parent} p WHERE p.{pcol} = ch.{col})"""))
        if n:
            bad.append(f"{child}.{col} → {parent}: {n} baris")
    return bad


def _remove_korpus_folders(numbers: list[str]) -> list[str]:
    """Hapus folder sinkron korpus (data/korpus/<nomor>) milik dokumen yang dibersihkan."""
    import json
    import shutil
    from app.corpus.sync import ROOT
    keys, removed = {number_key(n) for n in numbers}, []
    if not ROOT.exists():
        return removed
    for meta in ROOT.glob("*/dokumen.json"):
        try:
            num = json.loads(meta.read_text(encoding="utf-8")).get("canonical_number")
        except (OSError, ValueError):
            continue
        if num and number_key(num) in keys:
            shutil.rmtree(meta.parent)
            removed.append(meta.parent.name)
    return removed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--apply", action="store_true", help="benar-benar menghapus (tanpa ini hanya pratinjau)")
    ap.add_argument("--nomor", action="append", default=[], help="nomor dokumen uji coba manual (boleh berulang)")
    ap.add_argument("--alasan", default="", help="wajib bila memakai --nomor; dicatat di jejak audit")
    args = ap.parse_args()
    if args.nomor and not args.alasan.strip():
        ap.error("--alasan wajib diisi bila memakai --nomor (dicatat di jejak audit)")

    db = SessionLocal()
    try:
        if args.nomor:
            _, missing = _manual_docs(db, args.nomor)
            for n in missing:
                print(f"PERINGATAN: nomor {n!r} tidak ditemukan di database ini (dilewati)")
        todo = collect(db, args.nomor)
        docs = db.execute(text("""SELECT id, canonical_number, title_id, status FROM corpus.document
                                  WHERE id = ANY(:ids) ORDER BY canonical_number"""),
                          {"ids": list(todo.get("corpus.document", []))}).all()
        print(f"Dokumen yang akan dihapus ({len(docs)}):")
        for _, num, title, status in docs:
            print(f"  - {num} · {title} · status {status}")
        print("\nJumlah baris per tabel:")
        for table, ids in sorted(todo.items()):
            print(f"  {table:<38} {len(ids)}")
        if not todo:
            print("  (tidak ada data tes)")
            return
        if not args.apply:
            print("\nPRATINJAU saja, belum ada yang dihapus. Jalankan lagi dengan --apply untuk menghapus.")
            return

        # Trigger imutabilitas (versi terbit, bukti, laporan) dinonaktifkan HANYA di transaksi ini.
        # Karena foreign key juga ikut tidak diperiksa, urutan & kelengkapan dijaga sendiri lalu diverifikasi.
        db.execute(text("SET LOCAL session_replication_role = replica"))
        fks = _fk_graph(db)
        ids_of = {t: list(v) for t, v in todo.items()}
        # tabel tanpa kolom id (mis. obligation_control_map): hapus berdasarkan kolom foreign key-nya
        for child, col, parent in fks:
            if parent in ids_of and not _has_id(db, child):
                db.execute(text(f"DELETE FROM {child} WHERE {col} = ANY(:ids)"), {"ids": ids_of[parent]})
        for table, ids in ids_of.items():
            db.execute(text(f"DELETE FROM {table} WHERE id = ANY(:ids)"), {"ids": ids})
        db.execute(text("SET LOCAL session_replication_role = origin"))

        bad = _dangling(db)
        if bad:
            db.rollback()
            print("\nDIBATALKAN: ada rujukan yang akan putus, tidak ada yang dihapus:")
            for b in bad:
                print("  -", b)
            sys.exit(1)
        # pembersihan dicatat (jejak audit tidak pernah dihapus)
        from app.platform.governance import audit
        for did, num, title, status in docs:
            audit(db, None, "TEST_DATA_PURGED", "document", did,
                  before={"canonical_number": num, "title_id": title, "status": status},
                  after={"reason": args.alasan.strip() or "dokumen buatan tes otomatis"})
        db.commit()
        removed = _remove_korpus_folders([num for _, num, _, _ in docs])
        for f in removed:
            print(f"  folder data/korpus/{f} dihapus")
        print("\nSELESAI: data uji dihapus. Jalankan `python -m seed.validate` untuk memeriksa integritas.")
        if removed:
            print("Commit penghapusan folder data/korpus di atas agar laptop lain tidak mengimpornya lagi;")
            print("anggota tim lain menjalankan perintah yang sama setelah git pull.")
    finally:
        db.close()


if __name__ == "__main__":
    main()