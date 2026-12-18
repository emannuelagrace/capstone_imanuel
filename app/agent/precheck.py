from app.agent import prompts as P
from app.ai import llm
from app.ai.gateway import AIUnavailableException
from app.compliance.models import Control, Evidence, Obligation, ObligationControlMap
from app.corpus.services import extract_text
from app.shared.config import settings
from app.shared.database import SessionLocal
from app.shared.storage import get_object
from sqlalchemy import select


def screen(db, ev) -> bool:
    ctl = db.get(Control, ev.control_id)
    obs = db.scalars(select(Obligation).join(
        ObligationControlMap, ObligationControlMap.obligation_id == Obligation.id)
        .where(ObligationControlMap.control_id == ctl.id)).all()
    excerpt = ""
    if settings.AGENT_SEND_EVIDENCE_TEXT:
        try:
            raw = get_object(ev.object_key)
            excerpt = extract_text(ev.filename, raw).text[:6000] if raw else ""
        except Exception:  # format tak terbaca: nilai dari metadata saja
            excerpt = ""
    r = llm.ask_json(db, "evidence_prechecker", P.evidence_prompt(
        ctl.title,
        "; ".join(o.plain_language_summary or o.original_text for o in obs) or "-",
        "; ".join(o.required_evidence or "-" for o in obs) or "-",
        ev.filename, ev.description or "", excerpt), P.EvidenceCheck)
    ev.ai_review = {**r.model_dump(), "model": settings.LLM_MODEL_NAME}
    return True


def screen_by_id(evidence_id):
    if not settings.AGENT_ALLOW_INTERNAL_DATA:
        return
    with SessionLocal() as db:
        ev = db.get(Evidence, evidence_id)
        if ev and ev.control_id:
            try:
                screen(db, ev)
            except (ValueError, AIUnavailableException):
                pass  # dicoba lagi oleh agen terjadwal
            db.commit()