"""Agen AI RCIP: langkah 1-15 alur PDF otomatis sampai TITIK KENDALI MANUSIA.
Agen = MAKER (akun nonaktif 'ai.agent'); persetujuan tetap manusia (maker-checker di app + DB)."""
import json
import logging
import re
import io
import zipfile
from collections import Counter
from datetime import date, timedelta

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.agent import prompts as P
from app.ai import llm
from app.ai.gateway import AIUnavailableException, extract_obligations
from app.compliance import applicability as A, findings as FI, reporting as RP, router as CR, services
from app.compliance.models import (ApplicabilityDecision, ComplianceReport, Control, Evidence, Finding,
                                   Obligation, ObligationControlMap, OrganisationProfile, Risk)
from app.corpus.models import Change, Document, DocumentVersion, Provision, ProvisionVersion, TaxonomyLabel
from app.corpus.review import allowed_values
from app.platform.config_service import get_value, window_days
from app.platform.governance import audit
from app.platform.models import AppUser
from app.shared.config import settings
from app.shared.database import SessionLocal
from app.shared.errors import AppError
from app.shared.storage import get_object
from app.agent.precheck import screen

logger = logging.getLogger("rcip.agent")
AGENT_USERNAME = "ai.agent"
MARKER = re.compile(
    r"\b(wajib|diwajibkan|berkewajiban|kewajiban|harus|dilarang|tidak\s+boleh|"
    r"paling\s+(?:lambat|lama|singkat|sedikit))\b", re.I)
NUM = re.compile(r"\d+(?:[.,]\d+)?")


def agent_user(db: Session) -> AppUser:
    u = db.scalar(select(AppUser).where(AppUser.username == AGENT_USERNAME))
    if u is None:  # akun sistem: nonaktif, tidak bisa login, tidak muncul di pemilih pengguna
        u = AppUser(username=AGENT_USERNAME, email="ai.agent@rcip.local", hashed_password="!no-login",
                    role="COMPLIANCE_OFFICER", roles=["COMPLIANCE_OFFICER"], is_active=False)
        db.add(u)
        db.flush()
    return u


def _provisions(db: Session, dv_id):
    return db.execute(select(ProvisionVersion, Provision).join(Provision, Provision.id == ProvisionVersion.provision_id)
                      .where(ProvisionVersion.document_version_id == dv_id)
                      .order_by(ProvisionVersion.sequence)).all()


def _numbers_ok(answer: str, *sources: str) -> bool:
    """Grounding angka: setiap angka di keluaran AI harus muncul di sumber."""
    allowed = {n for s in sources for n in NUM.findall(s)}
    return all(n in allowed for n in NUM.findall(answer))


def _internal_ok() -> bool:
    return settings.AGENT_ALLOW_INTERNAL_DATA


# ---- 1. ingestion (+ publikasi opsional)
def stage_ingest(db: Session, agent: AppUser, limit: int) -> dict:
    from app.corpus.crawler import crawl
    rep = crawl(db, agent.id, limit)
    c = Counter(r["status"] for r in rep)
    return {"drafts": c["DRAFT_CREATED"], "duplicates": c["DUPLICATE"], "needs_manual": c["NEEDS_MANUAL_UPLOAD"],
            "failed": c["FAILED"]}


def stage_publish(db: Session, agent: AppUser, limit: int) -> dict:
    if not settings.AGENT_AUTO_PUBLISH:
        return {"skipped": "AGENT_AUTO_PUBLISH=false (terbit tetap oleh Analis)"}
    from app.corpus.router import publish
    out = Counter()
    for dv in db.scalars(select(DocumentVersion).where(DocumentVersion.state == "SEGMENTED_DRAFT").limit(limit)):
        try:
            publish(str(dv.id), db, agent)
            out["published"] += 1
        except AppError as e:  # mis. teks OCR belum dikonfirmasi -> tinggal untuk Analis
            db.rollback()
            out[e.code] += 1
    return dict(out)


# ---- 2. ringkasan perubahan (diff tetap deterministik)
def stage_changes(db: Session, agent: AppUser, limit: int) -> dict:
    out = Counter()
    rows = db.scalars(select(Change).where(Change.ai_summary.is_(None),
                                           Change.review_state.in_(("DETECTED", "IN_REVIEW"))).limit(limit)).all()
    for c in rows:
        base = db.get(ProvisionVersion, c.base_pv_id).text if c.base_pv_id else ""
        new = db.get(ProvisionVersion, c.new_pv_id).text if c.new_pv_id else ""
        label = db.get(Provision, c.provision_id).number_label
        try:
            r = llm.ask_json(db, "change_summarizer", P.change_prompt(label, c.change_type, base, new),
                             P.ChangeSummary, grounding=lambda x: _numbers_ok(x.summary + x.impact_hint, base, new))
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        c.ai_summary, c.ai_impact, c.ai_material = r.summary, r.impact_hint, r.material
        out["summarised"] += 1
    return dict(out)


# ---- 3. klasifikasi (label SUGGESTED, dikonfirmasi analis)
DIMS = ("THEME", "POPULATION", "INDUSTRY", "TOPIC")   


def stage_classify(db: Session, agent: AppUser, limit: int) -> dict:
    vocab = {d: sorted(allowed_values(db, d)) for d in DIMS}   
    vocab = {d: v for d, v in vocab.items() if v}              
    labelled = select(TaxonomyLabel.document_id)
    out = Counter()
    for doc in db.scalars(select(Document).where(Document.id.not_in(labelled)).limit(limit)):
        dv = db.scalar(select(DocumentVersion).where(DocumentVersion.document_id == doc.id)
                       .order_by(DocumentVersion.version_number.desc()).limit(1))
        if dv is None:
            continue
        sample = "\n".join(pv.text[:400] for pv, _ in _provisions(db, dv.id)[:8])
        try:
            r = llm.ask_json(db, "taxonomy_classifier", P.labels_prompt(doc.title_id, sample, vocab), P.LabelSuggestion)
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        for l in r.labels:
            if l.value in vocab.get(l.dimension, []):
                db.add(TaxonomyLabel(document_id=doc.id, dimension=l.dimension, value=l.value, state="SUGGESTED",
                                     source="LLM", reason=f"{l.reason[:250]} (keyakinan {l.confidence:.2f})"))
                out["labels"] += 1
    return dict(out)


# ---- 5. keberlakuan (AI = maker, Manajer = checker)
def stage_applicability(db: Session, agent: AppUser, limit: int) -> dict:
    profile = db.scalar(select(OrganisationProfile).limit(1))
    if profile is None:
        return {"skipped": "belum ada profil organisasi"}
    if not _internal_ok():
        return {"skipped": "AGENT_ALLOW_INTERNAL_DATA=false (profil organisasi tidak dikirim ke LLM)"}
    floor, out = get_value(db, "ai.confidence_floor"), Counter()
    done = select(ApplicabilityDecision.target_version_id).where(ApplicabilityDecision.profile_id == profile.id)
    prof = {"entity_type": profile.entity_type, "licenses": profile.licenses, "business_lines": profile.business_lines}
    for dv in db.scalars(select(DocumentVersion).where(DocumentVersion.state == "PUBLISHED",
                                                       DocumentVersion.id.not_in(done)).limit(limit)):
        doc, rows = db.get(Document, dv.document_id), _provisions(db, dv.id)
        by_label = {p.number_label: str(pv.id) for pv, p in rows}
        baseline = A.suggest_applicability(db, profile, dv)
        try:
            d = llm.ask_json(db, "applicability_drafter",
                             P.applicability_prompt(prof, doc.title_id, doc.status, baseline,
                                                    [(p.number_label, pv.text) for pv, p in rows[:40]]),
                             P.ApplicabilityDraft)
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        cited = [by_label[x] for x in d.cited_labels if x in by_label]
        scope = [by_label[x] for x in d.scope_labels if x in by_label]
        res = A.create_decision(A.DecisionDraftIn(
            version_id=str(dv.id), profile_id=str(profile.id), decision_value=d.decision_value,
            reason=f"[Draf AI, keyakinan {d.confidence:.2f}] {d.reason}",
            cited_provision_version_ids=cited, scope_provision_version_ids=scope), db, agent)
        ok = (d.confidence >= floor and cited and d.decision_value != "REQUIRES_FURTHER_REVIEW"
              and (d.decision_value != "PARTIALLY_APPLICABLE" or scope))
        if ok:
            A.submit(res.data["id"], db, agent)  # -> PENDING_APPROVAL: menunggu Manajer Kepatuhan
            out["submitted_to_manager"] += 1
        else:
            out["left_for_officer"] += 1  # tetap IN_ASSESSMENT: Pejabat menindaklanjuti
    return dict(out)


# ---- 6. ekstraksi kewajiban (AI_DRAFT)
def stage_obligations(db: Session, agent: AppUser, limit: int) -> dict:
    floor, out = get_value(db, "ai.confidence_floor"), Counter()
    for d in db.scalars(select(ApplicabilityDecision).where(
            ApplicabilityDecision.state == "APPROVED",
            ApplicabilityDecision.decision_value.in_(("APPLICABLE", "PARTIALLY_APPLICABLE")))):
        for pv, _ in _provisions(db, d.target_version_id):
            if out["provisions"] >= limit:
                return dict(out)
            if pv.low_confidence_text or not MARKER.search(pv.text):
                continue
            if d.decision_value == "PARTIALLY_APPLICABLE" and str(pv.id) not in (d.scope_provision_version_ids or []):
                continue
            if db.scalar(select(Obligation.id).where(Obligation.primary_citation_id == pv.id).limit(1)):
                continue
            out["provisions"] += 1
            res = extract_obligations(db, pv.text)
            if not (res.schema_valid and res.grounding_passed):
                db.commit()
                out["rejected_by_guard"] += 1
                continue
            for o in res.parsed.obligations:
                db.add(Obligation(
                    applicability_decision_id=d.id, primary_citation_id=pv.id, original_text=pv.text,
                    plain_language_summary=o.plain_language_summary, required_actions=o.required_actions,
                    frequency=o.frequency, deadline_expression=o.deadline_expression,
                    required_evidence=o.required_evidence, confidence=o.confidence, derived_from_ai=True,
                    state="AI_DRAFT", supporting_phrases=o.supporting_phrases, ai_call_id=res.log_id,
                    model_id=res.model_id, low_confidence=o.confidence < floor,
                    regulated_entity=o.regulated_entity, prohibited_actions=o.prohibited_actions,
                    condition_text=o.condition, reporting_recipient=o.reporting_recipient,
                    materiality=o.materiality))
                out["obligations"] += 1
            audit(db, agent.id, "OBLIGATION_AI_DRAFTED", "provision_version", pv.id, after={"by": "AI_AGENT"})
            db.commit()
    return dict(out)


# ---- 8. risiko & kontrol (PROPOSED sampai Pejabat menetapkan pemilik)
def stage_risk_control(db: Session, agent: AppUser, limit: int) -> dict:
    out = Counter()
    has_risk = select(Risk.id).where(Risk.obligation_id == Obligation.id).exists()
    for ob in db.scalars(select(Obligation).where(Obligation.state == "ACTIVE", ~has_risk).limit(limit)):
        try:
            r = llm.ask_json(db, "risk_control_mapper",
                             P.risk_prompt(ob.plain_language_summary, ob.original_text, ob.frequency,
                                           ob.deadline_expression, ob.required_evidence), P.RiskControlProposal)
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        risk = Risk(obligation_id=ob.id, title=r.risk_title[:200], severity=r.severity, origin="AI")
        db.add(risk)
        db.flush()
        for c in r.controls:
            ctl = Control(title=c.title[:200], risk_id=risk.id, owner_id=None, origin="AI", review_state="PROPOSED")
            db.add(ctl)
            db.flush()
            db.add(ObligationControlMap(obligation_id=ob.id, control_id=ctl.id))
            audit(db, agent.id, "CONTROL_AI_PROPOSED", "control", ctl.id, after={"obligation_id": str(ob.id)})
            out["controls_proposed"] += 1
        out["risks"] += 1
    return dict(out)

def _norm(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def _evidence_text(raw: bytes, filename: str, limit: int = 6000) -> str:
    """Ekstrak teks bukti: PDF (pymupdf), DOCX (XML), selain itu dianggap teks biasa."""
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            import fitz
            with fitz.open(stream=raw, filetype="pdf") as pdf:
                txt = "\n".join(p.get_text() for p in pdf)
        elif name.endswith(".docx"):
            with zipfile.ZipFile(io.BytesIO(raw)) as z:
                xml = z.read("word/document.xml").decode("utf-8", "ignore")
            txt = re.sub(r"<[^>]+>", " ", xml.replace("</w:p>", "\n"))
        else:
            txt = raw.decode("utf-8", "ignore")
    except Exception:  # noqa: BLE001 - berkas rusak/terenkripsi: lanjut tanpa isi
        return ""
    return re.sub(r"[ \t]+", " ", txt).strip()[:limit]

# ---- 9. pra-tinjau bukti (AI TIDAK membuat bukti)
def stage_evidence(db: Session, agent: AppUser, limit: int) -> dict:
    if not _internal_ok():
        return {"skipped": "AGENT_ALLOW_INTERNAL_DATA=false"}
    out = Counter()
    for ev in db.scalars(select(Evidence).where(Evidence.state == "SUBMITTED", Evidence.ai_review.is_(None),
                                                Evidence.control_id.is_not(None)).limit(limit)):
        try:
            screen(db, ev)
            out["prechecked"] += 1
        except ValueError:
            out["rejected_by_guard"] += 1
        ctl = db.get(Control, ev.control_id)
        ob = db.scalar(select(Obligation).join(ObligationControlMap, ObligationControlMap.obligation_id == Obligation.id)
                       .where(ObligationControlMap.control_id == ctl.id).limit(1))
        excerpt = ""
        if settings.AGENT_SEND_EVIDENCE_TEXT:
            raw = get_object(ev.object_key)
            if raw:
                excerpt = _evidence_text(raw, ev.filename)
        try:
            r = llm.ask_json(
                db, "evidence_prechecker",
                P.evidence_prompt(ctl.title, ob.plain_language_summary if ob else "-",
                                  ob.required_evidence if ob else "-", ev.filename,
                                  ev.description or "", excerpt),
                P.EvidenceCheck,
                # kutipan bukti harus benar-benar ada di isi berkas (anti-halusinasi)
                grounding=lambda x: all(_norm(q) in _norm(excerpt) for q in x.quoted_proof))
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        review = r.model_dump()
        if not excerpt and review["verdict"] == "COMPLY":   # tanpa isi, tidak boleh COMPLY
            review["verdict"] = "PARTIAL"
        ev.ai_review = {**review, "model": settings.LLM_MODEL_NAME, "read_content": bool(excerpt)}
        out["prechecked"] += 1
        out[f"verdict_{review['verdict']}"] += 1
    return dict(out)


# ---- 10. draf asesmen (AI = assessor, Pejabat mengajukan, Manajer sign-off)
def stage_assessment(db: Session, agent: AppUser, limit: int) -> dict:
    if not _internal_ok():
        return {"skipped": "AGENT_ALLOW_INTERNAL_DATA=false"}
    out = Counter()
    ids = [r[0] for r in db.execute(text("""
        SELECT c.id FROM compliance.control c
        WHERE c.review_state = 'APPROVED'
          AND EXISTS (SELECT 1 FROM compliance.evidence e WHERE e.control_id = c.id AND e.state = 'ACCEPTED')
          AND NOT EXISTS (SELECT 1 FROM compliance.assessment a WHERE a.control_id = c.id
                          AND a.state IN ('CONCLUDED','PENDING_SIGNOFF','SIGNED_OFF'))
        LIMIT :n"""), {"n": limit})]
    for cid in ids:
        ctl = db.get(Control, cid)
        ob = db.scalar(select(Obligation).join(ObligationControlMap, ObligationControlMap.obligation_id == Obligation.id)
                       .where(ObligationControlMap.control_id == cid).limit(1))
        ev = [f"{e.filename}: {e.description or '-'} | saran pra-tinjau: {e.ai_review}" for e in
              db.scalars(select(Evidence).where(Evidence.control_id == cid, Evidence.state == "ACCEPTED"))]
        try:
            r = llm.ask_json(db, "assessment_drafter",
                             P.assessment_prompt(ctl.title, ob.plain_language_summary if ob else "-", ev),
                             P.AssessmentDraft)
            CR.assess(str(cid), CR.AssessmentIn(design_result=r.design_result, operating_result=r.operating_result,
                                                design_rationale=f"[Draf AI] {r.design_rationale}",
                                                operating_rationale=f"[Draf AI] {r.operating_rationale}"), db, agent)
            out["assessments_drafted"] += 1
        except (ValueError, AppError) as e:
            db.rollback()
            out["skipped"] += 1
            logger.info("asesmen %s dilewati: %s", cid, e)
    return dict(out)


# ---- 11-12. gap -> temuan -> remediasi
def stage_findings(db: Session, agent: AppUser, limit: int) -> dict:
    created = services.scan_gaps_create_findings(db, agent.id)
    for f in created:
        audit(db, agent.id, "FINDING_AUTO_RAISED", "finding", f.id, after={"source_type": f.source_type, "by": "AI_AGENT"})
    db.commit()
    out = Counter(gaps_found=len(created))
    if not _internal_ok():
        return {**out, "enrichment": "dilewati (AGENT_ALLOW_INTERNAL_DATA=false)"}
    for f in db.scalars(select(Finding).where(Finding.state == "OPEN", Finding.root_cause.is_(None)).limit(limit)):
        ob = db.get(Obligation, f.obligation_id)
        try:
            r = llm.ask_json(db, "finding_enricher",
                             P.finding_prompt(f.title, f.description, f.severity, ob.plain_language_summary or ""),
                             P.FindingEnrichment)
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        f.root_cause, f.recommendation, f.priority = f"[Draf AI] {r.root_cause}", r.recommendation, r.priority
        if f.owner_id:  # tindakan hanya dibuat bila temuan sudah punya pemilik manusia
            due = date.today() + timedelta(days=min(r.due_in_days, window_days(db, f.severity)))
            try:
                FI.create_action(str(f.id), FI.RemediationIn(description=f"[Draf AI] {r.action_description}",
                                                             due_date=due), db, agent)
                out["actions_drafted"] += 1
            except AppError:
                db.rollback()
        out["enriched"] += 1
    return dict(out)


# ---- 15. draf laporan + narasi AI
def stage_report(db: Session, agent: AppUser, limit: int) -> dict:
    recent = db.scalar(select(ComplianceReport.id).where(ComplianceReport.generated_by == agent.id,
                                                         ComplianceReport.state == "DRAFT",
                                                         ComplianceReport.created_at > func.now() - text("interval '7 days'")))
    if recent:
        return {"skipped": "draf laporan AI minggu ini sudah ada"}
    res = RP.create_report(RP.ReportIn(title=f"Laporan kepatuhan {date.today():%d-%m-%Y} (draf AI)"), db, agent)
    rep = db.get(ComplianceReport, res.data["id"])
    m = rep.payload["metrics"]
    facts = {k: m[k] for k in ("active_obligations", "with_control", "with_effective_control", "gaps", "open_findings",
                               "overdue_actions", "compliance_score_percent", "findings_by_severity") if k in m}
    facts["regulatory_changes"] = rep.payload.get("regulatory_changes", [])[:5]
    blob = json.dumps(facts, default=str)
    try:
        n = llm.ask_json(db, "report_narrator", P.report_prompt(facts), P.ReportNarrative,
                         grounding=lambda x: _numbers_ok(" ".join((x.executive_summary, x.key_gaps, x.regulatory_changes,
                                                                    x.next_steps)), blob))
    except (ValueError, AIUnavailableException) as e:
        return {"report_id": str(rep.id), "narrative": f"ditolak/gagal: {e}"}
    rep.payload = {**rep.payload, "ai_narrative": {**n.model_dump(), "label": "AI_DRAFT", "model": settings.LLM_MODEL_NAME}}
    audit(db, agent.id, "REPORT_AI_NARRATIVE", "compliance_report", rep.id, after={"by": "AI_AGENT"})
    return {"report_id": str(rep.id), "narrative": "ok"}


STAGES = [("ingest", stage_ingest), ("publish", stage_publish), ("changes", stage_changes),
          ("classify", stage_classify), ("applicability", stage_applicability), ("obligations", stage_obligations),
          ("risk_control", stage_risk_control), ("evidence", stage_evidence), ("assessment", stage_assessment),
          ("findings", stage_findings), ("report", stage_report)]


def start_run(db: Session, trigger: str, user_id=None) -> str:
    busy = db.scalar(text("SELECT id FROM platform.agent_run WHERE status='RUNNING' "
                          "AND started_at > now() - interval '30 minutes'"))
    if busy:
        raise AppError(409, "AGENT_BUSY", "Agen sedang berjalan; tunggu sampai selesai")
    rid = db.scalar(text("INSERT INTO platform.agent_run (trigger, status, started_by) "
                         "VALUES (:t, 'RUNNING', :u) RETURNING id"), {"t": trigger, "u": user_id})
    db.commit()
    return str(rid)


def execute_run(run_id: str, stages: list[str] | None = None) -> dict:
    """Dipanggil dari background task / Celery; memakai sesi sendiri."""
    db = SessionLocal()
    result: dict = {}
    try:
        agent = agent_user(db)
        db.commit()
        for name, fn in STAGES:
            if stages and name not in stages:
                continue
            try:
                result[name] = fn(db, agent, settings.AGENT_MAX_ITEMS)
                db.commit()
            except AIUnavailableException as e:  # LLM mati: tahap dilewati (NFR-13)
                db.rollback()
                result[name] = {"status": "LLM_UNAVAILABLE", "error": str(e)[:200]}
            except Exception as e:  # noqa: BLE001 - satu tahap gagal tidak menghentikan tahap lain
                db.rollback()
                logger.exception("tahap %s gagal", name)
                result[name] = {"status": "FAILED", "error": str(e)[:200]}
        audit(db, agent.id, "AGENT_RUN_COMPLETED", "agent_run", run_id, after={"summary": result})
        db.execute(text("UPDATE platform.agent_run SET status='DONE', finished_at=now(), result=CAST(:r AS jsonb) "
                        "WHERE id=:i"), {"r": json.dumps(result, default=str), "i": run_id})
        db.commit()
    finally:
        db.close()
    return result