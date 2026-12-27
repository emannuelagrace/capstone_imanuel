"""Asisten AI RCIP: menyiapkan DRAF dan SARAN, tidak pernah membuat keputusan (R-04, TRD Lampiran B, slide 21).

Yang dikerjakan: ringkasan perubahan, saran label, draf kewajiban (AI_DRAFT), pra-tinjau bukti, dan narasi pada draf laporan
yang SUDAH dibuat manusia. Yang tidak pernah dikerjakan: mengunduh/menerbitkan dokumen, menyusun atau mengajukan keputusan
keberlakuan, menilai materialitas, membuat asesmen, temuan, tindakan remediasi, risiko, kontrol, atau laporan.

Seluruh aksinya tercatat di jejak audit sebagai aktor SYSTEM (akun nonaktif 'ai.agent', tidak bisa login, tanpa wewenang)."""
import io
import json
import logging
import re
import zipfile
from collections import Counter

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.agent import prompts as P
from app.ai import llm
from app.ai.gateway import AIUnavailableException, extract_obligations
from app.compliance.models import (ApplicabilityDecision, ComplianceReport, Control, Evidence, Obligation,
                                   ObligationControlMap)
from app.compliance.router import draft_fields
from app.corpus.models import Change, Document, DocumentVersion, Provision, ProvisionVersion, TaxonomyLabel
from app.corpus.review import allowed_values
from app.platform.config_service import get_value
from app.platform.governance import audit, register_system_actor
from app.platform.models import AppUser
from app.shared.config import settings
from app.shared.database import SessionLocal
from app.shared.errors import AppError
from app.shared.storage import get_object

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
                    role="SYSTEM", roles=[], is_active=False)  # tanpa satu pun wewenang pada matriks RBAC
        db.add(u)
        db.flush()
    elif u.roles or u.role != "SYSTEM":  # akun lama masih menyamar sebagai Pejabat Kepatuhan
        u.role, u.roles, u.is_active = "SYSTEM", [], False
        db.flush()
    register_system_actor(u.id)  # aksinya dicatat sebagai SYSTEM, bukan USER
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


# ---- 1. ringkasan perubahan (diff tetap deterministik)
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
        c.ai_summary, c.ai_impact = r.summary, r.impact_hint  # materialitas dinilai Analis, dikonfirmasi Manajer
        out["summarised"] += 1
    return dict(out)


# ---- 2. klasifikasi (label SUGGESTED, dikonfirmasi analis)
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


# ---- 3. ekstraksi kewajiban (AI_DRAFT)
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
                    **draft_fields(o, pv.text), confidence=o.confidence, derived_from_ai=True,
                    effective_date=db.get(DocumentVersion, pv.document_version_id).effective_date,
                    state="AI_DRAFT", supporting_phrases=o.supporting_phrases, ai_call_id=res.log_id,
                    model_id=res.model_id, low_confidence=o.confidence < floor))
                out["obligations"] += 1
            audit(db, agent.id, "OBLIGATION_AI_DRAFTED", "provision_version", pv.id, after={"by": "AI_AGENT"})
            db.commit()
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

# ---- 4. pra-tinjau bukti (AI TIDAK membuat bukti)
def stage_evidence(db: Session, agent: AppUser, limit: int) -> dict:
    if not _internal_ok():
        return {"skipped": "AGENT_ALLOW_INTERNAL_DATA=false"}
    out = Counter()
    for ev in db.scalars(select(Evidence).where(Evidence.state == "SUBMITTED", Evidence.ai_review.is_(None),
                                                Evidence.control_id.is_not(None)).limit(limit)):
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


# ---- 5. narasi pada draf laporan yang dibuat Pejabat Kepatuhan
def stage_report_narrative(db: Session, agent: AppUser, limit: int) -> dict:
    out = Counter()
    for rep in db.scalars(select(ComplianceReport).where(ComplianceReport.state == "DRAFT", ~ComplianceReport.payload.has_key("ai_narrative"))
                          .order_by(ComplianceReport.created_at.desc()).limit(min(limit, 3))):
        m = rep.payload.get("metrics") or {}
        facts = {k: m[k] for k in ("active_obligations", "with_control", "with_effective_control", "gaps", "open_findings",
                                   "overdue_actions", "compliance_score_percent", "findings_by_severity") if k in m}
        facts["regulatory_changes"] = rep.payload.get("regulatory_changes", [])[:5]
        blob = json.dumps(facts, default=str)
        try:
            n = llm.ask_json(db, "report_narrator", P.report_prompt(facts), P.ReportNarrative,
                             grounding=lambda x: _numbers_ok(" ".join((x.executive_summary, x.key_gaps, x.regulatory_changes,
                                                                        x.next_steps)), blob))
        except ValueError:
            out["rejected_by_guard"] += 1
            continue
        rep.payload = {**rep.payload, "ai_narrative": {**n.model_dump(), "label": "AI_DRAFT", "model": settings.LLM_MODEL_NAME}}
        audit(db, agent.id, "REPORT_AI_NARRATIVE", "compliance_report", rep.id, after={"by": "AI_AGENT"})
        out["narrated"] += 1
    return dict(out)


STAGES = [("changes", stage_changes), ("classify", stage_classify), ("obligations", stage_obligations),
          ("evidence", stage_evidence), ("report_narrative", stage_report_narrative)]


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