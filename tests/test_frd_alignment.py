"""Penyesuaian FRD/TRD (2 Des 2026, migrasi 014):
BR-RKM-002-1 tanggal pengambilan wajib · FRD PUBLISHED→WITHDRAWN disetujui Manajer, objek hilir ditandai (TRD CF-01) ·
FR-RKM-008 normalisasi nomor BI + NUMBER_FORMAT_ANOMALY · FR-RKM-009 pasal penetap dari dokumen sumber, relasi invers,
pasal terdampak PARTIALLY_REVOKES · FR-RCI-001 (b) change set CROSS_DOCUMENT saat AMENDS dikonfirmasi."""
import uuid
from datetime import date, timedelta

from sqlalchemy import text

from tests.conftest import ORIGIN, RETRIEVED, P, approve_applicability, login, uid


def _doc(client, h, number=None, instrument=None):
    number = number or f"{uuid.uuid4().int % 9_000_000 + 1_000_000}/POJK.03/2026"  # rentang lebar: database tes tidak dikosongkan antar-jalan
    body = {"canonical_number": number, "title_id": f"Uji {number}"}
    if instrument:
        body["instrument_type"] = instrument
    r = client.post(f"{P}/corpus/documents", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()["data"]["id"]


def _upload(client, h, doc, content, **extra):
    data = {"effective_date": str(date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED, **extra}
    data = {k: v for k, v in data.items() if v is not None}
    return client.post(f"{P}/corpus/documents/{doc}/versions", headers=h, files={"file": ("u.txt", content.encode())}, data=data)


def _published(client, h, content):
    doc = _doc(client, h)
    r = _upload(client, h, doc, content)
    assert r.status_code == 200, r.text
    vid = r.json()["data"]["version_id"]
    assert client.post(f"{P}/corpus/versions/{vid}/publish", headers=h).status_code == 200
    pv = client.get(f"{P}/corpus/versions/{vid}/provisions", headers=h).json()["data"][0]["provision_version_id"]
    return doc, vid, pv


def _docinfo(client, h, doc):
    return next(d for d in client.get(f"{P}/corpus/documents", headers=h).json()["data"] if d["id"] == doc)


# ---------------------------------------------------------------- BR-RKM-002-1
def test_retrieved_at_is_required_and_not_in_future(client):
    a = login(client, "analyst")
    doc = _doc(client, a)
    tag = uuid.uuid4().hex
    r = _upload(client, a, doc, f"Pasal 1\nIsi {tag}.", retrieved_at=None)
    assert r.status_code == 422 and r.json()["error_code"] == "RETRIEVED_AT_REQUIRED"
    r = _upload(client, a, doc, f"Pasal 1\nIsi {tag}.", retrieved_at=str(date.today() + timedelta(days=1)))
    assert r.status_code == 422 and r.json()["error_code"] == "RETRIEVED_AT_FUTURE"
    assert _upload(client, a, doc, f"Pasal 1\nIsi {tag}.").status_code == 200
    assert _docinfo(client, a, doc)["versions"][0]["retrieved_at"] == RETRIEVED


# ---------------------------------------------------------------- PUBLISHED → WITHDRAWN (Manajer)
def test_withdrawal_needs_manager_approval_and_flags_downstream(client, db):
    a, o, m = login(client, "analyst"), login(client, "officer"), login(client, "manager")
    doc, vid, pv = _published(client, a, f"Pasal 1\nBank wajib menyampaikan laporan bulanan {uuid.uuid4().hex} paling lambat 10 hari kerja.")
    approve_applicability(client, vid, [pv])
    ob = client.post(f"{P}/compliance/obligations/extract", headers=o, json={"provision_version_id": pv}).json()["data"]["obligation_ids"][0]
    client.post(f"{P}/compliance/obligations/{ob}/validate", headers=o, json={"owner_id": uid(client, o, "owner"), "low_confidence_reviewed": True})
    assert client.post(f"{P}/compliance/obligations/{ob}/decision", headers=m, json={"outcome": "APPROVED"}).json()["data"]["state"] == "ACTIVE"

    # Analis mengajukan: versi masih terbit, permintaan menunggu Manajer (tidak lagi diblokir karena dirujuk kewajiban)
    req = client.post(f"{P}/corpus/versions/{vid}/withdraw", headers=a, json={"reason": "Terbit keliru"})
    assert req.status_code == 200, req.text
    assert req.json()["data"]["state"] == "PUBLISHED"
    wid = req.json()["data"]["withdrawal"]["id"]
    assert _docinfo(client, a, doc)["versions"][0]["withdrawal"]["state"] == "PENDING"
    assert client.post(f"{P}/corpus/versions/{vid}/withdraw", headers=a, json={"reason": "lagi"}).json()["error_code"] == "WITHDRAWAL_PENDING"
    # Analis tidak dapat memutuskan; penolakan wajib beralasan
    assert client.post(f"{P}/corpus/withdrawals/{wid}/decision", headers=a, json={"outcome": "APPROVED"}).status_code == 403
    assert client.post(f"{P}/corpus/withdrawals/{wid}/decision", headers=m, json={"outcome": "REJECTED"}).json()["error_code"] == "REASON_REQUIRED"
    assert any(w["id"] == wid for w in client.get(f"{P}/corpus/withdrawals?state=PENDING", headers=m).json()["data"])

    ok = client.post(f"{P}/corpus/withdrawals/{wid}/decision", headers=m, json={"outcome": "APPROVED"})
    assert ok.status_code == 200, ok.text
    assert ok.json()["data"]["state"] == "WITHDRAWN" and ob in ok.json()["data"]["withdrawal"]["impact"]["obligations"]
    assert db.scalar(text("SELECT state FROM compliance.obligation WHERE id = :i"), {"i": ob}) == "REVIEW_REQUIRED"
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :v AND action = 'VERSION_WITHDRAWN'"), {"v": vid}) == 1


def test_withdrawal_rejected_keeps_version_published(client):
    a, m = login(client, "analyst"), login(client, "manager")
    _, vid, _ = _published(client, a, f"Pasal 1\nIsi {uuid.uuid4().hex}.")
    wid = client.post(f"{P}/corpus/versions/{vid}/withdraw", headers=a, json={"reason": "x"}).json()["data"]["withdrawal"]["id"]
    r = client.post(f"{P}/corpus/withdrawals/{wid}/decision", headers=m, json={"outcome": "REJECTED", "reason": "Versi sudah benar"})
    assert r.status_code == 200 and r.json()["data"]["state"] == "PUBLISHED" and r.json()["data"]["withdrawal"]["state"] == "REJECTED"


# ---------------------------------------------------------------- FR-RKM-008
def test_bi_number_formats_normalise_and_anomaly_is_flagged_not_rejected(client):
    a = login(client, "analyst")
    n = uuid.uuid4().int % 9_000_000 + 1_000_000
    doc = _doc(client, a, f"No. {n} Tahun 2025", instrument="PADG")
    info = _docinfo(client, a, doc)
    assert info["canonical_number"] == f"NOMOR {n} TAHUN 2025" and info["number_anomaly"] is False
    dup = client.post(f"{P}/corpus/documents", headers=a, json={"canonical_number": f"Nomor {n} tahun 2025", "title_id": "x"})
    assert dup.status_code == 409 and dup.json()["error_code"] == "DUPLICATE"
    odd = _doc(client, a, f"POJK-ANEH-{n}", instrument="POJK")   # tidak sesuai pola → diterima, ditandai
    assert _docinfo(client, a, odd)["number_anomaly"] is True


# ---------------------------------------------------------------- FR-RKM-009 & FR-RCI-001 (b)
def test_relationship_rules_inverse_scope_and_cross_document(client):
    a, m = login(client, "analyst"), login(client, "manager")
    tag = uuid.uuid4().hex
    old, _, p_old = _published(client, a, f"Pasal 1\nKetentuan lama {tag}.\n\nPasal 2\nKetentuan lama kedua {tag}.")
    new, _, p_new = _published(client, a, f"Pasal 1\nKetentuan pengubah {tag}.")
    rel = lambda body: client.post(f"{P}/corpus/relationships", headers=a, json={"source_document_id": new, "target_document_id": old, **body})

    # pasal penetap harus dari dokumen sumber
    r = rel({"relation_type": "AMENDS", "citing_provision_version_id": p_old})
    assert r.status_code == 422 and r.json()["error_code"] == "CITATION_NOT_IN_SOURCE"

    # PARTIALLY_REVOKES: tanpa pasal terdampak tidak bisa dikonfirmasi; pasal terdampak harus milik target
    pr = rel({"relation_type": "PARTIALLY_REVOKES", "citing_provision_version_id": p_new}).json()["data"]["id"]
    assert client.post(f"{P}/corpus/relationships/{pr}/confirm", headers=m).json()["error_code"] == "SCOPE_REQUIRED"
    bad = client.patch(f"{P}/corpus/relationships/{pr}", headers=a, json={"affected_provision_version_ids": [p_new]})
    assert bad.json()["error_code"] == "AFFECTED_NOT_IN_TARGET"
    assert client.patch(f"{P}/corpus/relationships/{pr}", headers=a, json={"affected_provision_version_ids": [p_old]}).status_code == 200
    assert client.post(f"{P}/corpus/relationships/{pr}/confirm", headers=m).json()["data"]["state"] == "CONFIRMED"
    assert _docinfo(client, a, old)["status"] == "PARTIALLY_REVOKED"

    # relasi invers dapat diambil dari sisi dokumen target
    inc = [x for x in client.get(f"{P}/corpus/relationships?document_id={old}", headers=a).json()["data"] if x["id"] == pr][0]
    assert inc["direction"] == "INCOMING" and inc["inverse_type"] == "PARTIALLY_REVOKED_BY" and inc["affected_provision_version_ids"] == [p_old]

    # AMENDS terkonfirmasi → change set lintas dokumen
    am = rel({"relation_type": "AMENDS", "citing_provision_version_id": p_new}).json()["data"]["id"]
    cs = client.post(f"{P}/corpus/relationships/{am}/confirm", headers=m).json()["data"]["change_set_id"]
    assert cs
    detail = client.get(f"{P}/corpus/changesets/{cs}", headers=a).json()["data"]
    assert detail["status"] == "CROSS_DOCUMENT" and detail["trigger_type"] == "RELATIONSHIP_AMENDS"