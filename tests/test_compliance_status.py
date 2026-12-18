from app.compliance import status as S
from app.shared.database import SessionLocal
from app.agent import pipeline as PL


def test_control_status_matrix():
    E, P, I = "EFFECTIVE", "PARTIALLY_EFFECTIVE", "INEFFECTIVE"
    assert S.control_status(E, E, 1) == S.COMPLIANT
    assert S.control_status(I, E, 1) == S.NON_COMPLIANT
    assert S.control_status(E, I, 1) == S.NON_COMPLIANT
    assert S.control_status(E, P, 1) == S.PARTIALLY_COMPLIANT
    assert S.control_status(E, E, 0) == S.INSUFFICIENT_EVIDENCE
    assert S.control_status(None, None, 2) == S.NOT_ASSESSED


def test_aggregate():
    assert S.aggregate([S.COMPLIANT, S.NON_COMPLIANT]) == S.NON_COMPLIANT
    assert S.aggregate([]) == S.NOT_ASSESSED


def test_sql_runs():
    db = SessionLocal()
    try:
        assert S.COMPLIANT in S.summary(db)
    finally:
        db.close()

def test_marker_variants():
    for s in ["Penyelenggara berkewajiban melapor", "Dilarang menyimpan data",
              "paling lambat 14 hari", "tidak boleh menawarkan produk"]:
        assert PL.MARKER.search(s), s
    assert not PL.MARKER.search("Pasal ini mengatur definisi umum")


def test_evidence_text_plain():
    assert "laporan" in PL._evidence_text("Bukti laporan terkirim".encode(), "a.txt")
    assert PL._evidence_text(b"\x00\x01rusak", "a.pdf") == ""