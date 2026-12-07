"""Gate G4: evaluasi AI berskor dengan ambang (TRD §13.5). Bagian copilot diuji di test_synthetic_data."""
from app.ai.evaluate import eval_changes, eval_extraction, eval_grounding_guardrail


def test_change_detection_recall_meets_sm04():
    r = eval_changes()
    assert r["recall"] >= 0.95 and r["spurious"] == 0


def test_grounding_guardrail_catches_all_injected_hallucinations():
    assert eval_grounding_guardrail()["catch_rate"] == 1.0


def test_extractor_v2_not_worse_than_v1_and_baseline_held():
    cur, v1 = eval_extraction(), eval_extraction("v1")
    assert cur["standard"]["schema_invalid"] == 0 and cur["standard"]["grounding_failed"] == 0
    assert cur["heldout"]["accuracy"] >= v1["heldout"]["accuracy"]
    assert cur["heldout"]["accuracy"] >= 0.8, "regresi pada set held-out"
    assert cur["standard"]["f1"] >= 0.9

def test_human_override_of_ai_draft_is_kept_and_audited(client, db):
    """Human-override test (Proposal RCIP: AI governance): ringkasan draf AI yang disunting Pejabat Kepatuhan menjadi
    nilai resmi, nilai asli AI dan suntingan tercatat di jejak audit, dan keluaran mentah AI tetap ada di ai_call_log."""
    import uuid
    from datetime import date

    from sqlalchemy import text

    from tests.conftest import ORIGIN, P, RETRIEVED, approve_applicability, login, uid
    analyst, officer = login(client, "analyst"), login(client, "officer")
    doc = client.post(f"{P}/corpus/documents", headers=analyst, json={
        "canonical_number": f"POJK OVR/{uuid.uuid4().hex[:6]}/Bank Umum", "title_id": "Uji human override"}).json()["data"]["id"]
    body = f"Dokumen uji {uuid.uuid4().hex}\nPasal 1\nBank wajib menyampaikan laporan bulanan kepada regulator paling lambat 10 (sepuluh) hari kerja."
    vid = client.post(f"{P}/corpus/documents/{doc}/versions", headers=analyst, files={"file": ("t.txt", body.encode())},
                      data={"effective_date": str(date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED}).json()["data"]["version_id"]
    client.post(f"{P}/corpus/versions/{vid}/publish", headers=analyst)
    pv = client.get(f"{P}/corpus/versions/{vid}/provisions", headers=analyst).json()["data"][0]["provision_version_id"]
    approve_applicability(client, vid, [pv])
    ob = client.post(f"{P}/compliance/obligations/extract", headers=officer,
                     json={"provision_version_id": pv}).json()["data"]["obligation_ids"][0]
    ai_summary = db.scalar(text("SELECT plain_language_summary FROM compliance.obligation WHERE id = :o"), {"o": ob})
    edited = "Laporan bulanan ke regulator paling lambat 10 hari kerja (disunting Pejabat)"
    r = client.post(f"{P}/compliance/obligations/{ob}/validate", headers=officer, json={
        "owner_id": uid(client, officer, "owner"), "plain_language_summary": edited, "low_confidence_reviewed": True})
    assert r.status_code == 200, r.text
    db.rollback()
    assert db.scalar(text("SELECT plain_language_summary FROM compliance.obligation WHERE id = :o"), {"o": ob}) == edited
    ev = db.execute(text("""SELECT before_state, after_state FROM platform.audit_event
                            WHERE object_id = :o AND action = 'OBLIGATION_VALIDATED'"""), {"o": ob}).one()
    assert ev.before_state["plain_language_summary"] == ai_summary
    assert ev.after_state["plain_language_summary"] == edited and ev.after_state["summary_edited_by_human"] is True
    raw = db.scalar(text("""SELECT l.raw_response FROM compliance.obligation o JOIN platform.ai_call_log l ON l.id = o.ai_call_id
                            WHERE o.id = :o"""), {"o": ob})
    assert raw  # keluaran mentah AI tetap tersimpan, tidak tertimpa suntingan manusia
