"""Menaikkan data sintetis ke target minimum slide 23. Jalankan SETELAH seed.generate, sekali saja."""
import hashlib
from datetime import date

from sqlalchemy import func, select, text

from app.compliance.deadlines import generate_for
from app.compliance.models import (ApplicabilityDecision, Control, Evidence, Finding, Obligation, ObligationControlMap,
                                   ObligationRiskMap, RemediationAction, Risk)
from app.corpus.models import Document, DocumentVersion, Provision, ProvisionVersion
from app.shared.database import SessionLocal
from app.shared.storage import put_object
from seed.enrichment import complete, fill_control, fill_risk, own
from seed.generate import Gen, get_or_create_source, SOURCES

MARK = "synthetic://scale"
SUBJECTS = ["kebijakan", "prosedur", "pemantauan", "pelaporan", "pelatihan", "dokumentasi",
            "pengujian", "pengendalian akses", "pengaduan", "penilaian risiko", "audit internal", "pencadangan data"]


def main() -> None:
    db = SessionLocal()
    if db.scalar(select(DocumentVersion.id).where(DocumentVersion.origin_url == MARK).limit(1)):
        return print("Sudah pernah dijalankan.")
    g = Gen(db, 7, date.today())
    db.execute(text("SET LOCAL rcip.seeding = 'on'"))
    g.users()
    dec = db.scalar(select(ApplicabilityDecision).where(ApplicabilityDecision.state == "APPROVED",
                                                        ApplicabilityDecision.decision_value == "APPLICABLE").limit(1))
    if dec is None:
        raise SystemExit("Jalankan dulu: python -m seed.generate")
    src = get_or_create_source(db, "OJK", "OJK", *SOURCES["OJK"])

    # 1) 20 dokumen x 12 pasal
    pvs = []
    for n in range(1, 21):
        doc = Document(id=g.uid(), source_id=src.id, canonical_number=f"S-SIM {n:02d}/2026", instrument_type="POJK",
                       issuer=SOURCES["OJK"][0], title_id=f"Simulasi Tata Kelola {n:02d}", status="IN_FORCE", is_synthetic=True,
                       enacted_date=g.d(-230), promulgated_date=g.d(-228))
        db.add(doc); db.flush()
        dv = DocumentVersion(id=g.uid(), document_id=doc.id, version_number=1, origin_url=MARK,
                             sha256=hashlib.sha256(f"scale{n}".encode()).hexdigest(), canonical_text_ref=f"synthetic/scale/{n}",
                             effective_date=g.d(-200), state="PUBLISHED")
        db.add(dv); db.flush()
        for i, subject in enumerate(SUBJECTS, 1):
            p = Provision(id=g.uid(), document_id=doc.id, provision_key=f"PASAL-{i}", provision_type="PASAL",
                          number_label=f"Pasal {i}", hierarchical_path=f"BAB I/Pasal {i}")
            db.add(p); db.flush()
            pv = ProvisionVersion(id=g.uid(), provision_id=p.id, document_version_id=dv.id, sequence=i,
                                  segmentation_confidence=0.95,
                                  text=f"Bank wajib menyelenggarakan {subject} untuk ruang lingkup simulasi {n:02d} paling sedikit 1 kali dalam 1 tahun.")
            db.add(pv); db.flush()
            pvs.append((pv, subject, n))

    # 2) 60 kewajiban aktif + risiko, 70 kontrol
    obs, ctls = [], []
    for k, (pv, subject, n) in enumerate(pvs[:60]):
        ob = Obligation(id=g.uid(), applicability_decision_id=dec.id, primary_citation_id=pv.id, original_text=pv.text,
                        plain_language_summary=f"Selenggarakan {subject} (simulasi {n:02d})", required_evidence=f"Catatan {subject}",
                        confidence=0.9, state="ACTIVE", owner_id=g.u["owner"].id,
                        validator_id=g.u["officer"].id, approver_id=g.u["manager"].id, created_at=g.at(-100))
        ob.required_actions = [f"Menyelenggarakan {subject}"]
        complete(ob, {"plain_language_summary": ob.plain_language_summary, "regulated_entity": "Bank", "deadline_expression": "paling sedikit 1 kali dalam 1 tahun",
                      "supporting_phrases": [pv.text]}, g.d(-200), g.rng2, validated=True)
        db.add(ob); db.flush()
        own(db, "obligation", ob, ob.validator_id, ob.approver_id, g.at(-90))
        g.approval("obligation", ob.id, 3, "officer", "manager", "APPROVED", g.at(-90))
        r = Risk(id=g.uid(), obligation_id=ob.id, severity=g.rng.choice(["HIGH", "MEDIUM", "LOW"]), title=f"Risiko kegagalan {subject} {n:02d}")
        fill_risk(r, ob.owner_id)
        db.add(r); db.flush()
        db.add(ObligationRiskMap(obligation_id=ob.id, risk_id=r.id))
        obs.append(ob)
    db.flush()
    for k in range(70):
        ob = obs[k % len(obs)]
        risk_id = db.scalar(select(Risk.id).where(Risk.obligation_id == ob.id))
        c = Control(id=g.uid(), risk_id=risk_id, title=f"Kontrol {k + 1:03d}: {ob.plain_language_summary}", owner_id=g.u["owner"].id)
        fill_control(c, ob.obligation_character)
        db.add(c); db.flush()
        own(db, "control", c, g.u["officer"].id, g.u["manager"].id, g.at(-88))
        db.add(ObligationControlMap(obligation_id=ob.id, control_id=c.id))
        ctls.append(c)

    # 3) 150 bukti
    for k in range(150):
        c = ctls[k % len(ctls)]
        body, key = f"BUKTI SINTETIS {k}".encode(), f"evidence/{c.id}/scale_{k}.txt"
        put_object(key, body, "text/plain")
        db.add(Evidence(id=g.uid(), control_id=c.id, filename=f"bukti_{k}.txt", object_key=key, size_bytes=len(body),
                        sha256=hashlib.sha256(body).hexdigest(), state="ACCEPTED", description="Bukti sintetis", is_synthetic=True,
                        evidence_type=c.expected_evidence_type, period_start=g.d(-130), period_end=g.d(-41),
                        uploaded_by=g.u["owner"].id, uploaded_at=g.at(-40), reviewed_by=g.u["officer"].id,
                        reviewed_at=g.at(-38), review_rationale="Sesuai periode"))

    # 4) 16 temuan + tindakan (sebagian lewat tenggat)
    for k in range(16):
        c, ob, at = ctls[k], obs[k], g.at(-30)
        f = Finding(id=g.uid(), obligation_id=ob.id, control_id=c.id, kind="MANUAL", source_type="MANUAL", severity="MEDIUM",
                    title=f"Temuan simulasi {k + 1}", description="Data sintetis", owner_id=g.u["owner"].id,
                    raised_by=g.u["officer"].id, created_at=at, updated_at=at, state="ACTION_PLANNED",
                    target_closure_date=g.d(60))
        db.add(f); db.flush()
        due = g.d(-5 if k < 4 else 20)
        db.add(RemediationAction(id=g.uid(), finding_id=f.id, owner_id=g.u["owner"].id, created_by=g.u["officer"].id,
                                 description="Perbaiki prosedur", expected_outcome="Gap tertutup",
                                 due_date=due, original_due_date=due, created_at=at))
        g.audit("officer", "FINDING_RAISED", "finding", f.id, at)
    for ob in obs:
        generate_for(db, ob)
    db.commit()
    for m in (Document, ProvisionVersion, Obligation, Risk, Control, Evidence, Finding, RemediationAction):
        print(m.__tablename__, db.scalar(select(func.count()).select_from(m)))


if __name__ == "__main__":
    main()
