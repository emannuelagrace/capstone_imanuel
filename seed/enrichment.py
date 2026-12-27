"""Pelengkap data demo untuk struktur migrasi 022: profil tambahan, field kewajiban, kontrol, kepemilikan, kampanye, permintaan bukti.
Dipakai bersama oleh seed.run, seed.generate, dan seed.scale agar isinya seragam."""
from pathlib import Path

import yaml
from sqlalchemy import select

from app.compliance.models import (ApplicabilityCriterion, OrganisationProfile, OrganisationProfileVersion, OwnershipHistory)
from app.compliance.obligation_schema import RECIPIENT_REQUIRED, enrich

HERE = Path(__file__).parent
EVIDENCE = {"PELAPORAN": "Tanda terima penyampaian laporan", "NOTIFIKASI": "Salinan notifikasi beserta waktu kirim",
            "TATA_KELOLA": "Notulen rapat dan kebijakan yang ditetapkan", "KONTROL_OPERASIONAL": "Log pelaksanaan kontrol",
            "LARANGAN": "Hasil pemantauan kepatuhan larangan", "PENYIMPANAN_REKAMAN": "Daftar arsip dan masa simpannya",
            "PENGUNGKAPAN": "Tangkapan layar publikasi", "PERIZINAN": "Salinan surat izin atau persetujuan"}
LEVELS = {"CRITICAL": ("HIGH", "HIGH"), "HIGH": ("HIGH", "MEDIUM"), "MEDIUM": ("MEDIUM", "MEDIUM"), "LOW": ("LOW", "LOW")}


def ensure_profiles(db, new_id=None) -> list[OrganisationProfile]:
    """Profil bawaan + dua profil tambahan, masing-masing dengan versi awalnya. Idempoten."""
    specs = [(yaml.safe_load((HERE / "organisation.yaml").read_text(encoding="utf-8")), True)]
    specs += [(s, False) for s in yaml.safe_load((HERE / "organisations_extra.yaml").read_text(encoding="utf-8"))]
    out = []
    for spec, default in specs:
        p = db.scalar(select(OrganisationProfile).where(OrganisationProfile.organisation_name == spec["organisation_name"]))
        if p is None:
            has_default = db.scalar(select(OrganisationProfile.id).where(OrganisationProfile.is_default.is_(True)))
            p = OrganisationProfile(**({"id": new_id()} if new_id else {}), **spec, is_default=default and not has_default)
            db.add(p)
            db.flush()
        if not db.scalar(select(OrganisationProfileVersion.id).where(OrganisationProfileVersion.profile_id == p.id)):
            db.add(OrganisationProfileVersion(profile_id=p.id, version=p.version or 1, state="APPROVED", justification="Data awal",
                                              snapshot={k: getattr(p, k) for k in ("organisation_name", "entity_type", "licenses", "business_lines", "attributes")}))
        out.append(p)
    if not db.scalar(select(ApplicabilityCriterion.id).limit(1)):  # contoh kriteria; hasilnya tetap saran
        db.add(ApplicabilityCriterion(name="Memiliki izin jasa pembayaran", field="licenses", operator="CONTAINS_ANY", is_active=False,
                                      values=["PENYELENGGARA_JASA_PEMBAYARAN"], outcome="APPLICABLE", priority=50))
    db.flush()
    return out


def complete(ob, draft: dict, effective_date, rng, validated: bool) -> None:
    """Isi skema kewajiban dari bunyi pasal. Field yang ditetapkan manusia hanya diisi bila kewajibannya sudah divalidasi."""
    for k, v in enrich(draft, ob.original_text).items():
        setattr(ob, k, v)
    ob.regulated_entity, ob.prohibited_actions = draft.get("regulated_entity"), draft.get("prohibited_actions") or []
    ob.ai_original_snapshot, ob.effective_date = draft, effective_date
    if not validated:
        return
    ob.regulated_entity = ob.regulated_entity or "Bank Umum"
    ob.condition_text, ob.materiality = ob.condition_text or "ALWAYS", rng.choice(["HIGH", "HIGH", "MEDIUM", "MEDIUM", "LOW"])
    ob.frequency = ob.frequency or "CONTINUOUS"
    ob.deadline_type = ob.deadline_type or ("NONE" if not ob.deadline_expression else "PERIODIC" if ob.frequency not in ("CONTINUOUS", "EVENT_DRIVEN") else None)
    if ob.deadline_type is None:  # bunyi tenggat ada tetapi tidak terurai: tetap ditandai, tidak ditebak
        ob.deadline_type, ob.flags = "NONE", ["DEADLINE_UNPARSED"]
    ob.required_evidence = ob.required_evidence or EVIDENCE[ob.obligation_character]
    if ob.obligation_character in RECIPIENT_REQUIRED and not ob.reporting_recipient:
        ob.reporting_recipient = "Otoritas Jasa Keuangan"
    ob.last_editor_id = ob.validator_id


def own(db, kind: str, obj, assigned_by, approved_by, at) -> None:
    if obj.owner_id:
        db.add(OwnershipHistory(object_type=kind, object_id=obj.id, owner_id=obj.owner_id, assigned_by=assigned_by,
                                approved_by=approved_by, approved_at=at, acknowledged_at=at, effective_from=at))


def fill_risk(r, owner_id) -> None:
    r.likelihood, r.impact = LEVELS[r.severity]
    r.category, r.owner_id = r.category or "REGULATORY", owner_id


def fill_control(c, character: str) -> None:
    c.control_type, c.automation_level, c.frequency = c.control_type or "PREVENTIVE", c.automation_level or "MANUAL", c.frequency or "MONTHLY"
    c.expected_evidence_type = EVIDENCE.get(character, "Log pelaksanaan kontrol")
    c.responsible_function, c.lifecycle_state = c.responsible_function or "Unit pemilik proses", "ACTIVE" if c.owner_id else "DRAFT"
