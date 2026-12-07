"""Perbaikan hasil audit (30 Nov 2026), bagian temuan:
FR-EVR-004 / proposal slide 16 — akar penyebab, rekomendasi tindakan, dan prioritas pada temuan."""
from tests.conftest import P, login, make_active_obligation, uid


def test_finding_root_cause_recommendation_priority(client, db):
    o = login(client, "officer")
    ob = make_active_obligation(client)
    r = client.post(f"{P}/compliance/findings", headers=o, json={
        "obligation_id": ob, "title": "Laporan insiden terlambat", "description": "Uji temuan",
        "severity": "HIGH", "owner_id": uid(client, o, "owner"),
        "root_cause": "Prosedur belum memuat batas 24 jam", "recommendation": "Perbarui SOP insiden",
        "priority": "HIGH"})
    assert r.status_code == 200, r.text
    f = client.get(f"{P}/compliance/findings/{r.json()['data']['id']}", headers=o).json()["data"]
    assert (f["root_cause"], f["recommendation"], f["priority"]) == (
        "Prosedur belum memuat batas 24 jam", "Perbarui SOP insiden", "HIGH")
    bad = client.post(f"{P}/compliance/findings", headers=o, json={
        "obligation_id": ob, "title": "x", "description": "x", "owner_id": uid(client, o, "owner"), "priority": "URGENT"})
    assert bad.status_code == 422