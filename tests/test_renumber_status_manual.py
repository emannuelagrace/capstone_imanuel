"""Migrasi 015: FR-RCI-002 krit. 4 pasal dinomori ulang · FR-AOM-004 (d) jalur manual kewajiban saat AI
tidak tersedia · FR-RKM-010 dasar status dokumen (RELATIONSHIP/DATE/MANUAL_OVERRIDE) dan override berjustifikasi."""
import uuid
from datetime import date

from sqlalchemy import text

from app.ai import gateway
from tests.conftest import ORIGIN, RETRIEVED, P, approve_applicability, login, uid


def _doc(client, h):
    number = f"{uuid.uuid4().int % 9_000_000 + 1_000_000}/POJK.03/2026"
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


def _docinfo(client, h, doc):
    return next(d for d in client.get(f"{P}/corpus/documents", headers=h).json()["data"] if d["id"] == doc)


def _changeset(client, h, cs_id):
    return client.get(f"{P}/corpus/changesets/{cs_id}", headers=h).json()["data"]


# ---------------------------------------------------------------- FR-RCI-002 krit. 4
def test_renumbered_provision_is_not_text_modified(client):
    a = login(client, "analyst")
    doc, tag = _doc(client, a), uuid.uuid4().hex
    _publish(client, a, doc, f"Pasal 1\nBank wajib melapor {tag}.\n\nPasal 2\nLaporan disampaikan elektronik {tag}.")
    _, pub = _publish(client, a, doc, f"Pasal 1\nBank wajib melapor {tag}.\n\nPasal 3\nLaporan disampaikan elektronik {tag}.")
    cs = _changeset(client, a, pub["change_set_id"])
    assert [c["change_type"] for c in cs["changes"]] == ["PROVISION_RENUMBERED"]
    assert cs["changes"][0]["is_material"] is False and "<del>Pasal 2</del> <ins>Pasal 3</ins>" in cs["changes"][0]["diff_html"]
    # BR-RCI-002-2: Pasal 1, 2, 3 diperhitungkan semua; hanya Pasal 1 yang tidak tersentuh
    assert cs["provisions_total"] == 3 and cs["unchanged"] == 1


def test_inserted_provision_shifts_numbers_as_renumbered_plus_added(client):
    a = login(client, "analyst")
    doc, tag = _doc(client, a), uuid.uuid4().hex
    _publish(client, a, doc, f"Pasal 1\nKetentuan A {tag}.\n\nPasal 2\nKetentuan B {tag}.")
    _, pub = _publish(client, a, doc, f"Pasal 1\nKetentuan sisipan baru {tag}.\n\nPasal 2\nKetentuan A {tag}.\n\nPasal 3\nKetentuan B {tag}.")
    cs = _changeset(client, a, pub["change_set_id"])
    assert sorted(c["change_type"] for c in cs["changes"]) == ["PROVISION_ADDED", "PROVISION_RENUMBERED", "PROVISION_RENUMBERED"]
    assert cs["provisions_total"] == 3 and cs["unchanged"] == 0


# ---------------------------------------------------------------- FR-AOM-004 (d)
def test_manual_obligation_path_when_ai_unavailable(client, db, monkeypatch):
    a, o, m = login(client, "analyst"), login(client, "officer"), login(client, "manager")
    doc = _doc(client, a)
    vid, _ = _publish(client, a, doc, f"Pasal 1\nBank wajib menyampaikan laporan bulanan {uuid.uuid4().hex} paling lambat 10 hari kerja.")
    pv = _pv(client, a, vid)
    approve_applicability(client, vid, [pv])

    def down(*_a, **_k):
        raise gateway.AIUnavailableException("layanan AI dimatikan untuk uji")
    monkeypatch.setattr(gateway, "extract_obligations", down)
    r = client.post(f"{P}/compliance/obligations/extract", headers=o, json={"provision_version_id": pv})
    assert r.status_code == 503 and r.json()["error_code"] == "AI_UNAVAILABLE"
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :p AND action = 'AI_SERVICE_UNAVAILABLE'"), {"p": pv}) == 1

    url = f"{P}/compliance/obligations/manual"
    assert client.post(url, headers=a, json={"provision_version_id": pv, "plain_language_summary": "x"}).status_code == 403
    assert client.post(url, headers=o, json={"provision_version_id": pv, "plain_language_summary": " "}).json()["error_code"] == "SUMMARY_REQUIRED"
    r = client.post(url, headers=o, json={"provision_version_id": pv, "plain_language_summary": "Laporan bulanan ke OJK",
                                          "required_actions": ["Susun laporan", ""], "deadline_expression": "10 hari kerja"})
    assert r.status_code == 200, r.text
    ob = r.json()["data"]["id"]
    assert r.json()["data"]["state"] == "IN_VALIDATION"
    row = next(x for x in client.get(f"{P}/compliance/obligations", headers=o).json()["data"] if x["id"] == ob)
    assert row["derived_from_ai"] is False and row["required_actions"] == ["Susun laporan"] and row["deadline"] == "10 hari kerja"
    # jalur validasi penuh: Pejabat memvalidasi → Manajer menyetujui
    v = client.post(f"{P}/compliance/obligations/{ob}/validate", headers=o, json={"owner_id": uid(client, o, "owner")})
    assert v.status_code == 200 and v.json()["data"]["state"] == "PENDING_APPROVAL"
    assert client.post(f"{P}/compliance/obligations/{ob}/decision", headers=m, json={"outcome": "APPROVED"}).json()["data"]["state"] == "ACTIVE"


# ---------------------------------------------------------------- FR-RKM-010
def test_status_basis_and_manual_override_rules(client, db):
    a, o = login(client, "analyst"), login(client, "officer")
    draft_only = _doc(client, a)
    doc = _doc(client, a)
    _publish(client, a, doc, f"Pasal 1\nIsi {uuid.uuid4().hex}.")
    info = _docinfo(client, a, doc)
    assert info["status"] == "IN_FORCE" and info["status_basis"] == "DATE"

    url = f"{P}/corpus/documents/{doc}/status"
    body = {"status": "SUPERSEDED_WITH_TRANSITION", "justification": "Diganti POJK baru, ketentuan lama berlaku s.d. 2027"}
    assert client.post(url, headers=o, json=body).status_code == 403
    assert client.post(url, headers=a, json={**body, "justification": ""}).json()["error_code"] == "JUSTIFICATION_REQUIRED"
    assert client.post(url, headers=a, json=body).json()["error_code"] == "TRANSITION_NOTE_REQUIRED"
    assert client.post(url, headers=a, json={"status": "DRAFT", "justification": "x"}).json()["error_code"] == "INVALID_STATUS"
    assert client.post(f"{P}/corpus/documents/{draft_only}/status", headers=a,
                       json={"status": "UNKNOWN", "justification": "x"}).json()["error_code"] == "NO_PUBLISHED_VERSION"

    r = client.post(url, headers=a, json={**body, "transitional_note": "Pasal 3 tetap berlaku sampai 31 Des 2027"})
    assert r.status_code == 200, r.text
    info = _docinfo(client, a, doc)
    assert info["status"] == "SUPERSEDED_WITH_TRANSITION" and info["status_basis"] == "MANUAL_OVERRIDE"
    assert info["status_justification"] == body["justification"] and info["transitional_note"].startswith("Pasal 3")
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :d AND action = 'STATUS_OVERRIDE_RECORDED'"), {"d": doc}) == 1
    assert client.post(url, headers=a, json={**body, "transitional_note": "lagi"}).json()["error_code"] == "STATUS_UNCHANGED"


def test_confirmed_relationship_records_relationship_basis(client):
    a, m = login(client, "analyst"), login(client, "manager")
    tag = uuid.uuid4().hex
    old, new = _doc(client, a), _doc(client, a)
    _publish(client, a, old, f"Pasal 1\nKetentuan lama {tag}.")
    v_new, _ = _publish(client, a, new, f"Pasal 1\nKetentuan pencabut {tag}.")
    rel = client.post(f"{P}/corpus/relationships", headers=a, json={"source_document_id": new, "target_document_id": old,
                      "relation_type": "REVOKES", "citing_provision_version_id": _pv(client, a, v_new)}).json()["data"]["id"]
    assert client.post(f"{P}/corpus/relationships/{rel}/confirm", headers=m).status_code == 200
    info = _docinfo(client, a, old)
    assert info["status"] == "REVOKED" and info["status_basis"] == "RELATIONSHIP"