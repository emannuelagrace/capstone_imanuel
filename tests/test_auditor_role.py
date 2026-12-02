"""Pengujian peran Internal Auditor: ketertelusuran, verifikasi bukti, kelengkapan audit, dan log AI."""


def test_auditor_workspace_endpoints(client, tokens):
    h = {"Authorization": f"Bearer {tokens['auditor']}"}

    ov = client.get("/api/v1/compliance/auditor/overview", headers=h)
    assert ov.status_code == 200
    assert "audit_events" in ov.json()["data"]

    comp = client.get("/api/v1/compliance/auditor/completeness", headers=h)
    assert comp.status_code == 200
    assert "completeness_percent" in comp.json()["data"]

    ai_logs = client.get("/api/v1/compliance/auditor/ai-logs", headers=h)
    assert ai_logs.status_code == 200
    assert isinstance(ai_logs.json()["data"], list)

    gov = client.get("/api/v1/compliance/auditor/governance-logs", headers=h)
    assert gov.status_code == 200
    assert "approvals" in gov.json()["data"]
    assert "events" in gov.json()["data"]


def test_auditor_is_strictly_read_only(client, tokens):
    h = {"Authorization": f"Bearer {tokens['auditor']}"}
    res = client.post("/api/v1/compliance/obligations", json={"summary": "Percobaan ubah oleh auditor"}, headers=h)
    assert res.status_code == 403