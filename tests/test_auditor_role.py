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
    
A = "/api/v1/compliance/auditor"


def _h(tokens, who):
    return {"Authorization": f"Bearer {tokens[who]}"}


def test_auditor_is_strictly_read_only(client, tokens):
    h = {"Authorization": f"Bearer {tokens['auditor']}"}
    # endpoint tulis yang benar-benar ada: auditor harus ditolak oleh RBAC (403), bukan 405/404
    for method, path, body in (
        ("post", "/api/v1/compliance/obligations/extract", {}),
        ("post", "/api/v1/compliance/risks", {"title": "uji"}),
        ("post", "/api/v1/compliance/controls", {"title": "uji"}),
    ):
        res = getattr(client, method)(path, json=body, headers=h)
        assert res.status_code == 403, (path, res.status_code)


def test_auditor_verify_evidence_integrity(client, tokens):
    h = _h(tokens, "auditor")
    ev = client.get(f"{A}/evidence", headers=h)
    assert ev.status_code == 200
    items = ev.json()["data"]
    if not items:
        import pytest
        pytest.skip("Belum ada evidence pada data seed")
    r = client.post(f"{A}/evidence/{items[0]['id']}/verify", headers=h)
    assert r.status_code == 200
    assert r.json()["data"]["result"] in {"MATCH", "MISMATCH", "MISSING"}


def test_auditor_endpoints_closed_to_other_roles(client, tokens):
    for who in ("owner", "executive", "officer"):
        for path in ("overview", "completeness", "ai-logs", "governance-logs"):
            r = client.get(f"{A}/{path}", headers=_h(tokens, who))
            assert r.status_code == 403, (who, path, r.status_code)