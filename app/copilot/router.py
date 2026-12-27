"""W15 copilot advisori + FR-COP-004 (log interaksi untuk auditor) + FR-COP-005 (tinjauan jawaban berkeyakinan rendah).

Alur tinjauan: siapa pun yang bertanya dapat mengirim jawaban berkeyakinan rendah untuk ditinjau →
Analis Regulasi / Pejabat Kepatuhan / Peninjau Hukum yang BUKAN peminta memberi putusan:
CONFIRMED (jawaban benar) · CORRECTED (disertai teks koreksi) · REJECTED (jawaban tidak dapat dipakai)."""
import json
from typing import Literal, Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.common import get_or_404, iso, now, sid, user_names
from app.copilot.services import answer_query
from app.platform.governance import audit, enforce_maker_checker
from app.platform.models import AiCallLog, AppUser, CopilotPromotion, CopilotReview
from app.platform.permissions import require, require_any
from app.shared.database import get_db
from app.shared.errors import AppError
from app.shared.schemas import ResponseWrapper

router = APIRouter(prefix="/api/v1/copilot", tags=["copilot"])
# Otorisasi memakai matriks RBAC (app/shared/rbac_matrix.py):
#   bertanya & minta tinjauan  → copilot_query X   (semua peran)
#   memberi putusan tinjauan   → copilot_promote C (Analis, Pejabat Kepatuhan, Peninjau Hukum): putusan = mengesahkan
#                                 / mengoreksi keluaran copilot sebelum dipakai sebagai rujukan
#   membaca log interaksi      → copilot_promote R atau audit_trail R (Analis, Pejabat, Peninjau Hukum, Manajer,
#                                 Auditor, Admin) — Pemilik Bisnis & Eksekutif tidak
REVIEWER = require("copilot_promote", "C")
LOG_READER = require_any(("copilot_promote", "R"), ("audit_trail", "R"))
VERDICTS = {"CONFIRMED", "CORRECTED", "REJECTED"}


class Query(BaseModel):
    question: str


class ReviewRequest(BaseModel):
    note: Optional[str] = None


class Verdict(BaseModel):
    verdict: str
    corrected_text: Optional[str] = None


@router.post("/query", response_model=ResponseWrapper[dict])
def query(body: Query, db: Session = Depends(get_db),
          user: AppUser = Depends(require("copilot_query", "X"))):  # Kueri copilot: X untuk semua peran
    if not body.question.strip():
        raise AppError(422, "VALIDATION_ERROR", "Pertanyaan tidak boleh kosong", {"field": "question"})
    return ResponseWrapper(data=answer_query(db, body.question.strip()[:1000], user.id))


def _review_dto(r: Optional[CopilotReview], names: dict) -> Optional[dict]:
    if r is None:
        return None
    return {"id": str(r.id), "state": r.state, "requested_by": names.get(sid(r.requested_by)),
            "requested_at": iso(r.requested_at), "request_note": r.request_note, "reviewer": names.get(sid(r.reviewer_id)),
            "verdict": r.verdict, "corrected_text": r.corrected_text, "reviewed_at": iso(r.reviewed_at)}


def _interaction_dto(log: AiCallLog, names: dict, review: Optional[CopilotReview]) -> dict:
    try:
        raw = json.loads(log.raw_response or "{}")
    except ValueError:
        raw = {}
    return {"id": str(log.id), "question": log.prompt_rendered, "user": names.get(sid(log.user_id)),
            "state": log.presented_state or raw.get("state"), "confidence": float(log.confidence or 0),
            "low_confidence": bool(raw.get("low_confidence")), "retrieved": raw.get("retrieved", []), "answer": raw.get("answer"),
            "template": f"{log.template_name}/{log.template_version}", "model_id": log.model_id,
            "created_at": iso(log.created_at), "review": _review_dto(review, names)}


@router.get("/interactions", response_model=ResponseWrapper[list])
def interactions(review: Optional[str] = None, limit: int = 100, db: Session = Depends(get_db),
                 _: AppUser = Depends(LOG_READER)):
    """FR-COP-004: log interaksi (pertanyaan, pasal yang diambil, model, templat). review=pending → antrean tinjauan."""
    names = user_names(db)
    stmt = select(AiCallLog).where(AiCallLog.template_name == "copilot_retrieval").order_by(AiCallLog.created_at.desc())
    reviews = {r.interaction_id: r for r in db.scalars(select(CopilotReview))}
    if review == "pending":
        ids = [k for k, r in reviews.items() if r.state == "PENDING"]
        if not ids:
            return ResponseWrapper(data=[])
        stmt = stmt.where(AiCallLog.id.in_(ids))
    rows = db.scalars(stmt.limit(min(max(limit, 1), 500))).all()
    return ResponseWrapper(data=[_interaction_dto(x, names, reviews.get(x.id)) for x in rows])


@router.post("/interactions/{iid}/request-review", response_model=ResponseWrapper[dict])
def request_review(iid: str, body: ReviewRequest, db: Session = Depends(get_db),
                   user: AppUser = Depends(require("copilot_query", "X"))):  # penanya mana pun boleh minta tinjauan
    log = get_or_404(db, AiCallLog, iid)
    if log.template_name != "copilot_retrieval":
        raise AppError(404, "NOT_FOUND", "Interaksi copilot tidak ditemukan")
    if db.scalar(select(CopilotReview).where(CopilotReview.interaction_id == log.id)):
        raise AppError(409, "REVIEW_EXISTS", "Interaksi ini sudah dikirim untuk ditinjau")
    r = CopilotReview(interaction_id=log.id, requested_by=user.id, request_note=(body.note or "").strip() or None)
    db.add(r)
    db.flush()
    audit(db, user.id, "COPILOT_REVIEW_REQUESTED", "ai_call_log", log.id, after={"review_id": str(r.id), "note": r.request_note})
    db.commit()
    return ResponseWrapper(data={"id": str(r.id), "state": r.state})


@router.post("/reviews/{rid}/verdict", response_model=ResponseWrapper[dict])
def verdict(rid: str, body: Verdict, db: Session = Depends(get_db), user: AppUser = Depends(REVIEWER)):
    r = get_or_404(db, CopilotReview, rid)
    if r.state != "PENDING":
        raise AppError(409, "INVALID_STATE", "Tinjauan sudah selesai")
    if body.verdict not in VERDICTS:
        raise AppError(422, "VALIDATION_ERROR", f"verdict harus salah satu dari {sorted(VERDICTS)}", {"field": "verdict"})
    if body.verdict == "CORRECTED" and not (body.corrected_text or "").strip():
        raise AppError(422, "VALIDATION_ERROR", "Teks koreksi wajib untuk putusan CORRECTED", {"field": "corrected_text"})
    enforce_maker_checker(user.id, r.requested_by)  # peminta tidak boleh meninjau sendiri
    r.state, r.verdict, r.reviewer_id, r.reviewed_at = "COMPLETED", body.verdict, user.id, now()
    r.corrected_text = (body.corrected_text or "").strip() or None
    audit(db, user.id, "COPILOT_REVIEW_COMPLETED", "ai_call_log", r.interaction_id,
          after={"review_id": str(r.id), "verdict": r.verdict, "corrected_text": r.corrected_text})
    db.commit()
    return ResponseWrapper(data=_review_dto(r, user_names(db)))


# ---------- FR-COP-006: promosi jawaban menjadi rekaman DRAF ----------
class PromoteIn(BaseModel):
    target_type: Literal["OBLIGATION", "APPLICABILITY", "FINDING"]
    provision_version_id: Optional[str] = None  # sitasi yang dipakai; kosong = sitasi pertama jawaban
    owner_id: Optional[str] = None              # wajib untuk FINDING
    obligation_id: Optional[str] = None         # wajib untuk FINDING
    summary: Optional[str] = None               # suntingan pengguna; kosong = teks jawaban


@router.post("/interactions/{iid}/promote", response_model=ResponseWrapper[dict])
def promote(iid: str, body: PromoteIn, db: Session = Depends(get_db), user: AppUser = Depends(REVIEWER)):
    """Hasil promosi SELALU draf dan melewati validasi + persetujuan biasa (BR-COP-006-1). Tautan ke interaksi permanen."""
    from app.compliance import applicability as A
    from app.compliance import findings as F
    from app.compliance.models import Obligation
    from app.compliance.obligation_schema import enrich, missing_fields
    from app.compliance.common import require_citations
    from app.corpus.models import DocumentVersion, ProvisionVersion
    from app.platform.permissions import allows
    from app.shared.vocabularies import Severity

    log = get_or_404(db, AiCallLog, iid)
    raw = json.loads(log.raw_response or "{}") if log.template_name == "copilot_retrieval" else {}
    if raw.get("state") != "PRESENTED":
        raise AppError(409, "NOT_PROMOTABLE", "Hanya jawaban yang disajikan dengan sitasi yang dapat dipromosikan")
    review = db.scalar(select(CopilotReview).where(CopilotReview.interaction_id == log.id))
    if raw.get("low_confidence") and (review is None or review.state != "COMPLETED"):
        raise AppError(409, "REVIEW_REQUIRED", "Jawaban berkeyakinan rendah harus ditinjau manusia dulu sebelum dipromosikan")
    if review and review.verdict == "REJECTED":
        raise AppError(409, "NOT_PROMOTABLE", "Peninjau menyatakan jawaban ini tidak dapat dipakai")
    cited = [c["provision_version_id"] for c in raw.get("citations", [])]
    pv_id = body.provision_version_id or cited[0]
    if pv_id not in cited:
        raise AppError(422, "CITATION_NOT_IN_ANSWER", "Sitasi harus salah satu pasal pada jawaban")
    require_citations(db, [pv_id])  # versi yang sudah ditarik → 409 VERSION_WITHDRAWN dengan alasan yang jelas
    pv = db.get(ProvisionVersion, pv_id)
    dv = db.get(DocumentVersion, pv.document_version_id)
    text = (body.summary or (review.corrected_text if review and review.verdict == "CORRECTED" else None) or pv.text).strip()[:1500]
    if body.target_type == "OBLIGATION":
        if not allows(user, "obligation", "C"):
            raise AppError(403, "FORBIDDEN", "Peran Anda tidak berwenang membuat draf kewajiban")
        d = A.approved_decision_for(db, dv.id, A._profile(db, None).id)
        if d is None or d.decision_value not in ("APPLICABLE", "PARTIALLY_APPLICABLE"):
            raise AppError(409, "APPLICABILITY_NOT_APPROVED", "Keberlakuan versi ini belum disetujui")
        ob = Obligation(applicability_decision_id=d.id, primary_citation_id=pv.id, original_text=pv.text, plain_language_summary=text,
                        derived_from_ai=True, state="AI_DRAFT", ai_call_id=log.id, model_id=log.model_id, confidence=log.confidence,
                        low_confidence=bool(raw.get("low_confidence")), effective_date=dv.effective_date,
                        ai_original_snapshot={"answer": raw.get("answer"), "interaction_id": str(log.id)},
                        **enrich({"plain_language_summary": text}, pv.text))
        db.add(ob)
        db.flush()
        target_id, missing, route = ob.id, missing_fields(ob), f"kewajiban/{ob.id}"
    elif body.target_type == "APPLICABILITY":
        if not allows(user, "applicability", "C"):
            raise AppError(403, "FORBIDDEN", "Peran Anda tidak berwenang menyusun keputusan keberlakuan")
        value, _, _ = A.suggest_applicability(db, A._profile(db, None), dv)
        res = A.create_decision(A.DecisionDraftIn(version_id=str(dv.id), decision_value=value, reason=f"[Turunan AI] {text}",
                                                  cited_provision_version_ids=[str(pv.id)]), db, user)
        target_id, missing, route = res.data["id"], [], "keberlakuan"
    else:
        if not allows(user, "finding", "C"):
            raise AppError(403, "FORBIDDEN", "Peran Anda tidak berwenang membuat temuan")
        if not body.owner_id or not body.obligation_id:
            raise AppError(422, "MISSING_FIELDS", "Pemilik dan kewajiban wajib dipilih untuk temuan", {"fields": ["owner_id", "obligation_id"]})
        res = F.create_finding(F.FindingIn(obligation_id=body.obligation_id, title=f"[Turunan AI] {log.prompt_rendered[:120]}",
                                           description=text, severity=Severity.MEDIUM, owner_id=body.owner_id), db, user)
        target_id, missing, route = res.data["id"], ["root_cause", "recommendation"], f"temuan/{res.data['id']}"
    p = CopilotPromotion(interaction_id=log.id, target_type=body.target_type, target_id=target_id, missing_fields=missing, promoted_by=user.id)
    db.add(p)
    db.flush()
    audit(db, user.id, "COPILOT_OUTPUT_PROMOTED", body.target_type.lower(), target_id,
          after={"interaction_id": str(log.id), "promotion_id": str(p.id), "missing_fields": missing})
    db.commit()
    return ResponseWrapper(data={"promotion_id": str(p.id), "target_type": body.target_type, "target_id": str(target_id),
                                 "missing_fields": missing, "route": route})
