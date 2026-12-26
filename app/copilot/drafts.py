"""Draf Copilot (slide 17) tanpa LLM: disusun dari pasal terbit, selalu bersitasi, tidak mengubah rekaman."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.compliance.models import Obligation
from app.corpus.models import Document, DocumentVersion, Provision, ProvisionVersion
from app.platform.governance import audit
from app.platform.permissions import allows, own_only
from app.shared.errors import AppError

KINDS = {"summary", "compare", "obligations", "impact", "memo", "questions", "remediation"}
NEEDS_OBLIGATION = {"obligations", "impact", "memo", "questions", "remediation"}


def _provisions(db: Session, version_id) -> dict:
    rows = db.execute(select(Provision.number_label, ProvisionVersion.id, ProvisionVersion.text)
                      .join(Provision, Provision.id == ProvisionVersion.provision_id)
                      .where(ProvisionVersion.document_version_id == version_id)).all()
    return {r[0]: (r[1], r[2]) for r in rows}


def make_draft(db: Session, kind: str, number: str, user) -> dict:
    if kind not in KINDS:
        raise AppError(422, "VALIDATION_ERROR", "Jenis draf tidak dikenal", {"field": "kind"})
    if kind in NEEDS_OBLIGATION and (not allows(user, "obligation", "R") or own_only(user, "obligation")):
        raise AppError(403, "FORBIDDEN", "Peran Anda tidak berwenang membaca kewajiban")
    doc = db.scalar(select(Document).where(Document.canonical_number == number))
    versions = [] if not doc or doc.status == "REVOKED" and kind != "compare" else db.scalars(
        select(DocumentVersion).where(DocumentVersion.document_id == doc.id, DocumentVersion.state == "PUBLISHED")
        .order_by(DocumentVersion.version_number.desc())).all()
    if not versions:
        raise AppError(404, "INSUFFICIENT_BASIS", "Tidak ada versi terbit yang berlaku untuk nomor tersebut")
    new = _provisions(db, versions[0].id)
    cite = lambda label: f"[{number} {label}, versi {versions[0].version_number}]"
    lines = [f"DRAF — {number}: {doc.title_id} (status {doc.status})"]

    if kind == "summary":
        lines += [f"- {cite(k)} {t[:200]}" for k, (_, t) in new.items()]
    elif kind == "compare":
        if len(versions) < 2:
            raise AppError(409, "INSUFFICIENT_BASIS", "Perbandingan memerlukan minimal dua versi terbit")
        old = _provisions(db, versions[1].id)
        lines.append(f"Versi {versions[1].version_number} → {versions[0].version_number}")
        lines += [f"- DITAMBAH {cite(k)}: {new[k][1]}" for k in new if k not in old]
        lines += [f"- DIHAPUS {k}: {old[k][1]}" for k in old if k not in new]
        lines += [f"- DIUBAH {cite(k)}\n  sebelum: {old[k][1]}\n  sesudah: {new[k][1]}"
                  for k in new if k in old and new[k][1] != old[k][1]]
    else:
        # kewajiban dari semua versi terbit, agar yang masih menunjuk pasal lama tidak hilang
        labels = {pid: (k, v.version_number) for v in versions for k, (pid, _) in _provisions(db, v.id).items()}
        obs = db.scalars(select(Obligation).where(Obligation.primary_citation_id.in_(list(labels)),
                                                  Obligation.state == "ACTIVE")).all()
        if not obs:
            raise AppError(404, "INSUFFICIENT_BASIS", "Belum ada kewajiban yang disetujui untuk regulasi ini")
        head = {"obligations": "Kewajiban yang disetujui", "impact": "Dampak awal: tinjau kontrol dan bukti berikut",
                "memo": "Memo kepatuhan — kewajiban yang perlu dipenuhi", "questions": "Pertanyaan asesmen",
                "remediation": "Bila ada gap, pertimbangkan tindakan berikut"}[kind]
        lines.append(head)
        for o in obs:
            label, ver = labels[o.primary_citation_id]
            what = o.plain_language_summary or o.original_text
            ev = o.required_evidence or "bukti pelaksanaan"
            body = {"questions": f"Apakah kewajiban ini dijalankan: {what}? Tunjukkan {ev}. Tenggat: {o.deadline_expression or '-'}.",
                    "remediation": f"{what} — tetapkan pemilik, perbaiki kontrol, kumpulkan {ev}, lalu verifikasi.",
                    "impact": f"{what} — bukti: {ev}; frekuensi: {o.frequency or '-'}."}.get(kind, what)
            lines.append(f"- [{number} {label}, versi {ver}] {body}")

    lines.append("\nDraf untuk ditinjau manusia; bukan nasihat hukum atau keputusan kepatuhan.")
    audit(db, user.id, "COPILOT_DRAFT_GENERATED", "document", doc.id, after={"kind": kind})
    db.commit()
    return {"text": "\n".join(lines)}