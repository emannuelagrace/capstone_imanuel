"""Skema keluaran + prompt per langkah agen. Teks regulasi/organisasi selalu dibungkus <data>."""
from typing import Literal

from pydantic import BaseModel, Field

Conf = Field(ge=0, le=1)


class LabelItem(BaseModel):
    dimension: str          
    value: str
    reason: str
    confidence: float = Conf


class LabelSuggestion(BaseModel):
    labels: list[LabelItem] = []
    confidence: float = Conf


class ChangeSummary(BaseModel):
    summary: str
    impact_hint: str
    confidence: float = Conf


class EvidenceCheck(BaseModel):
    relevant: bool
    completeness: Literal["SUFFICIENT", "PARTIAL", "INSUFFICIENT"]
    verdict: Literal["COMPLY", "PARTIAL", "NOT_COMPLY", "MISMATCH"] = "PARTIAL"
    rationale: str
    missing: list[str] = []
    fix_request: str = ""            
    quoted_proof: list[str] = []     
    confidence: float = Conf


class ReportNarrative(BaseModel):
    executive_summary: str
    key_gaps: str
    regulatory_changes: str
    next_steps: str
    confidence: float = Conf


def labels_prompt(title: str, sample: str, vocab: dict) -> str:
    dims = "|".join(vocab)
    return (f"Klasifikasikan peraturan berikut. Pilih HANYA nilai dari kosakata: {vocab}.\n"
            f'Skema: {{"labels":[{{"dimension":"{dims}","value":str,"reason":str,"confidence":0..1}}],"confidence":0..1}}\n'
            f"<data>\nJudul: {title}\n{sample}\n</data>")


def change_prompt(label: str, change_type: str, base: str, new: str) -> str:
    return ("Jelaskan perubahan pasal antarversi dalam bahasa sederhana. Sebut hanya angka/tenggat yang ada di teks. "
            "Jangan menilai apakah perubahan ini material; itu keputusan manusia.\n"
            'Skema: {"summary":str,"impact_hint":str,"confidence":0..1}\n'
            f"<data>\nPasal: {label} ({change_type})\nVERSI LAMA:\n{base}\nVERSI BARU:\n{new}\n</data>")


def evidence_prompt(control: str, obligation: str, required: str, filename: str, desc: str, excerpt: str) -> str:
    return ("Periksa isi bukti terhadap kontrol dan kewajiban. verdict: COMPLY bila isi membuktikan kewajiban "
            "terpenuhi; PARTIAL bila ada tapi kurang (mis. periode/tanggal/tanda tangan hilang); NOT_COMPLY bila isi "
            "menunjukkan kewajiban tidak terpenuhi; MISMATCH bila dokumen tidak nyambung dengan kewajiban. "
            "quoted_proof HARUS kutipan persis dari 'Isi berkas' (maks 2, pendek). Bila isi berkas kosong, "
            "verdict maksimal PARTIAL. fix_request diisi bila verdict bukan COMPLY. Anda hanya memberi saran.\n"
            'Skema: {"relevant":bool,"completeness":"SUFFICIENT|PARTIAL|INSUFFICIENT",'
            '"verdict":"COMPLY|PARTIAL|NOT_COMPLY|MISMATCH","rationale":str,"missing":[str],'
            '"fix_request":str,"quoted_proof":[str],"confidence":0..1}\n'
            f"<data>\nKontrol: {control}\nKewajiban: {obligation}\nBukti dibutuhkan: {required}\n"
            f"Berkas: {filename}\nKeterangan: {desc}\nIsi berkas:\n{excerpt or '(kosong)'}\n</data>")


def report_prompt(facts: dict) -> str:
    return ("Tulis narasi laporan kepatuhan dalam bahasa Indonesia formal HANYA dari fakta berikut. Setiap angka yang "
            "Anda tulis harus ada di fakta. Jangan menyatakan kepatuhan penuh bila ada celah.\n"
            'Skema: {"executive_summary":str,"key_gaps":str,"regulatory_changes":str,"next_steps":str,"confidence":0..1}\n'
            f"<data>\n{facts}\n</data>")