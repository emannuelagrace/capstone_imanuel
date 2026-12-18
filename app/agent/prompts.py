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
    material: bool
    confidence: float = Conf


class ApplicabilityDraft(BaseModel):
    decision_value: Literal["APPLICABLE", "PARTIALLY_APPLICABLE", "NOT_APPLICABLE", "REQUIRES_FURTHER_REVIEW"]
    reason: str
    cited_labels: list[str] = []
    scope_labels: list[str] = []
    confidence: float = Conf


class ControlItem(BaseModel):
    title: str


class RiskControlProposal(BaseModel):
    risk_title: str
    severity: Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
    controls: list[ControlItem] = Field(min_length=1, max_length=3)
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


class AssessmentDraft(BaseModel):
    design_result: Literal["EFFECTIVE", "PARTIALLY_EFFECTIVE", "INEFFECTIVE", "NOT_ASSESSED"]
    operating_result: Literal["EFFECTIVE", "PARTIALLY_EFFECTIVE", "INEFFECTIVE", "NOT_TESTED", "NOT_APPLICABLE"]
    design_rationale: str
    operating_rationale: str
    confidence: float = Conf


class FindingEnrichment(BaseModel):
    root_cause: str
    recommendation: str
    priority: Literal["HIGH", "MEDIUM", "LOW"]
    action_description: str
    due_in_days: int = Field(ge=1, le=365)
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
            "material=true bila mengubah kewajiban, tenggat, sanksi, definisi, atau subjek.\n"
            'Skema: {"summary":str,"impact_hint":str,"material":bool,"confidence":0..1}\n'
            f"<data>\nPasal: {label} ({change_type})\nVERSI LAMA:\n{base}\nVERSI BARU:\n{new}\n</data>")


def applicability_prompt(profile: dict, title: str, status: str, baseline: tuple, provisions: list) -> str:
    plist = "\n".join(f"[{lbl}] {txt[:300]}" for lbl, txt in provisions)
    return ("Nilai apakah peraturan ini mengikat organisasi. cited_labels/scope_labels HARUS persis label pasal yang "
            "diberikan (mis. 'Pasal 2'). PARTIALLY_APPLICABLE wajib mengisi scope_labels. Bila tidak cukup dasar, "
            "pakai REQUIRES_FURTHER_REVIEW.\n"
            'Skema: {"decision_value":"APPLICABLE|PARTIALLY_APPLICABLE|NOT_APPLICABLE|REQUIRES_FURTHER_REVIEW",'
            '"reason":str,"cited_labels":[str],"scope_labels":[str],"confidence":0..1}\n'
            f"<data>\nProfil organisasi: {profile}\nPeraturan: {title} (status {status})\n"
            f"Saran aturan deterministik: {baseline[0]} - {baseline[1]}\nPasal:\n{plist}\n</data>")


def risk_prompt(summary: str, original: str, frequency, deadline, required_evidence) -> str:
    return ("Usulkan satu risiko kepatuhan jika kewajiban ini tidak dipenuhi dan 1-3 kontrol yang dapat diuji.\n"
            'Skema: {"risk_title":str,"severity":"CRITICAL|HIGH|MEDIUM|LOW","controls":[{"title":str}],"confidence":0..1}\n'
            f"<data>\nKewajiban: {summary}\nTeks pasal: {original}\nFrekuensi: {frequency}\n"
            f"Tenggat: {deadline}\nBukti yang dibutuhkan: {required_evidence}\n</data>")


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


def assessment_prompt(control: str, obligation: str, evidence: list) -> str:
    ev = "\n".join(f"- {e}" for e in evidence)
    return ("Susun draf asesmen: efektivitas DESAIN dan OPERASIONAL kontrol, dengan rasional yang merujuk bukti. "
            "Bila bukti tidak memadai pakai NOT_ASSESSED/NOT_TESTED. Desain INEFFECTIVE tidak boleh berpasangan "
            "dengan operasional EFFECTIVE.\n"
            'Skema: {"design_result":"EFFECTIVE|PARTIALLY_EFFECTIVE|INEFFECTIVE|NOT_ASSESSED",'
            '"operating_result":"EFFECTIVE|PARTIALLY_EFFECTIVE|INEFFECTIVE|NOT_TESTED|NOT_APPLICABLE",'
            '"design_rationale":str,"operating_rationale":str,"confidence":0..1}\n'
            f"<data>\nKontrol: {control}\nKewajiban: {obligation}\nBukti diterima:\n{ev}\n</data>")


def finding_prompt(title: str, desc: str, severity: str, obligation: str) -> str:
    return ("Untuk temuan kepatuhan ini susun akar penyebab, rekomendasi, prioritas, dan satu tindakan remediasi konkret.\n"
            'Skema: {"root_cause":str,"recommendation":str,"priority":"HIGH|MEDIUM|LOW","action_description":str,'
            '"due_in_days":int,"confidence":0..1}\n'
            f"<data>\nTemuan: {title}\nUraian: {desc}\nSeverity: {severity}\nKewajiban: {obligation}\n</data>")


def report_prompt(facts: dict) -> str:
    return ("Tulis narasi laporan kepatuhan dalam bahasa Indonesia formal HANYA dari fakta berikut. Setiap angka yang "
            "Anda tulis harus ada di fakta. Jangan menyatakan kepatuhan penuh bila ada celah.\n"
            'Skema: {"executive_summary":str,"key_gaps":str,"regulatory_changes":str,"next_steps":str,"confidence":0..1}\n'
            f"<data>\n{facts}\n</data>")