"""Admin mengelola taksonomi & aturan klasifikasi (PDF hal. 7)."""
import uuid

P = "/api/v1/corpus/taxonomy"


def _h(tokens, who):
    return {"Authorization": f"Bearer {tokens[who]}"}


def test_admin_can_view_taxonomy_overview(client, tokens):
    r = client.get(f"{P}/overview", headers=_h(tokens, "admin"))
    assert r.status_code == 200
    d = r.json()["data"]
    assert "THEME" in d["vocabulary"]
    assert any(x["dimension"] == "THEME" for x in d["rules"])      # aturan bawaan terisi otomatis


def test_executive_cannot_view_taxonomy_overview(client, tokens):
    assert client.get(f"{P}/overview", headers=_h(tokens, "executive")).status_code == 403


def test_admin_create_update_rule_with_audit(client, tokens):
    h = _h(tokens, "admin")
    kw = f"kripto-{uuid.uuid4().hex[:6]}"
    body = {"dimension": "THEME", "keyword": kw, "value": "Fintech dan inovasi digital", "justification": "uji"}
    c = client.post(f"{P}/rules", json=body, headers=h)
    assert c.status_code == 200, c.text
    rid = c.json()["data"]["id"]
    assert client.post(f"{P}/rules", json=body, headers=h).status_code == 409          # duplikat ditolak
    u = client.post(f"{P}/rules/{rid}", json={"is_active": False, "justification": "uji nonaktif"}, headers=h)
    assert u.status_code == 200 and u.json()["data"]["is_active"] is False
    ov = client.get(f"{P}/overview", headers=h).json()["data"]
    assert any(x["id"] == rid and x["is_active"] is False for x in ov["rules"])
    audit = client.get("/api/v1/audit?limit=50&action=TAXONOMY_RULE_UPDATED", headers=h)
    assert audit.status_code == 200


def test_rule_requires_justification_and_valid_dimension(client, tokens):
    h = _h(tokens, "admin")
    bad_dim = client.post(f"{P}/rules", json={"dimension": "MATERIALITY", "keyword": "x", "value": "y", "justification": "z"}, headers=h)
    assert bad_dim.status_code == 422
    no_why = client.post(f"{P}/rules", json={"dimension": "THEME", "keyword": "abc", "value": "y", "justification": "  "}, headers=h)
    assert no_why.status_code in (400, 422)


def test_only_admin_can_manage_rules(client, tokens):
    body = {"dimension": "THEME", "keyword": "tidak-boleh", "value": "Tata kelola", "justification": "uji"}
    for who in ("officer", "analyst", "auditor", "executive", "owner"):
        assert client.post(f"{P}/rules", json=body, headers=_h(tokens, who)).status_code == 403, who


def test_deactivated_rule_is_not_used_for_suggestions(client, tokens, db):
    from app.corpus.review import active_rules
    h = _h(tokens, "admin")
    kw = f"uji-{uuid.uuid4().hex[:6]}"
    rid = client.post(f"{P}/rules", json={"dimension": "THEME", "keyword": kw, "value": "Tata kelola",
                                          "justification": "uji"}, headers=h).json()["data"]["id"]
    db.expire_all()
    assert kw in active_rules(db, "THEME")
    client.post(f"{P}/rules/{rid}", json={"is_active": False, "justification": "uji"}, headers=h)
    db.expire_all()
    assert kw not in active_rules(db, "THEME")