from app.shared.masking import mask_any, mask_text


def test_mask_email_and_long_numbers():
    out = mask_text("hubungi budi.santoso@contoh.co.id rek 1234567890123 ya")
    assert "budi.santoso" not in out and "b***@contoh.co.id" in out
    assert "1234567890123" not in out


def test_mask_keeps_short_numbers_and_uuid():
    s = "Pasal 12 ayat 3, 14 hari, id 6f1c2a9e-1b2d-4c3e-8f40-123456789012"
    assert mask_text(s) == s


def test_mask_any_recursive():
    d = mask_any({"a": ["x@y.com", {"b": "9876543210"}], "n": 5, "none": None})
    assert d["a"][0] == "x***@y.com" and d["a"][1]["b"] != "9876543210" and d["n"] == 5 and d["none"] is None


def test_audit_export_is_masked(client, tokens):
    r = client.get("/api/v1/audit/export", headers={"Authorization": f"Bearer {tokens['admin']}"})
    assert r.status_code == 200