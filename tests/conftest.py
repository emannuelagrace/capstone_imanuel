# ======================================================================================================
# DATABASE KHUSUS TES
# Tes otomatis membuat dokumen, kewajiban, laporan, dst. Agar data itu TIDAK ikut tampil di website demo,
# semua tes selalu dijalankan di database terpisah (bawaan: "rcip_test"), bukan di database website (rcip_db).
# Database tes dibuat, dimigrasi (alembic upgrade head), dan diisi akun demo (seed.run) secara otomatis.
# Nama lain bisa dipilih lewat variabel lingkungan TEST_DATABASE_NAME.
# Bagian ini HARUS berada sebelum `from app.main import app`, karena koneksi database dibuat saat app di-import.
# ======================================================================================================
import os

from sqlalchemy import create_engine, text
from sqlalchemy.engine import make_url

from app.shared.config import settings

_main_url = make_url(settings.DATABASE_URL)                          # database website, mis. .../rcip_db
_test_db = os.environ.get("TEST_DATABASE_NAME", "rcip_test")        # nama database tes
if _main_url.database == _test_db:
    raise RuntimeError("Database tes tidak boleh sama dengan database website")
_test_url = _main_url.set(database=_test_db)


def _prepare_test_database() -> None:
    """Buat database tes bila belum ada, lalu jalankan migrasi terbaru dan seed akun demo."""
    # 1) sambung ke database bawaan "postgres" untuk mengecek / membuat database tes
    admin = create_engine(_main_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": _test_db})
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{_test_db}"'))
    admin.dispose()

    # 2) arahkan seluruh aplikasi (dan alembic) ke database tes
    settings.DATABASE_URL = _test_url.render_as_string(hide_password=False)
    os.environ["DATABASE_URL"] = settings.DATABASE_URL
    # data tes tidak boleh ikut terekspor ke folder data/korpus milik tim
    settings.CORPUS_SYNC_AUTO = False
    # tes tidak boleh memanggil (dan menghabiskan kuota) layanan LLM
    settings.OPENAI_API_KEY = ""

    # 3) migrasi ke versi terbaru; aman dijalankan berulang (migrasi yang sudah ada dilewati)
    from alembic import command
    from alembic.config import Config
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    cfg = Config(os.path.join(root, "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(root, "alembic"))
    command.upgrade(cfg, "head")

    # 4) akun demo (analyst, officer, ...) yang dipakai tes untuk login; seed.run aman dijalankan berulang
    #    (fungsi seed() dipanggil langsung, bukan main(), agar argumen pytest seperti -q tidak ikut terbaca)
    from app.shared.database import SessionLocal as _Session
    from seed.run import seed
    db = _Session()
    try:
        seed(db)
        db.commit()
    finally:
        db.close()


_prepare_test_database()

# ---- setelah titik ini semua koneksi aplikasi sudah memakai database tes ----
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.shared.database import SessionLocal  # noqa: E402
from seed.demo_passwords import demo_password  # noqa: E402

@pytest.fixture()
def db():
    s = SessionLocal()
    try:
        s.execute(text("SELECT 1 FROM corpus.document LIMIT 1"))
    except Exception:
        s.close()
        pytest.skip("Database belum siap (jalankan make migrate && make seed)")
    yield s
    s.rollback()
    s.close()


class DefaultsClient(TestClient):
    """TestClient yang melengkapi field wajib yang BUKAN fokus sebuah tes (tanggal hukum dokumen, skema kewajiban lengkap,
    pernyataan data sintetis, atribut risiko/kontrol). Field yang dikirim tes tidak pernah ditimpa.
    Untuk menguji field wajibnya sendiri, pakai fixture `raw_client`."""

    def post(self, url, *a, **kw):
        path, body = str(url), kw.get("json")
        if path.endswith("/corpus/documents") and isinstance(body, dict):
            kw["json"] = {"enacted_date": "2026-01-02", "promulgated_date": "2026-01-03", **body}
        elif "/obligations/" in path and path.endswith("/validate") and isinstance(body, dict):
            kw["json"] = {**complete_obligation(self, path.split("/")[-2], kw.get("headers")), **body}
        elif path.endswith("/evidence") and kw.get("files"):
            kw["data"] = {"synthetic_acknowledged": "true", **(kw.get("data") or {})}
        elif path.endswith("/compliance/risks") and isinstance(body, dict):
            sev = body.get("severity", "MEDIUM")
            level = {"CRITICAL": ("HIGH", "HIGH"), "HIGH": ("HIGH", "MEDIUM"), "MEDIUM": ("MEDIUM", "MEDIUM"), "LOW": ("LOW", "LOW")}[sev]
            kw["json"] = {"likelihood": level[0], "impact": level[1], "category": "REGULATORY", "acknowledge_duplicate": True,
                          "owner_id": uid(self, kw["headers"], "owner"), **{k: v for k, v in body.items() if k != "severity"}}
        elif path.endswith("/compliance/controls") and isinstance(body, dict):
            kw["json"] = {"expected_evidence_type": "Log pelaksanaan", **body}
        return super().post(url, *a, **kw)


def complete_obligation(client, ob_id, headers) -> dict:
    """Isian lengkap skema FRD §11.3 untuk draf yang ada, tanpa menimpa hasil ekstraksi."""
    rows = client.get(f"{P}/compliance/obligations", headers=headers).json().get("data") or []
    ob = next((o for o in rows if o["id"] == ob_id), {})
    out = {"regulated_entity": "Bank Umum", "condition_text": "ALWAYS", "frequency": "EVENT_DRIVEN", "required_evidence": "Tanda terima laporan",
           "materiality": "HIGH", "obligation_character": "TATA_KELOLA", "reporting_recipient": "Otoritas Jasa Keuangan"}
    if not (ob.get("required_actions") or ob.get("prohibited_actions")):
        out["required_actions"] = ["Melaksanakan ketentuan"]
    if not ob.get("deadline_type"):
        out["deadline_type"] = "NONE"
    return {k: v for k, v in out.items() if not ob.get(k)}


@pytest.fixture(scope="session")
def client():
    return DefaultsClient(app)


def second_officer(client) -> dict:
    """Pejabat Kepatuhan kedua: bukti yang diunggah Pejabat pertama harus ditinjau orang lain."""
    client.post(f"{P}/admin/users", headers=login(client, "admin"), json={"username": "officer_b", "email": "officer_b@bank-sinar.example",
                                                                         "password": "officer_b123", "roles": ["COMPLIANCE_OFFICER"]})
    return login(client, "officer_b")


@pytest.fixture(scope="session")
def raw_client():
    """Klien apa adanya, tanpa pelengkap field."""
    return TestClient(app)


def login(client, username):
    r = client.post("/api/v1/auth/login", json={"username": username, "password": demo_password(username)})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['data']['access_token']}"}

@pytest.fixture(scope="session")
def tokens(client):
    names = ["analyst", "officer", "owner", "legal", "manager", "auditor", "executive", "admin"]
    return {n: login(client, n)["Authorization"].split(" ", 1)[1] for n in names}


P = "/api/v1"
# URL asal wajib untuk setiap unggahan (FR-RKM-002); berada di bawah situs sumber OJK
ORIGIN = "https://www.ojk.go.id/id/regulasi/uji"
RETRIEVED = "2026-01-15"  # BR-RKM-002-1: tanggal pengambilan wajib pada setiap unggahan


def uid(client, h, name):
    return next(u["id"] for u in client.get(f"{P}/users", headers=h).json()["data"] if u["username"] == name)


def make_active_obligation(client, text_body=None):
    """Membuat dokumen baru → publish → ekstraksi → validasi (officer) → persetujuan (manager). Mengembalikan id kewajiban."""
    import uuid as _uuid
    from datetime import date as _date

    analyst, officer, manager = login(client, "analyst"), login(client, "officer"), login(client, "manager")
    number = f"POJK TEST/{_uuid.uuid4().hex[:6]}/Bank Umum"
    doc = client.post(f"{P}/corpus/documents", headers=analyst, json={
        "canonical_number": number, "title_id": "Manajemen Risiko Bank Umum"}).json()["data"]["id"]
    body = text_body or "Pasal 1\nBank wajib menyampaikan laporan bulanan kepada regulator paling lambat 10 (sepuluh) hari kerja."
    # baris pembuka unik (di luar pasal) → berkas tidak identik dengan unggahan lain (cek duplikat FR-RKM-002)
    body = f"Dokumen uji {_uuid.uuid4().hex}\n{body}"
    vid = client.post(f"{P}/corpus/documents/{doc}/versions", headers=analyst,
                      files={"file": ("t.txt", body.encode())},
                      data={"effective_date": str(_date.today()), "origin_url": ORIGIN, "retrieved_at": RETRIEVED}).json()["data"]["version_id"]
    client.post(f"{P}/corpus/versions/{vid}/publish", headers=analyst)
    pv = client.get(f"{P}/corpus/versions/{vid}/provisions", headers=analyst).json()["data"][0]["provision_version_id"]
    approve_applicability(client, vid, [pv])
    ob = client.post(f"{P}/compliance/obligations/extract", headers=officer,
                     json={"provision_version_id": pv}).json()["data"]["obligation_ids"][0]
    client.post(f"{P}/compliance/obligations/{ob}/validate", headers=officer, json={"owner_id": uid(client, officer, "owner"), "low_confidence_reviewed": True})
    r = client.post(f"{P}/compliance/obligations/{ob}/decision", headers=manager, json={"outcome": "APPROVED"})
    assert r.json()["data"]["state"] == "ACTIVE", r.text
    return ob


def approve_applicability(client, version_id, cited, value="APPLICABLE"):
    """W7: officer menyusun & mengajukan keputusan keberlakuan, manager menyetujui (titik kendali #2)."""
    officer, manager = login(client, "officer"), login(client, "manager")
    d = client.post(f"{P}/compliance/applicability", headers=officer, json={
        "version_id": version_id, "decision_value": value, "reason": "Entitas termasuk subjek regulasi",
        "cited_provision_version_ids": cited, "scope_provision_version_ids": cited if value == "PARTIALLY_APPLICABLE" else []})
    assert d.status_code == 200, d.text
    did = d.json()["data"]["id"]
    assert client.post(f"{P}/compliance/applicability/{did}/submit", headers=officer).status_code == 200
    r = client.post(f"{P}/compliance/applicability/{did}/decision", headers=manager, json={"outcome": "APPROVED"})
    assert r.json()["data"]["state"] == "APPROVED", r.text
    return did
