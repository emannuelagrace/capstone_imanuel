"""Skema kewajiban FRD §11.3: normalisasi keluaran ekstraktor, penguraian tenggat, dan pemeriksaan kelengkapan.

Semua fungsi murni dan hanya membaca teks pasal: tidak ada nilai yang dikarang. Tenggat yang tidak dapat diurai
ditandai DEADLINE_UNPARSED, bukan diberi tanggal tebakan (AOR-15, AOR-16)."""
import re
from datetime import date
from typing import Optional

from app.shared.vocabularies import DeadlineType, Frequency, Level, ObligationCharacter

MONTHS = {m: i for i, m in enumerate("januari februari maret april mei juni juli agustus september oktober november desember".split(), 1)}
_MONTH = "|".join(MONTHS)
ABS_DATE = re.compile(rf"(?:tanggal\s+)?(\d{{1,2}})\s+({_MONTH})(?:\s+(\d{{4}}))?", re.I)
WINDOW = re.compile(r"(\d+)\s*(?:\([^)]*\)\s*)?(jam|hari kerja|hari kalender|hari|minggu|bulan|tahun)\b", re.I)
EVENT = re.compile(r"\b(?:setelah|sejak|terhitung sejak|sesudah)\s+(.{3,160}?)(?:[.;]|$)", re.I | re.S)
_FREQ = [(r"\bsetiap hari\b|\bharian\b|\b1 kali dalam 1 hari\b", Frequency.DAILY),
         (r"\btriwulan", Frequency.QUARTERLY), (r"\bsemester|\bsetengah tahun|\b6 \(enam\) bulan sekali", Frequency.SEMI_ANNUAL),
         (r"\bbulanan\b|\b(?:setiap|tiap|per) bulan\b|dalam 1 (?:\(satu\) )?bulan", Frequency.MONTHLY),
         (r"\btahunan\b|\b(?:setiap|tiap|per) tahun\b|dalam 1 (?:\(satu\) )?tahun|\bsetahun\b", Frequency.ANNUAL),
         (r"\bterus[- ]menerus\b|\bberkesinambungan\b|\bsetiap saat\b", Frequency.CONTINUOUS)]
_CHARACTER = [(r"\bdilarang\b|\btidak boleh\b", ObligationCharacter.LARANGAN),
              (r"\bmemberitahukan\b|\bnotifikasi\b|\bpemberitahuan\b", ObligationCharacter.NOTIFIKASI),
              (r"\bmelapor|\blaporan\b|\bmenyampaikan\b", ObligationCharacter.PELAPORAN),
              (r"\bmengumumkan\b|\bmempublikasikan\b|\bmengungkapkan\b|\bpublikasi\b", ObligationCharacter.PENGUNGKAPAN),
              (r"\bmenatausahakan\b|\bmenyimpan\b|\bdokumentasi", ObligationCharacter.PENYIMPANAN_REKAMAN),
              (r"\bizin\b|\bpersetujuan (?:dari )?(?:otoritas|bank indonesia)", ObligationCharacter.PERIZINAN),
              (r"\bdireksi\b|\bkomisaris\b|\bkomite\b|\bkebijakan\b|\btata kelola\b", ObligationCharacter.TATA_KELOLA)]
RECIPIENT = re.compile(r"\bkepada\s+((?:Otoritas Jasa Keuangan|Bank Indonesia|PPATK|nasabah|konsumen|publik|masyarakat|Direksi|"
                       r"Dewan Komisaris|regulator)(?:\s+dan(?:/atau)?\s+(?:Otoritas Jasa Keuangan|Bank Indonesia|nasabah|publik))?)", re.I)
RECIPIENT_REQUIRED = {"PELAPORAN", "NOTIFIKASI", "PENGUNGKAPAN"}
LABEL = {"plain_language_summary": "ringkasan", "regulated_entity": "pihak yang diatur", "actions": "tindakan wajib atau larangan",
         "condition_text": "kondisi (tulis ALWAYS bila selalu berlaku)", "frequency": "frekuensi", "deadline_type": "jenis tenggat",
         "deadline_expression": "bunyi tenggat", "trigger_condition": "peristiwa pemicu", "reporting_recipient": "penerima",
         "required_evidence": "bukti yang dibutuhkan", "materiality": "materialitas", "obligation_character": "karakter kewajiban",
         "owner_id": "pemilik"}


def normalise_frequency(value: Optional[str], text: str = "") -> Optional[str]:
    """Nilai kosakata dipakai apa adanya; nilai lama (PERIODIC, TAHUNAN) dan kosong diturunkan dari bunyi pasal."""
    v = (value or "").strip().upper()
    if v in {f.value for f in Frequency}:
        return v
    for pat, f in _FREQ:
        if re.search(pat, f"{value or ''} {text}", re.I):
            return f.value
    return None


def parse_deadline(expression: Optional[str], frequency: Optional[str], text: str = "") -> dict:
    """Urai bunyi tenggat menjadi jenis, tanggal, rentang waktu, dan pemicu. Tidak pernah menebak."""
    out = {"deadline_type": None, "deadline_date": None, "response_window": None, "trigger_condition": None, "unparsed": False}
    expr = (expression or "").strip()
    if not expr:
        out["deadline_type"] = (DeadlineType.PERIODIC if frequency in PERIODIC_FREQ else DeadlineType.NONE).value
        return out
    if re.search(r"paling\s+(?:singkat|sedikit)", expr, re.I):
        # "paling singkat 5 tahun" / "paling sedikit 1 kali dalam 1 tahun" = ukuran minimum, bukan tanggal jatuh tempo
        out["deadline_type"] = (DeadlineType.PERIODIC if frequency in PERIODIC_FREQ else DeadlineType.NONE).value
        return out
    m = ABS_DATE.search(expr)
    if m and m.group(3):
        try:
            out["deadline_date"] = date(int(m.group(3)), MONTHS[m.group(2).lower()], int(m.group(1)))
            out["deadline_type"] = DeadlineType.ABSOLUTE_DATE.value
        except ValueError:
            out["unparsed"] = True
        return out
    ev, win = EVENT.search(expr) or EVENT.search(text), WINDOW.search(expr)
    if win and ev and frequency not in PERIODIC_FREQ:
        out.update(deadline_type=DeadlineType.RELATIVE_TO_EVENT.value, trigger_condition=" ".join(ev.group(1).split()),
                   response_window=f"{win.group(1)} {win.group(2).lower()}")
        return out
    if frequency in PERIODIC_FREQ:
        out["deadline_type"] = DeadlineType.PERIODIC.value
        out["response_window"] = f"{win.group(1)} {win.group(2).lower()}" if win else None
        return out
    out["unparsed"] = True
    return out


PERIODIC_FREQ = {"DAILY", "MONTHLY", "QUARTERLY", "SEMI_ANNUAL", "ANNUAL"}


def infer_character(text: str) -> str:
    return next((c.value for pat, c in _CHARACTER if re.search(pat, text, re.I)), ObligationCharacter.KONTROL_OPERASIONAL.value)


def infer_recipient(text: str) -> Optional[str]:
    m = RECIPIENT.search(text)
    return " ".join(m.group(1).split()) if m else None


def enrich(draft: dict, text: str) -> dict:
    """Lengkapi draf ekstraktor memakai bunyi pasal. `materiality` sengaja dikosongkan: ditetapkan manusia."""
    freq = normalise_frequency(draft.get("frequency"), text)
    d = parse_deadline(draft.get("deadline_expression"), freq, text)
    character = infer_character(" ".join([draft.get("plain_language_summary") or "", *(draft.get("supporting_phrases") or [])]) or text)
    recipient = draft.get("reporting_recipient")
    if recipient and recipient.lower() not in text.lower():
        recipient = None  # penerima yang tidak ada di teks pasal = halusinasi (AOR-12)
    return {"frequency": freq, "deadline_type": d["deadline_type"], "deadline_date": d["deadline_date"],
            "response_window": d["response_window"], "trigger_condition": d["trigger_condition"],
            "obligation_character": character, "reporting_recipient": recipient or infer_recipient(text),
            "flags": ["DEADLINE_UNPARSED"] if d["unparsed"] else []}


def missing_fields(ob, owner_id=None) -> list[str]:
    """Field wajib (bertanda M pada Eksibit 48) yang masih kosong. Kosong = boleh diajukan."""
    blank = lambda v: v is None or (isinstance(v, str) and not v.strip())  # noqa: E731
    miss = [f for f in ("plain_language_summary", "regulated_entity", "condition_text", "frequency", "deadline_type",
                        "required_evidence", "materiality", "obligation_character") if blank(getattr(ob, f))]
    if not [a for a in (ob.required_actions or []) + (ob.prohibited_actions or []) if str(a).strip()]:
        miss.append("actions")
    if ob.deadline_type not in (None, "NONE", "PERIODIC") and blank(ob.deadline_expression):
        miss.append("deadline_expression")
    if ob.deadline_type == "RELATIVE_TO_EVENT" and blank(ob.trigger_condition):
        miss.append("trigger_condition")
    if ob.obligation_character in RECIPIENT_REQUIRED and blank(ob.reporting_recipient):
        miss.append("reporting_recipient")
    if owner_id is None and ob.owner_id is None:
        miss.append("owner_id")
    return miss


def vocabulary() -> dict:
    return {"frequency": [f.value for f in Frequency], "deadline_type": [d.value for d in DeadlineType],
            "materiality": [x.value for x in Level], "obligation_character": [c.value for c in ObligationCharacter],
            "recipient_required_for": sorted(RECIPIENT_REQUIRED), "labels": LABEL}
