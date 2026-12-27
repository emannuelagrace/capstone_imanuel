import hashlib
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.compliance.models import Control, Finding, Obligation, ObligationControlMap
from app.shared.errors import AppError
from app.platform.config_service import get_value, window_days
from app.shared.vocabularies import GAP_SEVERITY, FindingSource, ObligationState
from app.compliance import status as cs

DISCLAIMER_VERSION = "2026-10-v1"
DISCLAIMER_TEMPLATE = (
    "Keluaran ini adalah draf hasil generasi, bukan nasihat hukum. Platform ini menstrukturkan teks peraturan yang "
    "tersedia untuk publik menjadi rekaman kepatuhan. Platform ini tidak memberikan nasihat hukum, tidak menggantikan "
    "profesional hukum atau kepatuhan, dan tidak membuat keputusan kepatuhan secara otonom. Platform ini tidak "
    "menyampaikan apa pun kepada regulator mana pun. Konten yang ditandai sebagai hasil generasi didraf oleh model AI "
    "dari ketentuan yang disitasi dan memerlukan validasi manusia. Indikasi dampak hanyalah indikasi, bukan kesimpulan "
    "hukum. Keluaran ini didasarkan pada korpus terkurasi berisi {n} dokumen publik dari {sources}, yang diambil pada "
    "{date}. Keluaran ini tidak merepresentasikan cakupan peraturan Indonesia secara lengkap, dan kemutakhiran, "
    "kelengkapan, serta penafsiran hukum atas setiap ketentuan yang disitasi di sini tidak dijamin. Seluruh keputusan "
    "yang dicatat dalam platform ini dibuat oleh individu-individu yang namanya ditampilkan. Rujuklah teks peraturan "
    "asli dan konsultan hukum yang berkualifikasi sebelum mengambil tindakan."
)
OPEN_FINDING_STATES = ("OPEN", "ACTION_PLANNED", "IN_REMEDIATION", "PENDING_CLOSURE_VALIDATION", "REVIEW_REQUIRED")


def find_gaps(db: Session) -> list[Obligation]:
    approved = (select(ObligationControlMap.obligation_id).join(Control, Control.id == ObligationControlMap.control_id)
                .where(Control.review_state == "APPROVED", Control.lifecycle_state != "RETIRED",
                       ObligationControlMap.state != "RETIRED"))
    stmt = select(Obligation).where(Obligation.state == ObligationState.ACTIVE.value, Obligation.id.not_in(approved))
    return list(db.scalars(stmt))



def scan_gaps_create_findings(db: Session, raised_by=None) -> list[Finding]:
    """FR-EVR-004: kesenjangan cakupan → temuan otomatis (tidak menduplikasi temuan yang masih terbuka)."""
    created = []
    for ob in find_gaps(db):
        exists = db.scalar(select(Finding.id).where(Finding.obligation_id == ob.id, Finding.kind == "COMPLIANCE_GAP",
                                                    Finding.state.in_(OPEN_FINDING_STATES)))
        if exists:
            continue
        summary, severity = (ob.plain_language_summary or ob.original_text)[:200], GAP_SEVERITY[ob.materiality]
        f = Finding(obligation_id=ob.id, kind="COMPLIANCE_GAP", source_type=FindingSource.COVERAGE_GAP.value,
                    severity=severity, title=f"Kewajiban tanpa kontrol: {summary[:90]}{'…' if len(summary) > 90 else ''}",
                    description=f"Kewajiban aktif tanpa kontrol: {summary}", owner_id=ob.owner_id,
                    raised_by=raised_by, target_closure_date=date.today() + timedelta(days=window_days(db, severity)))
        db.add(f)
        created.append(f)
    db.flush()
    return created


def verify_report_traceability(db: Session, obligation_ids: list[str] | None = None) -> dict:
    """DRR-08/DRR-11: periksa setiap kewajiban dalam lingkup laporan; gagal = laporan tidak dibuat/diterbitkan.
    Mengembalikan ringkasan pemeriksaan yang disimpan di laporan (bukan sekadar tanda 'true')."""
    scope = "AND (CAST(:ids AS uuid[]) IS NULL OR o.id = ANY(CAST(:ids AS uuid[])))"
    p = {"ids": obligation_ids}
    checked = db.execute(text(f"SELECT count(*) FROM compliance.obligation o WHERE o.state = 'ACTIVE' {scope}"), p).scalar() or 0
    orphans = db.execute(text(f"""
        SELECT o.id FROM compliance.obligation o
        LEFT JOIN corpus.provision_version pv ON pv.id = o.primary_citation_id
        LEFT JOIN corpus.document_version dv ON dv.id = pv.document_version_id
        WHERE (pv.id IS NULL OR dv.id IS NULL) {scope}"""), p).fetchall()
    if orphans:
        raise AppError(422, "REPORT_TRACEABILITY_CHECK_FAILED",
                       f"{len(orphans)} kewajiban tanpa sitasi valid: {', '.join(str(o.id) for o in orphans[:5])}")

    def docs(cond: str) -> list[str]:
        return [r[0] for r in db.execute(text(f"""
            SELECT DISTINCT d.canonical_number FROM compliance.obligation o
            JOIN corpus.provision_version pv ON pv.id = o.primary_citation_id
            JOIN corpus.document_version dv ON dv.id = pv.document_version_id
            JOIN corpus.document d ON d.id = dv.document_id
            WHERE o.state = 'ACTIVE' AND {cond} {scope} ORDER BY 1"""), p).all()]
    for cond, code, what in (("d.status = 'UNKNOWN'", "REPORT_SCOPE_UNKNOWN_DOCUMENT", "dokumen berstatus UNKNOWN"),
                             ("dv.state = 'WITHDRAWN'", "VERSION_WITHDRAWN", "versi yang sudah ditarik"),
                             ("d.unverified_source", "UNVERIFIED_SOURCE", "dokumen dari sumber yang belum terverifikasi")):
        bad = docs(cond)
        if bad:
            raise AppError(422 if code != "VERSION_WITHDRAWN" else 409, code, f"Lingkup laporan memuat {what}: {', '.join(bad)}")
    return {"passed": True, "obligations_checked": int(checked), "checked_at": datetime.now(timezone.utc).isoformat(),
            "checks": ["SITASI_TERESOLUSI", "BUKAN_VERSI_DITARIK", "STATUS_DOKUMEN_DIKETAHUI", "SUMBER_TERVERIFIKASI"]}


class Scope:
    """Lingkup angka: seluruh organisasi (kosong), milik satu pemilik, atau peraturan tertentu."""

    def __init__(self, db: Session, owner_id=None, document_ids: list[str] | None = None):
        self.active = owner_id is not None or bool(document_ids)
        self.owner = str(owner_id) if owner_id else None
        if owner_id:
            self.obs = _ids(db, "SELECT id FROM compliance.obligation WHERE owner_id = :o", o=owner_id)
            self.ctl = _ids(db, "SELECT id FROM compliance.control WHERE owner_id = :o", o=owner_id)
        elif document_ids:
            self.obs = _ids(db, """SELECT o.id FROM compliance.obligation o JOIN corpus.provision_version pv ON pv.id = o.primary_citation_id
                JOIN corpus.document_version dv ON dv.id = pv.document_version_id WHERE dv.document_id = ANY(CAST(:d AS uuid[]))""", d=document_ids)
            self.ctl = _ids(db, "SELECT DISTINCT control_id FROM compliance.obligation_control_map WHERE obligation_id = ANY(CAST(:o AS uuid[]))", o=self.obs)
        else:
            self.obs = self.ctl = None
        self.params = {"s_obs": self.obs, "s_ctl": self.ctl, "s_me": self.owner} if self.active else {}

    def ob(self, a: str = "") -> str:
        return f" AND {a}id = ANY(CAST(:s_obs AS uuid[]))" if self.active else ""

    def control(self, col: str = "id") -> str:
        return f" AND {col} = ANY(CAST(:s_ctl AS uuid[]))" if self.active else ""

    def finding(self, a: str = "") -> str:
        mine = f" OR {a}owner_id = CAST(:s_me AS uuid)" if self.owner else ""
        return (f" AND ({a}obligation_id = ANY(CAST(:s_obs AS uuid[])) OR {a}control_id = ANY(CAST(:s_ctl AS uuid[])){mine})"
                if self.active else "")

    def action(self, a: str = "") -> str:
        if not self.active:
            return ""
        if self.owner:
            return f" AND {a}owner_id = CAST(:s_me AS uuid)"
        return f" AND {a}finding_id IN (SELECT id FROM compliance.finding WHERE true{self.finding()})"


def _ids(db: Session, sql: str, **params) -> list[str]:
    return [str(r[0]) for r in db.execute(text(sql), params).all()]


# Asesmen terakhir yang sudah SIGNED_OFF per kontrol
LATEST_SIGNED = """(SELECT a.operating_result FROM compliance.assessment a WHERE a.control_id = m.control_id
                    AND a.state = 'SIGNED_OFF' ORDER BY a.assessed_at DESC LIMIT 1)"""


def dashboard_metrics(db: Session, scope: Scope | None = None) -> dict:
    """FRD §14: setiap angka dapat ditelusuri (drill), menyatakan as-at, pembilang & penyebut; AI_DRAFT dikecualikan."""
    s = scope or Scope(db)
    P = s.params
    q = lambda sql, **p: db.execute(text(sql), {**P, **p}).scalar() or 0  # noqa: E731
    today = date.today()
    active_ids = _ids(db, "SELECT id FROM compliance.obligation WHERE state='ACTIVE'" + s.ob(), **P)
    keep = set(active_ids)
    st = {k: v for k, v in cs.obligation_statuses(db).items() if k in keep}
    covered_ids = sorted(k for k, v in st.items() if not v.get("coverage_gap"))
    effective_ids = sorted(k for k, v in st.items() if v["status"] == cs.COMPLIANT)
    status_counts = cs.counts(st)
    gap_ids = sorted(set(active_ids) - set(covered_ids))
    partial_ids = sorted(set(covered_ids) - set(effective_ids))
    states = {k: v for k, v in db.execute(text(f"SELECT state, count(*) FROM compliance.obligation WHERE true{s.ob()} GROUP BY state"), P).all()}
    validated_states = {k: v for k, v in states.items() if k not in ("AI_DRAFT", "IN_VALIDATION")}

    open_finding_ids = _ids(db, "SELECT id FROM compliance.finding WHERE state = ANY(:s)" + s.finding(), **P, s=list(OPEN_FINDING_STATES))
    by_sev = {s: 0 for s in ("CRITICAL", "HIGH", "MEDIUM", "LOW")}
    by_sev.update(dict(db.execute(text(f"""SELECT severity, count(*) FROM compliance.finding
        WHERE state = ANY(:s){s.finding()} GROUP BY severity"""), {**P, "s": list(OPEN_FINDING_STATES)}).all()))
    finding_states = dict(db.execute(text(f"SELECT state, count(*) FROM compliance.finding WHERE true{s.finding()} GROUP BY state"), P).all())
    overdue_action_ids = _ids(db, """SELECT id FROM compliance.remediation_action
        WHERE state IN ('OPEN','IN_PROGRESS') AND due_date < :t""" + s.action(), **P, t=today)
    overdue_finding_ids = _ids(db, """SELECT id FROM compliance.finding
        WHERE state = ANY(:s) AND target_closure_date < :t""" + s.finding(), **P, s=list(OPEN_FINDING_STATES), t=today)
    review_required_ids = _ids(db, "SELECT id FROM compliance.obligation WHERE state='REVIEW_REQUIRED'" + s.ob(), **P)
    assess_states = dict(db.execute(text(f"SELECT state, count(*) FROM compliance.assessment WHERE true{s.control('control_id')} GROUP BY state"), P).all())
    latest_results = dict(db.execute(text(f"""
        SELECT r, count(*) FROM (
          SELECT DISTINCT ON (control_id) control_id, operating_result AS r FROM compliance.assessment
          WHERE state='SIGNED_OFF'{s.control('control_id')} ORDER BY control_id, assessed_at DESC) t GROUP BY r"""), P).all())
    controls_total = q("SELECT count(*) FROM compliance.control WHERE lifecycle_state <> 'RETIRED'" + s.control())
    controls_no_owner = _ids(db, "SELECT id FROM compliance.control WHERE owner_id IS NULL AND lifecycle_state <> 'RETIRED'" + s.control(), **P)
    obligations_no_owner = _ids(db, """SELECT id FROM compliance.obligation WHERE state='ACTIVE'
        AND (owner_id IS NULL OR flags @> '["OWNER_VACANT"]')""" + s.ob(), **P)
    unparsed_deadlines = _ids(db, """SELECT id FROM compliance.obligation WHERE state='ACTIVE' AND flags @> '["DEADLINE_UNPARSED"]'""" + s.ob(), **P)
    occ = dict(db.execute(text(f"""SELECT status, count(*) FROM compliance.obligation_occurrence WHERE status IN ('DUE','OVERDUE')
        {" AND obligation_id = ANY(CAST(:s_obs AS uuid[]))" if s.active else ""} GROUP BY status"""), P).all())
    ev_overdue = q("SELECT count(*) FROM compliance.evidence_request WHERE state='REQUESTED' AND due_date < current_date" + s.control("control_id"))
    evidence_pending = q("SELECT count(*) FROM compliance.evidence WHERE state='SUBMITTED'" + s.control("control_id"))
    accepted_risk_overdue = _ids(db, """SELECT id FROM compliance.finding
        WHERE state='RISK_ACCEPTED' AND risk_review_date < :t""" + s.finding(), **P, t=today)

    material_gaps = [dict(r._mapping) for r in db.execute(text("""
        SELECT o.id::text AS obligation_id, o.plain_language_summary AS summary, u.username AS owner,
               d.canonical_number, p.number_label, (current_date - o.created_at::date) AS age_days
        FROM compliance.obligation o
        JOIN corpus.provision_version pv ON pv.id = o.primary_citation_id
        JOIN corpus.provision p ON p.id = pv.provision_id
        JOIN corpus.document_version dv ON dv.id = pv.document_version_id
        JOIN corpus.document d ON d.id = dv.document_id
        LEFT JOIN platform.app_user u ON u.id = o.owner_id
        WHERE o.id = ANY(CAST(:ids AS uuid[])) ORDER BY o.created_at"""), {"ids": gap_ids}).all()]
    upcoming = [dict(r._mapping) for r in db.execute(text(f"""
        SELECT r.id::text AS action_id, r.finding_id::text AS finding_id, r.description, r.due_date::text AS due_date,
               r.state, u.username AS owner, f.severity, (r.due_date < current_date) AS overdue
        FROM compliance.remediation_action r
        JOIN compliance.finding f ON f.id = r.finding_id
        LEFT JOIN platform.app_user u ON u.id = r.owner_id
        WHERE r.state IN ('OPEN','IN_PROGRESS') AND r.due_date <= current_date + 30{s.action("r.")}
        ORDER BY r.due_date LIMIT 20"""), P).all()]
    corpus = dict(db.execute(text("SELECT status, count(*) FROM corpus.document GROUP BY status")).all())
    corpus_by_source = dict(db.execute(text("""SELECT s.name, count(d.id) FROM corpus.regulatory_source s
        LEFT JOIN corpus.document d ON d.source_id = s.id GROUP BY s.name""")).all())
    sla = int(get_value(db, "change.review_sla_days"))
    change_states = dict(db.execute(text("SELECT review_state, count(*) FROM corpus.change GROUP BY review_state")).all())
    changes_over_sla = _ids(db, """SELECT c.id FROM corpus.change c JOIN corpus.change_set cs ON cs.id = c.change_set_id
        WHERE c.review_state IN ('DETECTED','IN_REVIEW','ESCALATED') AND cs.created_at < now() - make_interval(days => :d)""", d=sla)
    appl_states = dict(db.execute(text("SELECT state, count(*) FROM compliance.applicability_decision GROUP BY state")).all())

    active, effective = len(active_ids), len(effective_ids)
    return {
        "as_at": datetime.now(timezone.utc).isoformat(),
        "active_obligations": active, "with_control": len(covered_ids), "with_effective_control": effective,
        "gaps": len(gap_ids), "partial_coverage": len(partial_ids),
        "open_findings": len(open_finding_ids),
        "compliance_score_percent": round(100 * effective / active, 1) if active else 0.0,
        "compliance_score": {"numerator": effective, "denominator": active,
                             "basis": "kewajiban ACTIVE dengan kontrol yang asesmen terakhirnya SIGNED_OFF & EFFECTIVE"},
        "compliance_status_counts": status_counts,
        "obligations_by_state": states, "validated_obligations_by_state": validated_states,
        "excluded_ai_draft": states.get("AI_DRAFT", 0),
        "findings_by_severity": by_sev, "findings_by_state": finding_states,
        "risk_accepted": finding_states.get("RISK_ACCEPTED", 0),
        "overdue_actions": len(overdue_action_ids), "overdue_findings": len(overdue_finding_ids),
        "review_required": len(review_required_ids),
        "assessments_by_state": assess_states, "latest_signed_results": latest_results,
        "assessments_pending_signoff": assess_states.get("PENDING_SIGNOFF", 0),
        "evidence_pending_review": evidence_pending,
        "controls_total": controls_total, "controls_without_owner": len(controls_no_owner),
        "obligations_without_owner": len(obligations_no_owner),
        "accepted_risk_review_overdue": len(accepted_risk_overdue),
        "unparsed_deadlines": len(unparsed_deadlines), "occurrences_due": int(occ.get("DUE", 0)),
        "occurrences_overdue": int(occ.get("OVERDUE", 0)), "evidence_requests_overdue": int(ev_overdue),
        "scope": "OWN" if s.owner else "DOCUMENTS" if s.active else "ORGANISATION",
        "material_gaps": material_gaps, "upcoming_deadlines": upcoming, "corpus_by_status": corpus,
        "corpus_by_source": corpus_by_source, "change_review_states": change_states,
        "changes_pending_review": sum(change_states.get(k, 0) for k in ("DETECTED", "IN_REVIEW", "ESCALATED")),
        "changes_pending_confirmation": change_states.get("VALIDATED", 0), "changes_over_sla": len(changes_over_sla),
        "change_review_sla_days": sla, "applicability_by_state": appl_states,
        "applicability_pending": appl_states.get("PENDING_APPROVAL", 0) + appl_states.get("PENDING_LEGAL", 0),
        "applicability_review_required": appl_states.get("REVIEW_REQUIRED", 0),
        "drill": {
                    "non_compliant": [k for k, v in st.items() if v["status"] == cs.NON_COMPLIANT],
                  "insufficient_evidence": [k for k, v in st.items() if v["status"] == cs.INSUFFICIENT_EVIDENCE],
                  "gaps": gap_ids, "partial_coverage": partial_ids, "effective": effective_ids,
                  "open_findings": open_finding_ids, "overdue_actions": overdue_action_ids,
                  "overdue_findings": overdue_finding_ids, "review_required": review_required_ids,
                  "obligations_without_owner": obligations_no_owner, "unparsed_deadlines": unparsed_deadlines,
                  "controls_without_owner": controls_no_owner, "accepted_risk_review_overdue": accepted_risk_overdue,
                  "changes_over_sla": changes_over_sla},
    }


def corpus_basis(db: Session) -> dict:
    by_source = [dict(r._mapping) for r in db.execute(text("""
        SELECT s.name AS source, count(d.id) AS documents FROM corpus.regulatory_source s
        LEFT JOIN corpus.document d ON d.source_id = s.id GROUP BY s.name ORDER BY s.name""")).all()]
    n = sum(r["documents"] for r in by_source)
    return {"documents_total": n, "by_source": by_source,
            "sources": ", ".join(r["source"] for r in by_source if r["documents"]) or "-",
            "retrieved_at": date.today().isoformat(),
            "completeness_statement": f"Korpus terkurasi {n} dokumen; bukan cakupan regulasi Indonesia yang lengkap.",
            "quality_warnings": _corpus_warnings(db, n)}


def _corpus_warnings(db: Session, n: int) -> list[str]:
    syn, unv = db.execute(text("""SELECT count(*) FILTER (WHERE is_synthetic), count(*) FILTER (WHERE unverified_source)
        FROM corpus.document""")).one()
    out = []
    if syn:
        out.append(f"{syn} dari {n} dokumen bersifat SINTETIS untuk demonstrasi, bukan teks resmi")
    if n < 30:
        out.append(f"Korpus baru berisi {n} dokumen; target minimum 30 dokumen resmi")
    if unv:
        out.append(f"{unv} dokumen berasal dari sumber yang belum terverifikasi")
    return out


def disclaimer(basis: dict) -> str:
    return DISCLAIMER_TEMPLATE.format(n=basis["documents_total"], sources=basis["sources"], date=basis["retrieved_at"])


DISCLAIMER_TEMPLATE_EN = (
    "This output is a generated draft and not legal advice. The platform structures publicly available regulatory text into "
    "compliance records. It does not give legal advice, does not replace legal or compliance professionals, and does not make "
    "compliance decisions autonomously. It does not submit anything to any regulator. Content marked as generated was drafted by an "
    "AI model from the cited provisions and requires human validation. Impact indications are indications only, not legal "
    "conclusions. This output is based on a curated corpus of {n} documents from {sources}, retrieved on {date}. It does not "
    "represent complete coverage of Indonesian regulation, and the currency, completeness, and legal interpretation of any cited "
    "provision are not guaranteed. All decisions recorded here were made by the named individuals. Refer to the original Indonesian "
    "regulatory text and qualified legal counsel before acting."
)


def disclaimer_en(basis: dict) -> str:
    return DISCLAIMER_TEMPLATE_EN.format(n=basis["documents_total"], sources=basis["sources"], date=basis["retrieved_at"])


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()
