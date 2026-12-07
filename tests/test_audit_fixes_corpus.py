"""Perbaikan hasil audit FRD (30 Nov 2026), bagian korpus & platform:
FR-RKM-007/010 NOT_YET_IN_FORCE + transisi otomatis · FR-RCI-001 ChangeSet otomatis saat versi baru terbit ·
FR-RKM-006 koreksi manusia → confidence 1.0 · FR-GOV-001 login berhasil diaudit."""
import uuid
from datetime import date, timedelta

from sqlalchemy import text


from app.corpus import services
from tests.conftest import ORIGIN, RETRIEVED, P, login

def _doc(client, h):
    body = {"canonical_number": f"POJK AUDIT/{uuid.uuid4().hex[:6]}/2026", "title_id": "Uji perbaikan audit"}
    r = client.post(f"{P}/corpus/documents", headers=h, json=body)
    assert r.status_code == 200, r.text
    return r.json()["data"]["id"]


def _upload(client, h, doc, content: str, effective: date):
    r = client.post(f"{P}/corpus/documents/{doc}/versions", headers=h, files={"file": ("u.txt", content.encode())},
                    data={"effective_date": str(effective), "origin_url": ORIGIN, "retrieved_at": RETRIEVED})
    assert r.status_code == 200, r.text
    return r.json()["data"]["version_id"]


def _status(client, h, doc):
    return next(d for d in client.get(f"{P}/corpus/documents", headers=h).json()["data"] if d["id"] == doc)["status"]


def test_future_effective_date_is_not_yet_in_force_then_auto_activates(client, db, monkeypatch):
    a = login(client, "analyst")
    doc = _doc(client, a)
    future = date.today() + timedelta(days=30)
    vid = _upload(client, a, doc, f"Pasal 1\nBank wajib melapor {uuid.uuid4().hex} setiap bulan.", future)
    assert client.post(f"{P}/corpus/versions/{vid}/publish", headers=a).status_code == 200
    assert _status(client, a, doc) == "NOT_YET_IN_FORCE"

    # tanggal berlaku belum tiba → tidak berubah
    assert doc not in services.activate_due_documents(db)

    # tanggal berlaku tiba → otomatis IN_FORCE, diaudit sebagai transisi sistem
    class Later(date):
        @classmethod
        def today(cls):
            return future
    monkeypatch.setattr(services, "date", Later)
    assert doc in services.activate_due_documents(db)
    db.commit()
    assert _status(client, a, doc) == "IN_FORCE"
    row = db.execute(text("SELECT actor_type, after_state->>'basis' FROM platform.audit_event "
                          "WHERE object_id = :d AND action = 'STATUS_AUTO_TRANSITIONED'"), {"d": doc}).one()
    assert row == ("SYSTEM", "DATE")


def test_publishing_new_version_creates_changeset_automatically(client):
    a = login(client, "analyst")
    doc = _doc(client, a)
    tag = uuid.uuid4().hex
    v1 = _upload(client, a, doc, f"Pasal 1\nBank wajib melapor {tag} dalam 24 jam.", date.today())
    first = client.post(f"{P}/corpus/versions/{v1}/publish", headers=a).json()["data"]
    assert first["change_set_id"] is None  # versi pertama: belum ada pembanding
    v2 = _upload(client, a, doc, f"Pasal 1\nBank wajib melapor {tag} dalam 12 jam.", date.today())
    second = client.post(f"{P}/corpus/versions/{v2}/publish", headers=a).json()["data"]
    assert second["change_set_id"]
    # tombol Bandingkan tetap idempoten: mengembalikan ChangeSet yang sama
    again = client.post(f"{P}/corpus/changes", headers=a, json={"base_version_id": v1, "new_version_id": v2}).json()["data"]
    assert again["change_set_id"] == second["change_set_id"] and again["existing"] is True
    assert any(c["change_type"] == "TEXT_MODIFIED" for c in again["changes"])


def test_manual_correction_sets_confidence_to_one(client, db):
    a = login(client, "analyst")
    doc = _doc(client, a)
    vid = _upload(client, a, doc, f"Uji {uuid.uuid4().hex}\nPasal 1\nPendek.", date.today())  # teks pendek → confidence 0,5
    pv = client.get(f"{P}/corpus/versions/{vid}/provisions", headers=a).json()["data"][0]["provision_version_id"]
    assert float(db.execute(text("SELECT segmentation_confidence FROM corpus.provision_version WHERE id = :i"),
                            {"i": pv}).scalar()) == 0.5
    assert client.patch(f"{P}/corpus/provision-versions/{pv}", headers=a,
                        json={"text": "Bank wajib menyampaikan laporan bulanan kepada OJK."}).status_code == 200
    db.expire_all()
    assert float(db.execute(text("SELECT segmentation_confidence FROM corpus.provision_version WHERE id = :i"),
                            {"i": pv}).scalar()) == 1.0


def test_successful_login_is_audited(client, db):
    before = db.execute(text("SELECT count(*) FROM platform.audit_event WHERE action = 'LOGIN_SUCCESS'")).scalar()
    login(client, "auditor")
    db.expire_all()
    after = db.execute(text("SELECT count(*) FROM platform.audit_event WHERE action = 'LOGIN_SUCCESS'")).scalar()
    assert after == before + 1