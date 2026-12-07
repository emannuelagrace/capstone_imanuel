"""FRD Eksibit 24 — DRAFT berarti belum pernah terbit. Dokumen yang pernah terbit lalu seluruh versi
terbitnya ditarik berstatus UNKNOWN (BR-RKM-010-2: tidak dapat disitasi dalam laporan yang diterbitkan)."""
import uuid
from datetime import date

from sqlalchemy import text

from tests.conftest import ORIGIN, RETRIEVED, P, login


def _doc_published(client, h, content):
    number = f"{uuid.uuid4().int % 9_000_000 + 1_000_000}/POJK.03/2026"
    doc = client.post(f"{P}/corpus/documents", headers=h, json={"canonical_number": number, "title_id": f"Uji {number}"}).json()["data"]["id"]
    r = client.post(f"{P}/corpus/documents/{doc}/versions", headers=h, files={"file": ("u.txt", content.encode())},
                    data={"effective_date": str(date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED})
    vid = r.json()["data"]["version_id"]
    assert client.post(f"{P}/corpus/versions/{vid}/publish", headers=h).status_code == 200
    return doc, vid


def _status(client, h, doc):
    return next(d for d in client.get(f"{P}/corpus/documents", headers=h).json()["data"] if d["id"] == doc)["status"]


def test_withdrawing_last_published_version_sets_unknown_not_draft(client, db):
    a, m = login(client, "analyst"), login(client, "manager")
    doc, vid = _doc_published(client, a, f"Pasal 1\nIsi {uuid.uuid4().hex}.")
    assert _status(client, a, doc) == "IN_FORCE"
    wid = client.post(f"{P}/corpus/versions/{vid}/withdraw", headers=a, json={"reason": "Terbit keliru"}).json()["data"]["withdrawal"]["id"]
    r = client.post(f"{P}/corpus/withdrawals/{wid}/decision", headers=m, json={"outcome": "APPROVED"})
    assert r.status_code == 200, r.text
    assert r.json()["data"]["document_status"] == "UNKNOWN" and _status(client, a, doc) == "UNKNOWN"
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :d AND action = 'DOCUMENT_STATUS_CHANGED'"),
                     {"d": doc}) == 1

    # versi baru diterbitkan → dokumen berlaku lagi
    r = client.post(f"{P}/corpus/documents/{doc}/versions", headers=a, files={"file": ("u2.txt", f"Pasal 1\nIsi baru {uuid.uuid4().hex}.".encode())},
                    data={"effective_date": str(date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED})
    assert client.post(f"{P}/corpus/versions/{r.json()['data']['version_id']}/publish", headers=a).status_code == 200
    assert _status(client, a, doc) == "IN_FORCE"