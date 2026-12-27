"""Status kepatuhan per kewajiban (PDF slide 15): enam status, dua dimensi (desain + operasi)."""
from sqlalchemy import text
from sqlalchemy.orm import Session

COMPLIANT = "COMPLIANT"
PARTIALLY_COMPLIANT = "PARTIALLY_COMPLIANT"
NON_COMPLIANT = "NON_COMPLIANT"
NOT_APPLICABLE = "NOT_APPLICABLE"
NOT_ASSESSED = "NOT_ASSESSED"
INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"

# makin besar = makin buruk; status kewajiban = yang terburuk di antara kontrolnya
_SEVERITY = {COMPLIANT: 1, NOT_ASSESSED: 2, INSUFFICIENT_EVIDENCE: 3,
             PARTIALLY_COMPLIANT: 4, NON_COMPLIANT: 5}


def control_status(design, operating, accepted_evidence: int) -> str:
    if design is None and operating is None:
        return INSUFFICIENT_EVIDENCE if accepted_evidence == 0 else NOT_ASSESSED
    if accepted_evidence == 0:          # tanpa bukti = masalah tata kelola bukti, bukan pelanggaran
        return INSUFFICIENT_EVIDENCE
    if "INEFFECTIVE" in (design, operating):
        return NON_COMPLIANT
    if design == "EFFECTIVE" and operating in ("EFFECTIVE", "NOT_APPLICABLE"):
        return COMPLIANT
    if design in (None, "NOT_ASSESSED") and operating in (None, "NOT_TESTED"):
        return NOT_ASSESSED
    return PARTIALLY_COMPLIANT


def aggregate(statuses: list[str]) -> str:
    """COMPLIANT hanya bila SEMUA kontrol COMPLIANT. Tanpa kontrol = NOT_ASSESSED."""
    return max(statuses, key=_SEVERITY.__getitem__) if statuses else NOT_ASSESSED


_SQL = text("""
SELECT m.obligation_id::text AS obligation_id, c.id::text AS control_id,
       a.design_result, a.operating_result, m.coverage,
       (SELECT count(*) FROM compliance.evidence e
         WHERE e.state = 'ACCEPTED' AND (e.control_id = c.id OR e.id IN (
           SELECT cem.evidence_id FROM compliance.control_evidence_map cem WHERE cem.control_id = c.id))) AS accepted_evidence
FROM compliance.obligation o
JOIN compliance.obligation_control_map m ON m.obligation_id = o.id
JOIN compliance.control c ON c.id = m.control_id AND c.review_state = 'APPROVED' AND c.lifecycle_state <> 'RETIRED' AND m.state <> 'RETIRED'
LEFT JOIN LATERAL (
    SELECT design_result, operating_result FROM compliance.assessment
    WHERE control_id = c.id AND state = 'SIGNED_OFF'
    ORDER BY assessed_at DESC LIMIT 1) a ON TRUE
WHERE o.state = 'ACTIVE'
""")


def obligation_statuses(db: Session) -> dict[str, dict]:
    per: dict[str, list[dict]] = {}
    for r in db.execute(_SQL).mappings():
        st = control_status(r["design_result"], r["operating_result"], r["accepted_evidence"])
        if st == COMPLIANT and r["coverage"] == "PARTIAL":  # kontrol efektif tetapi hanya menutup sebagian kewajiban
            st = PARTIALLY_COMPLIANT
        per.setdefault(r["obligation_id"], []).append({"control_id": r["control_id"], "status": st})
    out = {oid: {"status": aggregate([c["status"] for c in cs]), "controls": cs} for oid, cs in per.items()}
    for (oid,) in db.execute(text("""SELECT o.id::text FROM compliance.obligation o
            WHERE o.state='ACTIVE' AND NOT EXISTS (
              SELECT 1 FROM compliance.obligation_control_map m
              JOIN compliance.control c ON c.id=m.control_id AND c.review_state='APPROVED' AND c.lifecycle_state <> 'RETIRED' AND m.state <> 'RETIRED'
              WHERE m.obligation_id=o.id)""")):
        out[oid] = {"status": NOT_ASSESSED, "controls": [], "coverage_gap": True}
    return out


def counts(statuses: dict[str, dict]) -> dict[str, int]:
    c = {s: 0 for s in _SEVERITY} | {NOT_APPLICABLE: 0}
    for v in statuses.values():
        c[v["status"]] += 1
    return c


def summary(db: Session) -> dict:
    return counts(obligation_statuses(db))