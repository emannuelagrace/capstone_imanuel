"""Integrasi 4 peran (Administrator, Auditor, Eksekutif, Pemilik Kontrol):
FR-GOV-002 (a) + krit. 3 menonaktifkan pemilik → objek yatim didaftar tanpa melanggar ck_active_needs_owner ·
FR-RKM-001 / TRD §8.3 sumber regulasi disetujui Manajer Kepatuhan, bukan Administrator."""
import uuid

from sqlalchemy import text

from tests.conftest import P, login, make_active_obligation


def test_deactivating_owner_of_active_obligation_lists_orphans_without_error(client, db):
    adm, officer = login(client, "admin"), login(client, "officer")
    name = f"pemilik{uuid.uuid4().hex[:6]}"
    r = client.post(f"{P}/admin/users", headers=adm, json={"username": name, "email": f"{name}@contoh.id",
                    "password": "rahasia123", "roles": ["BUSINESS_CONTROL_OWNER"], "justification": "uji yatim"})
    assert r.status_code == 200, r.text
    uid = r.json()["data"]["id"]
    ob = make_active_obligation(client)
    db.execute(text("UPDATE compliance.obligation SET owner_id = :u WHERE id = :o"), {"u": uid, "o": ob})
    db.commit()
    fid = client.post(f"{P}/compliance/findings", headers=officer, json={
        "obligation_id": ob, "title": "Temuan uji yatim", "description": "uji", "severity": "LOW", "owner_id": uid}).json()["data"]["id"]

    # justifikasi wajib (BR-GOV-002-3)
    assert client.patch(f"{P}/admin/users/{uid}", headers=adm, json={"is_active": False}).json()["error_code"] == "JUSTIFICATION_REQUIRED"
    r = client.patch(f"{P}/admin/users/{uid}", headers=adm, json={"is_active": False, "justification": "pegawai mutasi"})
    assert r.status_code == 200, r.text
    orphans = {o["object_id"]: o for o in r.json()["data"]["orphaned_object_ids"]}
    # kewajiban ACTIVE wajib berpemilik → pemilik dipertahankan, ditandai perlu dialihkan
    assert orphans[ob]["owner_cleared"] is False and orphans[ob]["needs_reassignment"] is True
    assert str(db.scalar(text("SELECT owner_id FROM compliance.obligation WHERE id = :o"), {"o": ob})) == uid
    # objek lain dikosongkan pemiliknya
    assert orphans[fid]["owner_cleared"] is True
    assert db.scalar(text("SELECT owner_id FROM compliance.finding WHERE id = :f"), {"f": fid}) is None
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE object_id = :u AND action = 'USER_ASSIGNMENTS_ORPHANED'"),
                     {"u": uid}) == 1
    # terlihat oleh Auditor Internal di cek kelengkapan
    checks = {c["code"]: c for c in client.get(f"{P}/compliance/auditor/completeness", headers=login(client, "auditor")).json()["data"]["checks"]}
    assert checks["OBLIGATION_OWNER_INACTIVE"]["count"] >= 1


def test_source_is_approved_by_manager_not_admin(client):
    tag = uuid.uuid4().hex[:6]
    sid = client.post(f"{P}/corpus/sources", headers=login(client, "analyst"), json={
        "name": f"Sumber Integrasi {tag}", "category": "OJK", "issuer_name": "Otoritas Jasa Keuangan",
        "base_url": f"https://integrasi-{tag}.example.id", "permitted_use_statement": "Publik; untuk uji.", "submit": True}).json()["data"]["id"]
    assert client.post(f"{P}/corpus/sources/{sid}/decision", headers=login(client, "admin"), json={"outcome": "APPROVED"}).status_code == 403
    r = client.post(f"{P}/corpus/sources/{sid}/approve", headers=login(client, "manager"), json={"outcome": "APPROVED"})
    assert r.status_code == 200 and r.json()["data"]["status"] == "ACTIVE"


def test_role_combination_violating_sod_is_rejected_and_audited(client, db):
    """FR-GOV-002 / FRD §4.3: kombinasi peran yang melanggar pemisahan tugas ditolak (SOD_ROLE_CONFLICT) dan tercatat."""
    adm = login(client, "admin")
    name = f"sod{uuid.uuid4().hex[:6]}"
    # Auditor Internal + peran yang dapat menulis → ditolak
    r = client.post(f"{P}/admin/users", headers=adm, json={"username": name, "email": f"{name}@contoh.id", "password": "rahasia123",
                    "roles": ["INTERNAL_AUDITOR", "COMPLIANCE_OFFICER"], "justification": "uji SoD"})
    assert r.status_code == 409 and r.json()["error_code"] == "SOD_ROLE_CONFLICT"
    assert db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE action = 'SOD_CONFLICT_DETECTED' "
                          "AND after_state->>'username' = :n"), {"n": name}) == 1
    # Administrator + peran pengambil keputusan → ditolak
    r = client.post(f"{P}/admin/users", headers=adm, json={"username": name, "email": f"{name}@contoh.id", "password": "rahasia123",
                    "roles": ["SYSTEM_ADMINISTRATOR", "COMPLIANCE_MANAGER"], "justification": "uji SoD"})
    assert r.status_code == 409 and r.json()["error_code"] == "SOD_ROLE_CONFLICT"
    # kombinasi yang sah diterima, lalu perubahan ke kombinasi terlarang ditolak
    r = client.post(f"{P}/admin/users", headers=adm, json={"username": name, "email": f"{name}@contoh.id", "password": "rahasia123",
                    "roles": ["REGULATORY_ANALYST", "LEGAL_REVIEWER"], "justification": "uji SoD"})
    assert r.status_code == 200, r.text
    uid = r.json()["data"]["id"]
    r = client.patch(f"{P}/admin/users/{uid}", headers=adm, json={"roles": ["INTERNAL_AUDITOR", "REGULATORY_ANALYST"],
                     "justification": "uji SoD"})
    assert r.status_code == 409 and r.json()["error_code"] == "SOD_ROLE_CONFLICT"
