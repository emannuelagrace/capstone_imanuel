"""Uji fitur migrasi 022: menutup kesenjangan FRD/TRD. Tiap tes menyebut aturan yang diujinya."""
import io
import uuid
from datetime import date, datetime, timedelta, timezone

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError

from app.compliance import scheduled
from app.compliance.deadlines import compute
from app.compliance.models import Obligation
from app.compliance.obligation_schema import normalise_frequency, parse_deadline
from app.corpus.amendments import parse_instructions
from app.corpus.segmenter import segment_text
from app.corpus.units import parse_units
from app.shared.config import settings
from tests.conftest import ORIGIN, P, RETRIEVED, approve_applicability, login, make_active_obligation, second_officer, uid

D = lambda n: str(date.today() + timedelta(days=n))  # noqa: E731
C = f"{P}/compliance"


@pytest.fixture(scope="module")
def H(client):
    return {n: login(client, n) for n in ("analyst", "officer", "owner", "legal", "manager", "auditor", "executive", "admin")}


def _doc(client, H, body, title="Uji Bank Umum", eff=None, publish=True, number=None):
    number = number or f"POJK FRD/{uuid.uuid4().hex[:8]}/2026"
    d = client.post(f"{P}/corpus/documents", headers=H["analyst"], json={"canonical_number": number, "title_id": title}).json()["data"]["id"]
    return d, _version(client, H, d, body, eff, publish), number


def _version(client, H, d, body, eff=None, publish=True):
    r = client.post(f"{P}/corpus/documents/{d}/versions", headers=H["analyst"], files={"file": ("t.txt", f"x {uuid.uuid4().hex}\n{body}".encode())},
                    data={"effective_date": eff or D(0), "origin_url": ORIGIN, "retrieved_at": RETRIEVED})
    v = r.json()["data"]["version_id"]
    if publish:
        assert client.post(f"{P}/corpus/versions/{v}/publish", headers=H["analyst"]).status_code == 200
    return v


def _pvs(client, H, v):
    return client.get(f"{P}/corpus/versions/{v}/provisions", headers=H["analyst"]).json()["data"]


def _status(client, H, d):
    return client.get(f"{P}/corpus/documents/{d}", headers=H["analyst"]).json()["data"]["status"]


def _relation(client, H, src, dst, kind, pv):
    r = client.post(f"{P}/corpus/relationships", headers=H["analyst"], json={"source_document_id": src, "target_document_id": dst,
                    "relation_type": kind, "citing_provision_version_id": pv}).json()["data"]["id"]
    return r, client.post(f"{P}/corpus/relationships/{r}/confirm", headers=H["manager"]).json()["data"]


def _ob(client, H, ob_id):
    return next(o for o in client.get(f"{C}/obligations", headers=H["officer"]).json()["data"] if o["id"] == ob_id)


def _control(client, H, title=None, **kw):
    return client.post(f"{C}/controls", headers=H["officer"], json={"title": title or f"Kontrol {uuid.uuid4().hex[:6]}",
                       "owner_id": uid(client, H["officer"], "owner"), **kw}).json()["data"]["id"]


def _accepted_evidence(client, H, ctl):
    e = client.post(f"{C}/controls/{ctl}/evidence", headers=H["owner"], files={"file": ("b.txt", uuid.uuid4().hex.encode())}).json()["data"]["id"]
    assert client.post(f"{C}/evidence/{e}/review", headers=H["officer"], json={"outcome": "ACCEPTED", "rationale": "ok"}).status_code == 200
    return e


def _assess(client, H, ctl, op="EFFECTIVE"):
    return client.post(f"{C}/controls/{ctl}/assessments", headers=H["officer"], json={
        "design_result": "EFFECTIVE", "operating_result": op, "design_rationale": "a", "operating_rationale": "b"}).json()["data"]


# ------------------------------------------------------------------ fungsi murni
def test_units_and_bagian_are_parsed():
    units = {u.path: u.text for u in parse_units("(1) Bank wajib:\na. menyusun kebijakan;\nb. melapor:\n1. bulanan; dan\n2. tahunan.\n(2) Laporan pada ayat\n(1) disampaikan.")}
    assert list(units) == ["ayat (1)", "ayat (1)/huruf a", "ayat (1)/huruf b", "ayat (1)/huruf b/angka 1", "ayat (1)/huruf b/angka 2", "ayat (2)"]
    assert units["ayat (2)"].endswith("ayat (1) disampaikan.")  # rujukan terpotong baris bukan ayat baru
    segs = segment_text("BAB II\nPENGURUS\nBagian Kesatu\nUmum\nPasal 2\nBank wajib memiliki direksi.\nBagian Kedua\nRapat\nPasal 3\nDireksi wajib rapat.\nBAB III\nLAIN\nPasal 4\nKetentuan lain berlaku.")
    assert [s.hierarchical_path for s in segs] == ["BAB II/Bagian Kesatu/Pasal 2", "BAB II/Bagian Kedua/Pasal 3", "BAB III/Pasal 4"]


def test_amendment_instructions_are_parsed():
    ins = parse_instructions("""Beberapa ketentuan diubah sebagai berikut:
1. Ketentuan Pasal 5 diubah sehingga berbunyi sebagai berikut:
Pasal 5
(1) Bank wajib melapor.
2. Di antara Pasal 5 dan Pasal 6 disisipkan 1 (satu) pasal, yakni Pasal 5A yang berbunyi sebagai berikut:
Pasal 5A
Bank wajib menguji.
3. Pasal 9 dihapus.
4. Penjelasan umum diperbaiki.""")
    assert [(i.action, i.target) for i in ins] == [("MODIFY", "Pasal 5"), ("INSERT", "Pasal 5A"), ("DELETE", "Pasal 9"), ("UNPARSED", None)]


@pytest.mark.parametrize("expr,freq,kind,extra", [
    ("paling lambat 30 April 2027", None, "ABSOLUTE_DATE", ("deadline_date", date(2027, 4, 30))),
    ("paling lambat 24 (dua puluh empat) jam setelah insiden TI diketahui", "EVENT_DRIVEN", "RELATIVE_TO_EVENT", ("trigger_condition", "insiden TI diketahui")),
    ("paling lambat 10 hari kerja setelah akhir bulan", "MONTHLY", "PERIODIC", ("response_window", "10 hari kerja")),
    ("paling singkat 5 (lima) tahun", None, "NONE", ("deadline_date", None)),
    ("sesuai jadwal yang ditetapkan", None, None, ("unparsed", True))])
def test_deadline_parsing_never_guesses(expr, freq, kind, extra):
    r = parse_deadline(expr, freq, expr)
    assert r["deadline_type"] == kind and r[extra[0]] == extra[1]


def test_occurrences_follow_frequency():
    q = Obligation(frequency="QUARTERLY", deadline_type="PERIODIC", deadline_expression="paling lambat 15 hari setelah akhir triwulan")
    got = [d for d, _, _ in compute(q, date(2026, 1, 1), date(2026, 12, 31))]
    assert got == [date(2026, 1, 15), date(2026, 4, 15), date(2026, 7, 15), date(2026, 10, 15)]
    event = Obligation(frequency="EVENT_DRIVEN", deadline_type="RELATIVE_TO_EVENT", deadline_expression="24 jam setelah insiden")
    assert compute(event, date(2026, 1, 1), date(2026, 12, 31)) == []  # AOR-16: tidak ada tanggal karangan
    assert normalise_frequency("TAHUNAN") == "ANNUAL" and normalise_frequency("PERIODIC", "setiap triwulan") == "QUARTERLY"


# ------------------------------------------------------------------ peraturan
def test_publish_requires_legal_dates_and_instrument_vocabulary(raw_client, H):
    base = {"canonical_number": f"POJK T/{uuid.uuid4().hex[:6]}/2026", "title_id": "Tanpa tanggal"}
    d = raw_client.post(f"{P}/corpus/documents", headers=H["analyst"], json=base).json()["data"]["id"]
    v = _version(raw_client, H, d, "Pasal 1\nBank wajib melapor setiap bulan.", publish=False)
    r = raw_client.post(f"{P}/corpus/versions/{v}/publish", headers=H["analyst"])
    assert r.status_code == 422 and r.json()["error_code"] == "PUBLICATION_METADATA_REQUIRED"
    raw_client.patch(f"{P}/corpus/documents/{d}", headers=H["analyst"], json={"enacted_date": "2026-01-02", "promulgated_date": "2026-01-03"})
    assert raw_client.post(f"{P}/corpus/versions/{v}/publish", headers=H["analyst"]).status_code == 200
    assert raw_client.post(f"{P}/corpus/documents", headers=H["analyst"], json={**base, "instrument_type": "REGULASI"}).status_code == 422
    r = raw_client.post(f"{P}/corpus/documents", headers=H["analyst"], json={"canonical_number": "13 TAHUN 2026", "title_id": "x", "instrument_type": "PERMEN"})
    assert r.json()["error_code"] == "NUMBER_NEEDS_ISSUER"


def test_revoked_stays_revoked_and_flags_downstream(client, H):
    ob = make_active_obligation(client)
    target = client.get(f"{C}/trace/obligations/{ob}", headers=H["officer"]).json()["data"]["citation"]["document"]["id"]
    src, sv, _ = _doc(client, H, "Pasal 1\nPeraturan lama dicabut dan dinyatakan tidak berlaku.")
    rel, _ = _relation(client, H, src, target, "REVOKES", _pvs(client, H, sv)[0]["provision_version_id"])
    assert _status(client, H, target) == "REVOKED"
    assert _ob(client, H, ob)["state"] == "REVIEW_REQUIRED"  # event DOCUMENT_STATUS_CHANGED
    _version(client, H, target, "Pasal 1\nBank wajib menyampaikan laporan tahunan kepada regulator.")
    assert _status(client, H, target) == "REVOKED"  # versi baru tidak menghidupkan dokumen yang dicabut
    assert client.post(f"{P}/corpus/relationships/{rel}/retract", headers=H["analyst"], json={"reason": "Salah baca"}).json()["data"]["state"] == "RETRACTION_REQUESTED"
    assert client.post(f"{P}/corpus/relationships/{rel}/retract-decision", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["target_status"] == "IN_FORCE"


def test_amending_regulation_produces_changes_and_propagates(client, H):
    base, bv, _ = _doc(client, H, "Pasal 1\nBank wajib menyampaikan laporan insiden paling lambat 24 jam setelah insiden diketahui.\nPasal 2\nBank wajib menguji sistem setiap tahun.")
    pvs = _pvs(client, H, bv)
    approve_applicability(client, bv, [pvs[0]["provision_version_id"]])
    ob = client.post(f"{C}/obligations/extract", headers=H["officer"], json={"provision_version_id": pvs[0]["provision_version_id"]}).json()["data"]["obligation_ids"][0]
    client.post(f"{C}/obligations/{ob}/validate", headers=H["officer"], json={"owner_id": uid(client, H["officer"], "owner"), "low_confidence_reviewed": True})
    assert client.post(f"{C}/obligations/{ob}/decision", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["state"] == "ACTIVE"
    am, av, _ = _doc(client, H, """Pasal I
Beberapa ketentuan diubah sebagai berikut:
1. Ketentuan Pasal 1 diubah sehingga berbunyi sebagai berikut:
Pasal 1
Bank wajib menyampaikan laporan insiden paling lambat 12 jam setelah insiden diketahui.
2. Di antara Pasal 1 dan Pasal 2 disisipkan 1 (satu) pasal, yakni Pasal 1A sehingga berbunyi sebagai berikut:
Pasal 1A
Bank wajib menunjuk petugas pelaporan.
3. Pasal 2 dihapus.
Pasal II
Peraturan ini mulai berlaku pada tanggal diundangkan.""")
    apv = _pvs(client, H, av)
    assert {p["namespace"] for p in apv} == {"AMENDING"}
    _, conf = _relation(client, H, am, base, "AMENDS", apv[0]["provision_version_id"])
    cs = client.get(f"{P}/corpus/changesets/{conf['change_set_id']}", headers=H["analyst"]).json()["data"]
    got = {(c["change_type"], c["instruction"]["target_label"]) for c in cs["changes"]}
    assert got == {("TEXT_MODIFIED", "Pasal 1"), ("PROVISION_ADDED", "Pasal 1A"), ("PROVISION_DELETED", "Pasal 2")}
    ch = next(c for c in cs["changes"] if c["change_type"] == "TEXT_MODIFIED")
    client.post(f"{P}/corpus/changes/{ch['id']}/validate", headers=H["analyst"], json={"material": True, "semantic_type": "DEADLINE_CHANGED", "reason": "24 → 12 jam"})
    imp = client.post(f"{P}/corpus/changes/{ch['id']}/confirm-materiality", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["impact"]
    assert ob in imp["obligations"] and _ob(client, H, ob)["state"] == "REVIEW_REQUIRED"
    assert client.post(f"{P}/corpus/changes/{ch['id']}/acknowledge-impact", headers=H["officer"], json={"note": "SOP akan diubah"}).status_code == 200


def test_no_crawler_and_fetch_is_restricted(client, H):
    assert client.post(f"{P}/corpus/crawl", headers=H["analyst"]).status_code == 404
    d, _, _ = _doc(client, H, "Pasal 1\nBank wajib patuh pada ketentuan ini.")
    r = client.post(f"{P}/corpus/documents/{d}/fetch", headers=H["analyst"], json={"url": "https://contoh-lain.example/a.pdf", "effective_date": D(0)})
    assert r.status_code == 422 and r.json()["error_code"] == "URL_NOT_ALLOWED"
    c = client.post(f"{P}/corpus/curated-urls", headers=H["analyst"], json={"document_id": d, "url": f"https://www.ojk.go.id/{uuid.uuid4().hex}.pdf"}).json()["data"]
    assert client.post(f"{P}/corpus/curated-urls/{c['id']}/decision", headers=H["analyst"], json={"outcome": "APPROVED"}).status_code == 403
    assert client.post(f"{P}/corpus/curated-urls/{c['id']}/decision", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["state"] == "ACTIVE"


def test_fetch_blocks_private_address_and_suspends_source_after_three_failures(client, H, db, monkeypatch):
    from app.corpus import fetcher
    from app.shared.errors import AppError
    monkeypatch.setattr(fetcher.socket, "getaddrinfo", lambda *a, **k: [(2, 1, 6, "", ("169.254.169.254", 0))])
    with pytest.raises(AppError) as e:
        fetcher.assert_public_host("https://www.ojk.go.id/x.pdf")
    assert e.value.code == "URL_NOT_ALLOWED"
    d, _, _ = _doc(client, H, "Pasal 1\nBank wajib patuh pada ketentuan ini.")

    def fail(*a):
        raise AppError(502, "FETCH_FAILED", "situs mati")
    monkeypatch.setattr(fetcher, "fetch", fail)
    url = f"{P}/corpus/documents/{d}/fetch"
    try:
        codes = [client.post(url, headers=H["analyst"], json={"url": "https://www.ojk.go.id/x.pdf", "effective_date": D(0)}).json()["error_code"] for _ in range(4)]
        assert codes == ["FETCH_FAILED"] * 3 + ["SOURCE_NOT_ACTIVE"]
    finally:  # kembalikan sumber agar tes lain tetap jalan
        db.execute(text("UPDATE corpus.regulatory_source SET status = 'ACTIVE', consecutive_failures = 0 WHERE status = 'SUSPENDED'"))
        db.commit()


# ------------------------------------------------------------------ kewajiban
def _draft(client, H, body="Pasal 1\nBank wajib menyampaikan laporan bulanan kepada Otoritas Jasa Keuangan paling lambat tanggal 15 bulan berikutnya.", eff=None):
    _, v, _ = _doc(client, H, body, eff=eff)
    pv = _pvs(client, H, v)[0]["provision_version_id"]
    approve_applicability(client, v, [pv])
    return client.post(f"{C}/obligations/extract", headers=H["officer"], json={"provision_version_id": pv}).json()["data"]["obligation_ids"][0]


def test_incomplete_obligation_is_rejected_naming_fields(raw_client, client, H):
    ob, owner = _draft(client, H), uid(client, H["officer"], "owner")
    o = _ob(client, H, ob)
    assert o["regulated_entity"] == "Bank" and o["frequency"] == "MONTHLY" and o["reporting_recipient"] == "Otoritas Jasa Keuangan"
    assert o["materiality"] is None and o["ai_original_snapshot"]  # materialitas tidak diisi AI
    r = raw_client.post(f"{C}/obligations/{ob}/validate", headers=H["officer"], json={"owner_id": owner, "low_confidence_reviewed": True})
    assert r.status_code == 422 and set(r.json()["offending"]["fields"]) == {"condition_text", "required_evidence", "materiality"}
    full = {"owner_id": owner, "low_confidence_reviewed": True, "condition_text": "ALWAYS", "required_evidence": "Tanda terima", "materiality": "LOW"}
    assert raw_client.post(f"{C}/obligations/{ob}/validate", headers=H["officer"], json=full).json()["data"]["state"] == "PENDING_APPROVAL"
    assert client.post(f"{C}/obligations/{ob}/decision", headers=H["manager"], json={"outcome": "REJECTED"}).json()["error_code"] == "REASON_REQUIRED"
    assert client.post(f"{C}/obligations/{ob}/decision", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["state"] == "ACTIVE"
    occ = client.get(f"{C}/obligations/{ob}/occurrences", headers=H["officer"]).json()["data"]
    assert len(occ) >= 11 and all(x["due_date"].endswith("-15") for x in occ)
    # kesenjangan tanpa kontrol: tingkat temuan mengikuti materialitas (BR-RCM-003-3)
    g = client.post(f"{C}/obligations/{ob}/uncontrolled-gap", headers=H["officer"], json={"rationale": "Belum ada kontrol", "owner_id": owner, "target_date": D(20)})
    assert g.json()["data"]["severity"] == "LOW"


def test_future_regulation_creates_pending_effective(client, H, db):
    ob = _draft(client, H, eff=D(200))
    client.post(f"{C}/obligations/{ob}/validate", headers=H["officer"], json={"owner_id": uid(client, H["officer"], "owner"), "low_confidence_reviewed": True})
    assert client.post(f"{C}/obligations/{ob}/decision", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["state"] == "PENDING_EFFECTIVE"
    db.execute(text("UPDATE compliance.obligation SET effective_date = current_date WHERE id = :i"), {"i": ob})
    db.commit()
    scheduled.run_daily(db)
    assert _ob(client, H, ob)["state"] == "ACTIVE"


def test_ownership_history_acknowledgement_and_approval(client, H):
    ob = make_active_obligation(client)
    pend = client.get(f"{C}/ownership/pending", headers=H["owner"]).json()["data"]["to_acknowledge"]
    mine = next(x for x in pend if x["object_id"] == ob)
    assert client.post(f"{C}/ownership/{mine['id']}/acknowledge", headers=H["officer"], json={"outcome": "ACKNOWLEDGED"}).status_code == 403
    assert client.post(f"{C}/ownership/{mine['id']}/acknowledge", headers=H["owner"], json={"outcome": "ACKNOWLEDGED"}).status_code == 200
    assert client.post(f"{C}/ownership/{mine['id']}/approve", headers=H["manager"]).status_code == 200
    r = client.post(f"{C}/obligations/{ob}/owner", headers=H["officer"], json={"owner_id": uid(client, H["officer"], "officer"), "reason": "Mutasi"})
    assert r.status_code == 200
    hist = client.get(f"{C}/ownership?object_type=obligation&object_id={ob}", headers=H["officer"]).json()["data"]
    assert [h["owner"] for h in hist] == ["officer", "owner"] and hist[1]["effective_to"] and not hist[0]["effective_to"]
    today = client.get(f"{C}/ownership?object_type=obligation&object_id={ob}&on_date={D(0)}", headers=H["officer"]).json()["data"]
    assert [h["owner"] for h in today] == ["officer"]


# ------------------------------------------------------------------ risiko, kontrol, asesmen
def test_risk_rating_is_derived_and_risk_cannot_be_deleted(raw_client, client, H):
    ob, owner = make_active_obligation(client), uid(client, H["officer"], "owner")
    body = {"obligation_id": ob, "title": f"Risiko {uuid.uuid4().hex[:5]}", "likelihood": "HIGH", "impact": "HIGH", "category": "TECHNOLOGY", "owner_id": owner}
    r = raw_client.post(f"{C}/risks", headers=H["officer"], json=body).json()["data"]
    assert r["severity"] == "CRITICAL"
    assert raw_client.post(f"{C}/risks", headers=H["officer"], json=body).json()["error_code"] == "DUPLICATE_RISK"
    assert raw_client.post(f"{C}/risks", headers=H["officer"], json={k: v for k, v in body.items() if k != "owner_id"}).status_code == 422
    assert client.delete(f"{C}/risks/{r['id']}", headers=H["officer"]).json()["error_code"] == "RISK_IN_USE"
    assert client.post(f"{C}/risks/{r['id']}/retire", headers=H["officer"], json={"reason": "Tidak relevan"}).json()["data"]["state"] == "RETIRED"


def test_control_lifecycle_and_mapping_coverage(raw_client, client, H):
    ob, owner = make_active_obligation(client), uid(client, H["officer"], "owner")
    c = raw_client.post(f"{C}/controls", headers=H["officer"], json={"title": "Tanpa bukti", "owner_id": owner}).json()["data"]["id"]
    get = lambda: client.get(f"{C}/controls/{c}", headers=H["officer"]).json()["data"]  # noqa: E731
    assert get()["lifecycle_state"] == "DRAFT"
    client.patch(f"{C}/controls/{c}", headers=H["officer"], json={"expected_evidence_type": "Log", "control_type": "DETECTIVE"})
    assert get()["lifecycle_state"] == "ACTIVE"
    assert client.post(f"{C}/obligations/{ob}/controls/{c}", headers=H["officer"], json={"coverage": "PARTIAL"}).json()["error_code"] == "GAP_DESCRIPTION_REQUIRED"
    assert client.post(f"{C}/obligations/{ob}/controls/{c}", headers=H["officer"], json={"coverage": "PARTIAL", "gap_description": "Cabang belum tercakup"}).status_code == 200
    r = client.post(f"{C}/controls/{c}/retire", headers=H["officer"], json={"reason": "Diganti"}).json()["data"]
    assert r["affected_obligations"] == [ob] and get()["mappings"][0]["state"] == "REVIEW_REQUIRED"


def test_campaign_full_cycle_is_immutable_after_signoff(client, H, db):
    ob, c1 = make_active_obligation(client), _control(client, H)
    client.post(f"{C}/obligations/{ob}/controls/{c1}", headers=H["officer"])
    unowned = client.post(f"{C}/controls", headers=H["officer"], json={"title": "Yatim"}).json()["data"]["id"]
    mk = lambda ids: client.post(f"{C}/campaigns", headers=H["officer"], json={"name": "Uji", "period_start": D(-30), "period_end": D(30), "scope": {"control_ids": ids}}).json()["data"]  # noqa: E731
    bad = client.post(f"{C}/campaigns/{mk([c1, unowned])['id']}/start", headers=H["officer"])
    assert bad.status_code == 409 and "Yatim" in bad.json()["message"]
    camp = mk([c1])
    assert camp["basis_versions"][ob]["version_number"] == 1
    cid = camp["id"]
    assert client.post(f"{C}/campaigns/{cid}/start", headers=H["officer"]).json()["data"]["state"] == "IN_PROGRESS"
    blocked = client.post(f"{C}/campaigns/{cid}/submit", headers=H["officer"])
    assert blocked.json()["error_code"] == "CONTROLS_NOT_CONCLUDED"
    _accepted_evidence(client, H, c1)
    a = _assess(client, H, c1)
    assert client.post(f"{C}/campaigns/{cid}/submit", headers=H["officer"]).json()["data"]["summary"]["results"] == {"EFFECTIVE": 1}
    assert client.post(f"{C}/campaigns/{cid}/signoff", headers=H["officer"], json={"outcome": "APPROVED"}).status_code == 403
    assert client.post(f"{C}/campaigns/{cid}/signoff", headers=H["manager"], json={"outcome": "APPROVED"}).json()["data"]["state"] == "SIGNED_OFF"
    for sql in ("UPDATE compliance.assessment SET operating_result = 'INEFFECTIVE' WHERE id = :i", "DELETE FROM compliance.assessment WHERE id = :i"):
        with pytest.raises(DBAPIError) as e:
            db.execute(text(sql), {"i": a["id"]})
        db.rollback()
        assert "ASSESSMENT_IMMUTABLE" in str(e.value)
    with pytest.raises(DBAPIError):
        db.execute(text("UPDATE compliance.assessment_campaign SET name = 'x' WHERE id = :i"), {"i": cid})
    db.rollback()
    assert client.post(f"{C}/campaigns/{cid}/reopen", headers=H["officer"], json={"reason": "Informasi baru"}).json()["data"]["cycle"] == 2


def test_weak_unmapped_control_still_raises_finding(client, H):
    c = _control(client, H)
    _accepted_evidence(client, H, c)
    f = client.get(f"{C}/findings/{_assess(client, H, c, 'INEFFECTIVE')['finding_id']}", headers=H["officer"]).json()["data"]
    assert f["obligation"] is None and f["control"]["id"] == c
    assert client.post(f"{C}/findings", headers=H["officer"], json={"title": "x", "description": "x", "owner_id": uid(client, H["officer"], "owner")}).json()["error_code"] == "LINK_REQUIRED"


# ------------------------------------------------------------------ bukti
def test_evidence_request_flow_unavailable_and_escalation(client, raw_client, H, db):
    ob, c = make_active_obligation(client), _control(client, H, "Kontrol permintaan")
    client.post(f"{C}/obligations/{ob}/controls/{c}", headers=H["officer"])
    body = {"control_id": c, "description": "Log Q3", "due_date": D(5), "period_start": D(-90), "period_end": D(-1)}
    rid = client.post(f"{C}/evidence-requests", headers=H["officer"], json=body).json()["data"]["id"]
    assert client.post(f"{C}/evidence-requests", headers=H["officer"], json=body).json()["error_code"] == "DUPLICATE_REQUEST"
    note = client.get(f"{P}/notifications", headers=H["owner"]).json()["data"]
    n = next(x for x in note["items"] if x["kind"] == "EVIDENCE_REQUESTED" and "Kontrol permintaan" in x["title"])
    assert "Pasal 1" in n["body"] and note["unread"] > 0  # notifikasi memuat dasar regulasinya
    r = raw_client.post(f"{C}/controls/{c}/evidence", headers=H["owner"], files={"file": ("a.txt", b"x")})
    assert r.json()["error_code"] == "SYNTHETIC_ACK_REQUIRED"
    state = lambda i: next(x for x in client.get(f"{C}/evidence-requests", headers=H["owner"]).json()["data"] if x["id"] == i)  # noqa: E731
    e = client.post(f"{C}/controls/{c}/evidence", headers=H["owner"], files={"file": ("a.txt", b"isi")}, data={"request_id": rid, "valid_until": D(1)}).json()["data"]["id"]
    assert state(rid)["state"] == "SUBMITTED"
    client.post(f"{C}/evidence/{e}/review", headers=H["officer"], json={"outcome": "ACCEPTED", "rationale": "ok"})
    assert state(rid)["state"] == "FULFILLED"
    r2 = client.post(f"{C}/evidence-requests", headers=H["officer"], json={**body, "period_start": D(-10)}).json()["data"]["id"]
    db.execute(text("UPDATE compliance.evidence_request SET due_date = current_date - 1 WHERE id = :i"), {"i": r2})
    db.execute(text("UPDATE compliance.evidence SET valid_until = current_date - 1 WHERE id = :i"), {"i": e})
    db.commit()
    out = scheduled.run_daily(db)
    assert out["evidence_requests_escalated"] >= 1 and out["evidence_expired"] >= 1
    assert any(x["kind"] == "EVIDENCE_REQUEST_ESCALATED" for x in client.get(f"{P}/notifications?limit=200", headers=H["manager"]).json()["data"]["items"])
    un = client.post(f"{C}/evidence-requests/{r2}/unavailable", headers=H["owner"], json={"reason": "Sistem lama sudah dimatikan"}).json()["data"]
    assert client.get(f"{C}/findings/{un['finding_id']}", headers=H["officer"]).json()["data"]["source_type"] == "EVIDENCE_GAP"


def test_malware_signature_is_found_anywhere_in_file(client, H):
    c = _control(client, H)
    r = client.post(f"{C}/controls/{c}/evidence", headers=H["owner"], files={"file": ("b.bin", b"A" * 9000 + b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE")})
    assert r.status_code == 422 and r.json()["error_code"] == "SCAN_FAILED"


# ------------------------------------------------------------------ laporan & dasbor
def test_withdrawn_report_visible_with_versions_and_exports(client, H):
    make_active_obligation(client)
    rep = client.post(f"{C}/reports", headers=H["officer"], json={"title": "Uji ekspor"}).json()["data"]
    ref = rep["referenced_object_versions"]
    assert ref["obligations"][0]["version"] >= 1 and ref["provision_versions"][0]["version"] >= 1 and ref["organisation_profile"]["version"] >= 1
    assert rep["traceability_check"]["obligations_checked"] == len(rep["obligation_inventory"])
    client.post(f"{C}/reports/{rep['id']}/submit", headers=H["officer"])
    client.post(f"{C}/reports/{rep['id']}/decision", headers=H["manager"], json={"outcome": "APPROVED"})
    client.post(f"{C}/reports/{rep['id']}/withdraw", headers=H["manager"], json={"reason": "Angka salah"})
    got = client.get(f"{C}/reports/{rep['id']}", headers=H["executive"])
    assert got.status_code == 200 and got.json()["data"]["withdrawn_reason"] == "Angka salah"
    for fmt, magic in (("pdf", b"%PDF"), ("docx", b"PK"), ("csv", b"\xef\xbb\xbf")):
        r = client.get(f"{C}/reports/{rep['id']}/export?format={fmt}&lang=en", headers=H["executive"])
        assert r.status_code == 200 and r.content.startswith(magic), fmt
    import pymupdf
    pdf = client.get(f"{C}/reports/{rep['id']}/export?format=pdf&lang=en", headers=H["executive"]).content
    txt = " ".join("".join(p.get_text() for p in pymupdf.open(stream=io.BytesIO(pdf), filetype="pdf")).split())
    assert "THIS REPORT HAS BEEN WITHDRAWN" in txt and "not legal advice" in txt


def test_scoped_report_only_supersedes_same_scope(client, H):
    ob = make_active_obligation(client)
    doc = client.get(f"{C}/trace/obligations/{ob}", headers=H["officer"]).json()["data"]["citation"]["document"]["id"]

    def issue(docs):
        r = client.post(f"{C}/reports", headers=H["officer"], json={"title": "S", "document_ids": docs}).json()["data"]
        client.post(f"{C}/reports/{r['id']}/submit", headers=H["officer"])
        assert client.post(f"{C}/reports/{r['id']}/decision", headers=H["manager"], json={"outcome": "APPROVED"}).status_code == 200
        return r
    full, part = issue([]), issue([doc])
    assert [i["obligation_id"] for i in part["obligation_inventory"]] == [ob] and part["metrics"]["active_obligations"] == 1
    st = {r["id"]: r["state"] for r in client.get(f"{C}/reports", headers=H["officer"]).json()["data"]}
    assert st[full["id"]] == "ISSUED" and st[part["id"]] == "ISSUED"


def test_owner_dashboard_is_scoped(client, H, db):
    make_active_obligation(client)
    db.execute(text("""UPDATE compliance.obligation SET owner_id = (SELECT id FROM platform.app_user WHERE username='officer')
        WHERE id = (SELECT id FROM compliance.obligation WHERE state='ACTIVE' LIMIT 1)"""))
    db.commit()
    mine, org = (client.get(f"{C}/dashboard", headers=H[r]).json()["data"] for r in ("owner", "manager"))
    owned = db.scalar(text("SELECT count(*) FROM compliance.obligation o JOIN platform.app_user u ON u.id=o.owner_id WHERE o.state='ACTIVE' AND u.username='owner'"))
    assert mine["scope"] == "OWN" and mine["active_obligations"] == owned < org["active_obligations"]


# ------------------------------------------------------------------ copilot, tata kelola, sesi
def test_copilot_promotion_and_admin_denied(client, H):
    word = f"kliring{uuid.uuid4().hex[:6]}"
    _, v, _ = _doc(client, H, f"Pasal 1\nBank wajib menyampaikan rekapitulasi {word} setiap bulan kepada Bank Indonesia.")
    pv = _pvs(client, H, v)[0]["provision_version_id"]
    approve_applicability(client, v, [pv])
    assert client.post(f"{P}/copilot/query", headers=H["admin"], json={"question": word}).status_code == 403
    a = client.post(f"{P}/copilot/query", headers=H["officer"], json={"question": f"rekapitulasi {word}"}).json()["data"]
    assert a["citations"][0]["document_status"] == "IN_FORCE"
    r = client.post(f"{P}/copilot/interactions/{a['interaction_id']}/promote", headers=H["officer"], json={"target_type": "OBLIGATION"}).json()["data"]
    o = _ob(client, H, r["target_id"])
    assert o["state"] == "AI_DRAFT" and o["derived_from_ai"] and "materiality" in r["missing_fields"]


def test_template_version_logged_matches_file(client, H, db):
    from app.ai import gateway
    _draft(client, H)
    v = db.scalar(text("SELECT template_version FROM platform.ai_call_log WHERE template_name='obligation_extractor' ORDER BY created_at DESC LIMIT 1"))
    assert v == gateway.OBLIGATION_TEMPLATE_VERSION and (gateway.TEMPLATE_DIR / f"obligation_{v}.txt").exists()


def test_session_refresh_rotation_reuse_and_logout(client):
    d = client.post(f"{P}/auth/login", json={"username": "executive", "password": "executive123"}).json()["data"]
    assert d["expires_in"] == settings.ACCESS_TOKEN_EXPIRE_MINUTES * 60
    n = client.post(f"{P}/auth/refresh", json={"refresh_token": d["refresh_token"]}).json()["data"]
    assert n["refresh_token"] != d["refresh_token"]
    assert client.post(f"{P}/auth/refresh", json={"refresh_token": d["refresh_token"]}).status_code == 401  # pemakaian ulang
    assert client.get(f"{P}/auth/me", headers={"Authorization": f"Bearer {n['access_token']}"}).status_code == 401  # sesi ikut dicabut
    h = login(client, "executive")
    assert client.post(f"{P}/auth/logout", headers=h).status_code == 200
    assert client.get(f"{P}/auth/me", headers=h).json()["error_code"] == "SESSION_REVOKED"


def test_audit_records_context_reason_and_sod_attempts(client, H, db):
    ob = _draft(client, H)
    h = {**H["officer"], "User-Agent": "uji-frd"}
    client.post(f"{C}/obligations/{ob}/validate", headers=h, json={"owner_id": uid(client, h, "owner"), "low_confidence_reviewed": True})
    client.post(f"{C}/obligations/{ob}/decision", headers=H["manager"], json={"outcome": "REJECTED", "reason": "Perbaiki kondisi"})
    rows = client.get(f"{P}/audit?object_id={ob}", headers=H["auditor"]).json()["data"]
    by = {r["action"]: r for r in rows}
    assert by["OBLIGATION_REJECTED"]["reason"] == "Perbaiki kondisi" and by["OBLIGATION_VALIDATED"]["session_id"] and by["OBLIGATION_VALIDATED"]["user_agent"] == "uji-frd"
    assert not db.scalar(text("SELECT count(*) FROM platform.audit_event WHERE actor_type='SYSTEM' AND triggering_event_id IS NULL"))


def test_agent_never_decides_and_is_system_actor(client, H, db):
    from app.agent import pipeline
    from app.platform.governance import audit
    names = {n for n, _ in pipeline.STAGES}
    assert not names & {"ingest", "publish", "applicability", "risk_control", "assessment", "findings"}
    a = pipeline.agent_user(db)
    assert a.roles == [] and not a.is_active
    audit(db, a.id, "UJI_AGEN", "test", None)
    db.flush()
    assert db.scalar(text("SELECT actor_type FROM platform.audit_event WHERE action='UJI_AGEN' ORDER BY id DESC LIMIT 1")) == "SYSTEM"
    db.commit()
    assert client.post(f"{P}/agent/batch/approve_obligation", headers=H["manager"], json={"ids": []}).status_code == 404
    from app.worker import celery_app
    assert not [k for k in celery_app.conf.beat_schedule if "crawl" in k] and not settings.AGENT_ALLOW_INTERNAL_DATA


def test_blocked_sod_is_reassigned_not_overridden(client, H, db):
    """Tanpa penyetuju yang memenuhi syarat objek diblokir; Administrator hanya dapat mengalihkan, tidak meloloskan."""
    db.execute(text("UPDATE platform.app_user SET is_active = false WHERE username = 'manager'"))
    db.commit()
    try:
        ob = _draft_with_manager_off(client, H, db)
        assert client.get(f"{P}/admin/sod-blocks", headers=H["admin"]).json()["data"][0]["object_id"] == ob
    finally:
        db.execute(text("UPDATE platform.app_user SET is_active = true WHERE username = 'manager'"))
        db.commit()
    m = login(client, "manager")
    assert client.post(f"{C}/obligations/{ob}/decision", headers=m, json={"outcome": "APPROVED"}).json()["error_code"] == "BLOCKED_SOD"
    b = client.get(f"{P}/admin/sod-blocks", headers=H["admin"]).json()["data"][0]
    url = f"{P}/admin/sod-blocks/{b['id']}/reassign"
    assert client.post(url, headers=H["admin"], json={"checker_id": uid(client, H["admin"], "officer"), "justification": "x"}).json()["error_code"] == "CHECKER_NOT_ELIGIBLE"
    assert client.post(url, headers=H["admin"], json={"checker_id": uid(client, H["admin"], "manager"), "justification": "Manajer kembali bertugas"}).status_code == 200
    assert client.post(f"{C}/obligations/{ob}/decision", headers=m, json={"outcome": "APPROVED"}).json()["data"]["state"] == "ACTIVE"


def _draft_with_manager_off(client, H, db):
    """Draf manual pada keputusan keberlakuan yang sudah ada, lalu diajukan saat tidak ada Manajer aktif."""
    pv = db.scalar(text("""SELECT o.primary_citation_id::text FROM compliance.obligation o JOIN compliance.applicability_decision d ON d.id = o.applicability_decision_id
        JOIN corpus.provision_version p ON p.id = o.primary_citation_id JOIN corpus.document_version v ON v.id = p.document_version_id
        WHERE d.state = 'APPROVED' AND d.decision_value = 'APPLICABLE' AND v.state = 'PUBLISHED' LIMIT 1"""))
    ob = client.post(f"{C}/obligations/manual", headers=H["officer"], json={"provision_version_id": pv, "plain_language_summary": "Manual",
                                                                            "required_actions": ["Melapor"]}).json()["data"]["id"]
    r = client.post(f"{C}/obligations/{ob}/validate", headers=H["officer"], json={"owner_id": uid(client, H["officer"], "owner")})
    assert r.status_code == 200, r.text
    return ob


def test_applicability_criteria_drive_suggestion(client, H):
    _, v, _ = _doc(client, H, "Pasal 1\nPenyelenggara wajib melapor.", title="Judul tanpa kata kunci")
    s = lambda p=None: client.post(f"{C}/applicability/suggest", headers=H["officer"], json={"version_id": v, "profile_id": p}).json()["data"]  # noqa: E731
    assert s()["suggested_value"] == "REQUIRES_FURTHER_REVIEW"
    doc = client.get(f"{P}/corpus/documents", headers=H["analyst"]).json()["data"][0]["id"]
    c = client.post(f"{C}/applicability-criteria", headers=H["officer"], json={"name": "Hanya PJP", "field": "entity_type", "operator": "IN", "values": ["PJP"],
                                                                               "outcome": "APPLICABLE", "document_id": doc}).json()["data"]["id"]
    profiles = client.get(f"{C}/profiles", headers=H["officer"]).json()["data"]
    assert len(profiles) >= 2 and profiles[0]["is_default"]
    pjp = next(p for p in profiles if p["entity_type"] == "PJP")
    assert s(pjp["id"])["suggested_value"] == "APPLICABLE" and s()["suggested_value"] == "REQUIRES_FURTHER_REVIEW"
    client.post(f"{C}/applicability-criteria/{c}/toggle", headers=H["officer"])


def test_all_contract_events_are_registered():
    from app.platform import events
    assert set(events.HANDLERS) == set(events.EVENT_TYPES) and len(events.EVENT_TYPES) == 9


def test_second_officer_fixture_can_review(client):
    assert second_officer(client)["Authorization"].startswith("Bearer ") and datetime.now(timezone.utc)


def test_agent_stages_only_create_labelled_drafts(client, H, db, monkeypatch):
    """Dengan LLM tiruan: ringkasan perubahan tersimpan sebagai usulan, angka karangan ditolak, data internal tidak dikirim."""
    import json

    from app.agent import pipeline
    from app.ai import llm
    d, _, _ = _doc(client, H, "Pasal 1\nBank wajib melapor dalam 10 hari.\nPasal 2\nBank wajib patuh.")
    _version(client, H, d, "Pasal 1\nBank wajib melapor dalam 5 hari.\nPasal 2\nBank wajib patuh.")
    prompts = []

    def fake(answer):
        def chat(prompt):
            prompts.append(prompt)
            return json.dumps(answer)
        return chat
    agent = pipeline.agent_user(db)
    db.execute(text("UPDATE corpus.change SET ai_summary = 'x' WHERE ai_summary IS NULL AND id NOT IN (SELECT c.id FROM corpus.change c "
                    "JOIN corpus.provision_version p ON p.id = c.new_pv_id JOIN corpus.document_version v ON v.id = p.document_version_id WHERE v.document_id = :d)"), {"d": d})
    monkeypatch.setattr(llm, "_chat", fake({"summary": "Tenggat menjadi 3 hari", "impact_hint": "SOP", "confidence": 0.9}))
    assert pipeline.stage_changes(db, agent, 5) == {"rejected_by_guard": 1}
    monkeypatch.setattr(llm, "_chat", fake({"summary": "Tenggat berubah dari 10 menjadi 5 hari", "impact_hint": "SOP pelaporan", "confidence": 0.9}))
    assert pipeline.stage_changes(db, agent, 5) == {"summarised": 1}
    db.commit()
    row = db.execute(text("SELECT c.ai_summary, c.review_state FROM corpus.change c JOIN corpus.provision_version p ON p.id = c.new_pv_id "
                          "JOIN corpus.document_version v ON v.id = p.document_version_id WHERE v.document_id = :d"), {"d": d}).one()
    assert row.ai_summary.startswith("Tenggat berubah") and row.review_state == "DETECTED"  # AI tidak memutuskan materialitas
    n = len(prompts)
    assert pipeline.stage_evidence(db, agent, 5) == {"skipped": "AGENT_ALLOW_INTERNAL_DATA=false"} and len(prompts) == n


def test_clamav_required_fails_closed(monkeypatch):
    from app.shared import filescan
    from app.shared.errors import AppError
    monkeypatch.setattr(settings, "CLAMAV_HOST", "127.0.0.1")
    monkeypatch.setattr(settings, "CLAMAV_PORT", 1)
    monkeypatch.setattr(settings, "CLAMAV_REQUIRED", True)
    with pytest.raises(AppError):
        filescan.scan_upload("a.txt", b"isi")
    monkeypatch.setattr(filescan, "clamav_scan", lambda data: "Eicar-Test")
    with pytest.raises(AppError) as e:
        filescan.scan_upload("a.txt", b"isi")
    assert e.value.code == "SCAN_FAILED"
    monkeypatch.setattr(filescan, "clamav_scan", lambda data: None)
    filescan.scan_upload("a.txt", b"isi")
