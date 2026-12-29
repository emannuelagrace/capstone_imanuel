from datetime import date

from sqlalchemy import select

from app.compliance.models import RemediationAction
from app.corpus.diff_engine import semantic_flags
from app.shared.database import SessionLocal
from tests.conftest import P, login


def test_penanda_perubahan():
    pairs = [("Yang dimaksud dengan Bank adalah bank. Bank wajib lapor 30 hari.", "Bank wajib lapor 14 hari.")]
    assert semantic_flags(date(2025, 1, 1), date(2026, 1, 1), pairs) == [
        "EFFECTIVE_DATE_CHANGED", "DEFINITION_CHANGED", "OBLIGATION_WORDING_CHANGED"]


def test_banding_dua_peraturan(client):
    h = login(client, "officer")
    nums = [d["canonical_number"] for d in client.get(f"{P}/corpus/catalog?limit=100", headers=h).json()["data"]["items"]
            if d["canonical_number"].startswith("POJK")]
    body = {"kind": "compare_docs", "document_number": nums[0], "document_number_b": nums[0]}
    assert client.post(f"{P}/compliance/draft", headers=h, json=body).status_code == 422
    r = client.post(f"{P}/compliance/draft", headers=h, json={**body, "document_number_b": nums[1]})
    assert r.status_code in (200, 404), r.text


def test_label_manual(client):
    h = login(client, "analyst")
    doc = client.get(f"{P}/corpus/catalog?limit=1", headers=h).json()["data"]["items"][0]
    for _ in range(2):  # label yang sama dua kali tidak boleh galat
        r = client.post(f"{P}/corpus/documents/{doc['id']}/labels", headers=h, json={"dimension": "TOPIC", "value": "Cybersecurity"})
        assert r.status_code == 200, r.text


def test_persetujuan_pemetaan_dan_kemajuan(client):
    o, m = login(client, "officer"), login(client, "manager")
    c = client.post(f"{P}/compliance/controls", headers=o, json={"title": "Uji objective", "objective": "Tujuan"})
    assert c.status_code == 200, c.text
    obligations = [x for x in client.get(f"{P}/compliance/obligations", headers=o).json()["data"] if x["state"] == "ACTIVE"]
    if obligations:
        url = f"{P}/compliance/obligations/{obligations[0]['id']}/controls/{c.json()['data']['id']}"
        assert client.post(url, headers=o, json={"coverage": "FULL"}).status_code == 200
        assert client.post(url + "/approve", headers=m).status_code == 200
        assert client.post(url + "/approve", headers=m).status_code == 409
    with SessionLocal() as db:
        aid = db.scalar(select(RemediationAction.id).where(RemediationAction.state.in_(("OPEN", "IN_PROGRESS"))))
    if aid:
        url = f"{P}/compliance/actions/{aid}/progress"
        assert client.post(url, headers=o, json={"note": " "}).status_code == 422
        assert client.post(url, headers=o, json={"note": "50% selesai"}).status_code == 200