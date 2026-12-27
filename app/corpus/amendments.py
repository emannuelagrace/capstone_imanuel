"""Instruksi amandemen: membaca "Pasal I" peraturan perubahan menjadi perubahan terhadap pasal peraturan yang diubah.

Deterministik, tanpa AI. Empat bentuk yang dikenali:
  1. "Ketentuan Pasal 5 diubah sehingga berbunyi ...: Pasal 5 <teks baru>"            → TEXT_MODIFIED
  2. "Ketentuan ayat (2) Pasal 7 diubah sehingga Pasal 7 berbunyi ..."                → TEXT_MODIFIED
  3. "Di antara Pasal 5 dan Pasal 6 disisipkan 1 (satu) pasal, yakni Pasal 5A ..."    → PROVISION_ADDED
  4. "Pasal 9 dihapus" / "Ketentuan Pasal 9 dihapus"                                  → PROVISION_DELETED
Butir yang tidak dikenali TIDAK dibuang: dikembalikan sebagai UNPARSED agar dibaca manusia."""
import re
from dataclasses import dataclass

ITEM = re.compile(r"^[ \t]*(\d{1,3})\.[ \t]+(?=\S)", re.M)
HEAD = re.compile(r"^[ \t]*Pasal[ \t]+(\d+[A-Z]{0,2})[ \t]*\.?[ \t]*$", re.M | re.I)
REF = re.compile(r"\bPasal\s+(\d+[A-Z]{0,2})\b", re.I)
BUNYI = re.compile(r"berbunyi(?:\s+sebagai\s+berikut)?\s*:?", re.I)
INSERT = re.compile(r"\bdisisipkan\b|\bditambahkan\b.{0,60}\bpasal\b", re.I | re.S)


@dataclass
class Instruction:
    number: str
    action: str                 # MODIFY | INSERT | DELETE | UNPARSED
    target: str | None          # "Pasal 5" pada peraturan yang diubah (UNPARSED: None)
    new_text: str | None
    source: str                 # bunyi butir apa adanya


def _items(text: str) -> list[tuple[str, str]]:
    """Butir bernomor urut 1, 2, 3 ... pada tingkat terluar; angka di dalam isi pasal tidak ikut terhitung."""
    marks, want = [], 1
    for m in ITEM.finditer(text):
        rest = text[m.end():m.end() + 200]
        if int(m[1]) == want and re.match(r"(?:Ketentuan|Di\s+antara|Pasal|Judul|Setelah|Sebelum|Penjelasan|Lampiran|Mengubah|Menghapus|Menambah|Menyisipkan|BAB)", rest, re.I):
            marks.append(m)
            want += 1
    if not marks:
        return [("1", text.strip())] if text.strip() else []
    return [(m[1], text[m.end():marks[i + 1].start() if i + 1 < len(marks) else len(text)].strip()) for i, m in enumerate(marks)]


def _bodies(text: str) -> list[tuple[str, str]]:
    heads = list(HEAD.finditer(text))
    return [(f"Pasal {m[1].upper()}", text[m.end():heads[i + 1].start() if i + 1 < len(heads) else len(text)].strip()) for i, m in enumerate(heads)]


def parse_instructions(text: str) -> list[Instruction]:
    out = []
    for no, item in _items(text):
        b = BUNYI.search(item)
        lead, rest = (item[:b.start()], item[b.end():]) if b else (item, "")
        bodies = [(lb, tx) for lb, tx in _bodies(rest) if tx]
        if INSERT.search(lead) and bodies:
            out += [Instruction(no, "INSERT", lb, tx, item) for lb, tx in bodies]
        elif re.search(r"\bdihapus\b", lead, re.I) and not re.search(r"\b(?:ayat|huruf|angka)\b", lead, re.I):
            refs = list(dict.fromkeys(f"Pasal {r.upper()}" for r in REF.findall(lead)))
            out += [Instruction(no, "DELETE", r, None, item) for r in refs] or [Instruction(no, "UNPARSED", None, None, item)]
        elif re.search(r"\bdiubah\b|\bdihapus\b|\bditambah", lead, re.I) and bodies:
            out += [Instruction(no, "MODIFY", lb, tx, item) for lb, tx in bodies]
        else:
            out.append(Instruction(no, "UNPARSED", None, None, item))
    return out
