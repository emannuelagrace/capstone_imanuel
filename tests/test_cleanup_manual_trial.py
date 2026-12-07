"""Pembersihan dokumen UJI COBA manual (bukan peraturan asli) lewat seed.cleanup_test_data --nomor:
data aplikasi terhapus termasuk versi yang sudah terbit & folder data/korpus, tetapi jejak audit tetap ada
dan pembersihannya sendiri tercatat (TEST_DATA_PURGED)."""
import json
import sys
import uuid
from datetime import date

from sqlalchemy import text

from app.corpus import sync
from seed import cleanup_test_data
from tests.conftest import ORIGIN, P, login

RETRIEVED = "2026-01-15"  # tanggal pengambilan (wajib sejak penyesuaian FRD; diabaikan sebelum itu)


def test_manual_trial_document_is_purged_with_audit_trail(client, db, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(sync, "ROOT", tmp_path)
    a = login(client, "analyst")
    n = uuid.uuid4().int % 9_000_000 + 1_000_000
    number = f"{n}/POJK.03/2026"
    keep = f"{n + 1}/POJK.03/2026"
    ids = {}
    for num in (number, keep):
        doc = client.post(f"{P}/corpus/documents", headers=a, json={"canonical_number": num, "title_id": "Uji coba"}).json()["data"]["id"]
        vid = client.post(f"{P}/corpus/documents/{doc}/versions", headers=a, files={"file": ("u.txt", f"Pasal 1\nIsi {uuid.uuid4().hex}.".encode())},
                          data={"effective_date": str(date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED}).json()["data"]["version_id"]
        client.post(f"{P}/corpus/versions/{vid}/publish", headers=a)
        ids[num] = (doc, vid)
    doc, vid = ids[number]  # versi uji coba sudah TERBIT (tidak bisa dihapus lewat aplikasi)
    folder = tmp_path / "uji"
    folder.mkdir()
    (folder / "dokumen.json").write_text(json.dumps({"canonical_number": number}), encoding="utf-8")
    db.commit()

    # pratinjau (tanpa --apply) tidak menghapus apa pun
    monkeypatch.setattr(sys, "argv", ["x", "--nomor", f"POJK {number}", "--alasan", "dokumen uji coba"])
    cleanup_test_data.main()
    assert db.scalar(text("SELECT count(*) FROM corpus.document WHERE id = :d"), {"d": doc}) == 1

    monkeypatch.setattr(sys, "argv", ["x", "--nomor", number, "--alasan", "dokumen uji coba", "--apply"])
    cleanup_test_data.main()
    db.expire_all()
    assert db.scalar(text("SELECT count(*) FROM corpus.document WHERE id = :d"), {"d": doc}) == 0
    assert db.scalar(text("SELECT count(*) FROM corpus.document WHERE id = :d"), {"d": ids[keep][0]}) == 1  # dokumen lain utuh
    assert not folder.exists()
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :d AND action = 'TEST_DATA_PURGED'"), {"d": doc}) == 1
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :v AND action = 'VERSION_PUBLISHED'"), {"v": vid}) == 1  # audit lama tetap
    assert "SELESAI" in capsys.readouterr().out
