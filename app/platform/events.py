"""Outbox: sembilan event kontrak Group A ↔ Group B (TRD §8.5, Eksibit 24).

Event ditulis dalam transaksi yang sama dengan perubahannya, lalu disampaikan at-least-once: segera setelah permintaan
(EVENTS_INLINE) atau oleh worker Celery tiap 10 detik. Setiap handler idempoten: objek hanya DITANDAI untuk ditinjau,
tidak pernah disunting atau dipensiunkan otomatis (CIR-13)."""
import logging
import uuid
from datetime import datetime, timezone
from typing import Callable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.platform.governance import audit
from app.platform.models import AppUser, Outbox
from app.platform.notify import notify, notify_role
from app.shared.observability import current_correlation_id

log = logging.getLogger("rcip.events")
MAX_ATTEMPTS = 10
EVENT_TYPES = ("DOCUMENT_VERSION_PUBLISHED", "DOCUMENT_STATUS_CHANGED", "RELATIONSHIP_CONFIRMED",
               "CHANGE_MATERIALITY_CONFIRMED", "VERSION_WITHDRAWN", "PROVISION_TEXT_CONFIRMED",
               "OBLIGATION_ACTIVATED", "APPLICABILITY_APPROVED", "IMPACT_ACKNOWLEDGED")
HANDLERS: dict[str, Callable[[Session, dict, Outbox], None]] = {}


def publish(db: Session, event_type: str, payload: dict, actor: AppUser | None = None) -> Outbox:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"Event tidak terdaftar pada kontrak: {event_type}")
    ev = Outbox(event_type=event_type, payload=payload, correlation_id=current_correlation_id(),
                actor={"type": "USER", "id": str(actor.id), "role": actor.role} if actor else {"type": "SYSTEM"})
    db.add(ev)
    return ev


def on(event_type: str):
    def wrap(fn):
        HANDLERS[event_type] = fn
        return fn
    return wrap


def flag_obligations(db: Session, obligations, reason: str, ev: Outbox | None = None) -> list[str]:
    """Kewajiban → REVIEW_REQUIRED, pemetaannya ikut ditandai, kontrolnya SOURCE_CHANGED, pemiliknya diberi tahu."""
    from app.compliance.models import Control, ObligationControlMap
    flagged = []
    for ob in obligations:
        if ob.state not in ("ACTIVE", "PENDING_EFFECTIVE", "VALIDATED"):
            continue
        audit(db, None, "OBLIGATION_REVIEW_REQUIRED", "obligation", ob.id, before={"state": ob.state},
              after={"state": "REVIEW_REQUIRED", "reason": reason}, triggering_event_id=ev.id if ev else None)
        ob.state = "REVIEW_REQUIRED"
        flagged.append(str(ob.id))
        for m in db.scalars(select(ObligationControlMap).where(ObligationControlMap.obligation_id == ob.id,
                                                               ObligationControlMap.state == "CONFIRMED")):
            m.state = "REVIEW_REQUIRED"
            db.get(Control, m.control_id).source_changed = True
        notify(db, [ob.owner_id], "OBLIGATION_REVIEW_REQUIRED", "Kewajiban Anda perlu ditinjau ulang",
               f"{reason}: {(ob.plain_language_summary or ob.original_text)[:300]}", link=f"kewajiban/{ob.id}",
               object_type="obligation", object_id=ob.id, dedupe_key=f"obrev:{ob.id}:{ev.id if ev else reason}")
    return flagged


def _obligations_of_document(db: Session, document_id, provision_version_ids=None):
    from app.compliance.models import Obligation
    from app.corpus.models import DocumentVersion, ProvisionVersion
    pv = select(ProvisionVersion.id).join(DocumentVersion, DocumentVersion.id == ProvisionVersion.document_version_id)\
        .where(DocumentVersion.document_id == document_id)
    stmt = select(Obligation).where(Obligation.primary_citation_id.in_(pv))
    if provision_version_ids is not None:
        # pencabutan sebagian: cocokkan lewat identitas pasal agar versi lain dari pasal yang sama ikut tertandai
        prov = select(ProvisionVersion.provision_id).where(ProvisionVersion.id.in_(provision_version_ids))
        same = select(ProvisionVersion.id).where(ProvisionVersion.provision_id.in_(prov))
        stmt = stmt.where(Obligation.primary_citation_id.in_(same))
    return db.scalars(stmt).all()


def _flag_applicability(db: Session, document_id, reason: str, ev: Outbox) -> int:
    from app.compliance.models import ApplicabilityDecision
    from app.corpus.models import DocumentVersion
    n = 0
    for d in db.scalars(select(ApplicabilityDecision).join(
            DocumentVersion, DocumentVersion.id == ApplicabilityDecision.target_version_id).where(
            DocumentVersion.document_id == document_id, ApplicabilityDecision.state == "APPROVED")):
        d.state = "REVIEW_REQUIRED"
        audit(db, None, "APPLICABILITY_REVIEW_REQUIRED", "applicability_decision", d.id, after={"reason": reason},
              triggering_event_id=ev.id)
        n += 1
    return n


@on("DOCUMENT_VERSION_PUBLISHED")
def _version_published(db, p, ev):
    notify_role(db, "applicability", "C", "VERSION_PUBLISHED", f"Versi baru terbit: {p['document']} v{p['version_number']}",
                "Nilai keberlakuannya untuk organisasi.", link="keberlakuan", object_type="document_version",
                object_id=p["version_id"], dedupe_key=f"pub:{p['version_id']}")


@on("DOCUMENT_STATUS_CHANGED")
def _status_changed(db, p, ev):
    if p["status"] not in ("REVOKED", "SUPERSEDED", "SUPERSEDED_WITH_TRANSITION", "PARTIALLY_REVOKED", "UNKNOWN"):
        return
    reason = f"Status {p['document']} menjadi {p['status']}"
    affected = p.get("affected_provision_version_ids") if p["status"] == "PARTIALLY_REVOKED" else None
    flagged = flag_obligations(db, _obligations_of_document(db, p["document_id"], affected or None), reason, ev)
    n = _flag_applicability(db, p["document_id"], reason, ev)
    if flagged or n:
        notify_role(db, "obligation", "C", "DOCUMENT_STATUS_CHANGED", reason,
                    f"{len(flagged)} kewajiban dan {n} keputusan keberlakuan ditandai untuk ditinjau.", link="kewajiban",
                    object_type="document", object_id=p["document_id"], dedupe_key=f"status:{ev.id}")


@on("RELATIONSHIP_CONFIRMED")
def _relationship_confirmed(db, p, ev):
    if p.get("changes_status"):
        _flag_applicability(db, p["target_document_id"], f"Relasi {p['relation_type']} terkonfirmasi", ev)


@on("CHANGE_MATERIALITY_CONFIRMED")
def _change_confirmed(db, p, ev):
    from app.compliance.models import Control, Obligation
    s = p.get("impact_surface") or {}
    obs = db.scalars(select(Obligation).where(Obligation.id.in_(s.get("obligation_ids") or []))).all()
    flag_obligations(db, obs, "Pasal sumber berubah material", ev)  # tidak melakukan apa-apa bila sudah ditandai
    owners = {o.owner_id for o in obs} | set(db.scalars(select(Control.owner_id).where(
        Control.id.in_(s.get("control_ids") or []))))
    notify(db, owners, "CHANGE_MATERIAL", "Perubahan material pada peraturan sumber",
           "Kewajiban atau kontrol Anda terdampak dan perlu ditinjau.", link="kewajiban", object_type="change",
           object_id=p["change_id"], dedupe_key=f"chg:{p['change_id']}")
    notify_role(db, "applicability", "C", "CHANGE_MATERIAL", "Dampak perubahan perlu dikonfirmasi",
                f"{len(obs)} kewajiban ditandai untuk ditinjau.", link="tenggat", object_type="change",
                object_id=p["change_id"], dedupe_key=f"chg-ack:{p['change_id']}")


@on("VERSION_WITHDRAWN")
def _version_withdrawn(db, p, ev):
    notify_role(db, "obligation", "C", "VERSION_WITHDRAWN", f"Versi ditarik: {p['document']} v{p['version_number']}",
                "Objek yang menyitasinya ditandai; penerbitan laporan diblokir sampai ditinjau.", link="kewajiban",
                object_type="document_version", object_id=p["version_id"], dedupe_key=f"wd:{p['version_id']}")


@on("PROVISION_TEXT_CONFIRMED")
def _text_confirmed(db, p, ev):
    if p.get("remaining") == 0:
        notify_role(db, "document_version", "C", "TEXT_CONFIRMED", f"Teks OCR {p['document']} selesai dikonfirmasi",
                    "Versi sudah dapat diterbitkan dan diekstrak.", link="regulasi", object_type="document_version",
                    object_id=p["version_id"], dedupe_key=f"ocr:{p['version_id']}")


@on("OBLIGATION_ACTIVATED")
def _obligation_activated(db, p, ev):
    from app.compliance.deadlines import generate_for
    from app.compliance.models import Obligation
    ob = db.get(Obligation, p["obligation_id"])
    if ob and ob.state == "ACTIVE":
        generate_for(db, ob)
        notify(db, [ob.owner_id], "OBLIGATION_ACTIVATED", "Kewajiban Anda sudah aktif",
               (ob.plain_language_summary or "")[:300], link=f"kewajiban/{ob.id}", object_type="obligation",
               object_id=ob.id, dedupe_key=f"obact:{ob.id}")


@on("APPLICABILITY_APPROVED")
def _applicability_approved(db, p, ev):
    if p["decision_value"] in ("APPLICABLE", "PARTIALLY_APPLICABLE"):
        notify_role(db, "obligation", "C", "APPLICABILITY_APPROVED", f"Keberlakuan disetujui: {p['document']}",
                    "Kewajiban dari peraturan ini sudah dapat disusun.", link="kewajiban",
                    object_type="applicability_decision", object_id=p["decision_id"], dedupe_key=f"app:{p['decision_id']}")


@on("IMPACT_ACKNOWLEDGED")
def _impact_acknowledged(db, p, ev):
    from app.corpus.models import Change
    c = db.get(Change, p["change_id"])
    if c:
        notify(db, [c.validated_by, c.confirmed_by], "IMPACT_ACKNOWLEDGED", "Dampak perubahan sudah dikonfirmasi",
               p.get("note") or "", link="perubahan", object_type="change", object_id=c.id, dedupe_key=f"ack:{ev.id}")


def process_outbox(db: Session, limit: int = 50) -> int:
    """Sampaikan event tertunda. Event yang gagal dicoba lagi (maks. 10 kali) tanpa menahan event lain."""
    done = 0
    ids = db.scalars(select(Outbox.id).where(Outbox.delivered_at.is_(None), Outbox.attempts < MAX_ATTEMPTS)
                     .order_by(Outbox.occurred_at).limit(limit)).all()
    for eid in ids:
        ev = db.scalar(select(Outbox).where(Outbox.id == eid, Outbox.delivered_at.is_(None)).with_for_update(skip_locked=True))
        if ev is None:
            continue
        ev.attempts += 1
        try:
            with db.begin_nested():
                fn = HANDLERS.get(ev.event_type)
                if fn:
                    fn(db, ev.payload, ev)
                db.flush()
            ev.delivered_at = datetime.now(timezone.utc)
            done += 1
        except Exception:  # noqa: BLE001
            log.exception("Event %s (%s) gagal pada percobaan %s", ev.event_type, ev.id, ev.attempts)
        db.commit()
    return done


def deliver_pending() -> int:
    from app.shared.database import SessionLocal
    try:
        with SessionLocal() as db:
            return process_outbox(db)
    except Exception:  # noqa: BLE001 - kegagalan penyampaian tidak boleh menggagalkan permintaan yang sudah tersimpan
        log.exception("Penyampaian event gagal; worker akan mencoba lagi")
        return 0


def acknowledge_impact(db: Session, change_id: uuid.UUID, user: AppUser, note: str) -> None:
    publish(db, "IMPACT_ACKNOWLEDGED", {"change_id": str(change_id), "note": note}, user)
    audit(db, user.id, "IMPACT_ACKNOWLEDGED", "change", change_id, after={"note": note})
