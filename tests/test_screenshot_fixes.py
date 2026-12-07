"""Perbaikan dari uji manual (2 Des 2026): FR-RKM-008 c nomor ganda menyebut dokumen yang ada ·
FR-RCI-001 a / BR-RCI-002-2 change set NO_CHANGE + cakupan pasal · FR-RKM-009 b relasi melingkar
dan REL_EDITABLE (sunting/hapus relasi tidak lagi error 500)."""
import uuid
from datetime import date

from sqlalchemy import text

from tests.conftest import ORIGIN, RETRIEVED, P, login


def _doc(client, h, number=None):
    number = number or f"{uuid.uuid4().hex[:8]}/POJK.03/2026"
    r = client.post(f"{P}/corpus/documents", headers=h, json={"canonical_number": number, "title_id": f"Uji {number}"})
    assert r.status_code == 200, r.text
    return r.json()["data"]["id"]


def _publish(client, h, doc, content):
    r = client.post(f"{P}/corpus/documents/{doc}/versions", headers=h, files={"file": ("u.txt", content.encode())},
                    data={"effective_date": str(date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED})
    assert r.status_code == 200, r.text
    vid = r.json()["data"]["version_id"]
    pub = client.post(f"{P}/corpus/versions/{vid}/publish", headers=h)
    assert pub.status_code == 200, pub.text
    return vid, pub.json()["data"]


def _pv(client, h, vid):
    return client.get(f"{P}/corpus/versions/{vid}/provisions", headers=h).json()["data"][0]["provision_version_id"]


def test_duplicate_number_with_prefix_is_blocked_and_names_existing_document(client):
    a = login(client, "analyst")
    n = str(uuid.uuid4().int % 9_000_000 + 1_000_000)
    _doc(client, a, f"{n}/POJK.05/2021")
    r = client.post(f"{P}/corpus/documents", headers=a, json={"canonical_number": f"POJK {n} / pojk.05/2021", "title_id": "x"})
    assert r.status_code == 409
    err = r.json()
    assert err["error_code"] == "DUPLICATE" and f"Uji {n}/POJK.05/2021" in str(err)


def test_identical_versions_produce_no_change_changeset_with_full_coverage(client, db):
    a = login(client, "analyst")
    doc = _doc(client, a)
    tag = uuid.uuid4().hex
    body = f"Pasal 1\nBank wajib melapor {tag}.\n\nPasal 2\nLaporan elektronik {tag}."
    _publish(client, a, doc, body)
    _, pub = _publish(client, a, doc, body + "\n")  # teks pasal sama, berkas beda satu bita
    cs = client.get(f"{P}/corpus/changesets/{pub['change_set_id']}", headers=a).json()["data"]
    assert cs["status"] == "NO_CHANGE" and cs["changes"] == [] and cs["unchanged"] == cs["provisions_total"] == 2
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :c AND action = 'CHANGESET_CLOSED_NO_CHANGE'"),
                     {"c": pub["change_set_id"]}) == 1


def test_changed_versions_count_every_provision(client):
    a = login(client, "analyst")
    doc = _doc(client, a)
    tag = uuid.uuid4().hex
    _publish(client, a, doc, f"Pasal 1\nLapor {tag} 24 jam.\n\nPasal 2\nTetap {tag}.")
    _, pub = _publish(client, a, doc, f"Pasal 1\nLapor {tag} 12 jam.\n\nPasal 2\nTetap {tag}.")
    cs = client.get(f"{P}/corpus/changesets/{pub['change_set_id']}", headers=a).json()["data"]
    assert cs["status"] == "OPEN" and len(cs["changes"]) == 1 and cs["unchanged"] == 1 and cs["provisions_total"] == 2


def test_relationship_cycle_is_blocked_and_edit_delete_work(client):
    a = login(client, "analyst")
    tag = uuid.uuid4().hex
    d1, d2 = _doc(client, a), _doc(client, a)
    v1, _ = _publish(client, a, d1, f"Pasal 1\nDokumen lama {tag}.")
    v2, _ = _publish(client, a, d2, f"Pasal 1\nDokumen baru mencabut {tag}.")
    p1, p2 = _pv(client, a, v1), _pv(client, a, v2)
    rel = lambda s, t, typ, pv: client.post(f"{P}/corpus/relationships", headers=a, json={
        "source_document_id": s, "target_document_id": t, "relation_type": typ, "citing_provision_version_id": pv})
    assert rel(d2, d1, "REVOKES", p2).status_code == 200
    # B REVOKES A sementara A REVOKES B → melingkar
    r = rel(d1, d2, "REVOKES", p1)
    assert r.status_code == 409 and r.json()["error_code"] == "RELATION_CYCLE"
    # REFERS_TO arah sebaliknya tetap boleh (tidak mengubah status)
    ref = rel(d1, d2, "REFERS_TO", p1)
    assert ref.status_code == 200
    # sunting & hapus usulan relasi berjalan (sebelumnya NameError REL_EDITABLE → 500)
    rid = ref.json()["data"]["id"]
    assert client.patch(f"{P}/corpus/relationships/{rid}", headers=a, json={"note": "catatan"}).status_code == 200
    assert client.delete(f"{P}/corpus/relationships/{rid}", headers=a).status_code == 200