P = "/api/v1/corpus/taxonomy/overview"


def test_admin_can_view_taxonomy_overview(client, tokens):
    r = client.get(P, headers={"Authorization": f"Bearer {tokens['admin']}"})
    assert r.status_code == 200
    d = r.json()["data"]
    assert "THEME" in d["vocabulary"] and "THEME" in d["rules"]


def test_executive_cannot_view_taxonomy_overview(client, tokens):
    r = client.get(P, headers={"Authorization": f"Bearer {tokens['executive']}"})
    assert r.status_code == 403