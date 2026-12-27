"""Struktur di dalam pasal: ayat (1), huruf a, angka 1. Diturunkan dari teks pasal, jadi berlaku juga untuk versi lama.

Teks pasal di database tidak diubah. Setiap unit punya jalur, mis. "ayat (2)/huruf b/angka 1", yang dapat disitasi."""
import re
from dataclasses import asdict, dataclass

MARK = re.compile(r"^(\(\d{1,3}[a-z]?\)|\d{1,3}[.)]|[a-z][.)])(?=\s|$)")
PAGE = re.compile(r"^-\s*\d+\s*-$")
# "...dimaksud pada ayat" + baris "(1) ..." adalah rujukan yang terpotong baris, bukan ayat baru
REF_END = {"AYAT": re.compile(r"\bayat$", re.I), "HURUF": re.compile(r"\bhuruf$", re.I),
           "ANGKA": re.compile(r"\b(?:angka|pasal|butir|nomor)$", re.I)}
NAME = {"AYAT": "ayat", "HURUF": "huruf", "ANGKA": "angka"}


@dataclass
class Unit:
    path: str
    unit_type: str
    label: str
    depth: int
    text: str


def parse_units(text: str) -> list[Unit]:
    out: list[Unit] = []
    stack: list[Unit] = []   # unit terbuka, dari yang terluar
    for raw in (text or "").splitlines():
        line = " ".join(raw.split())
        if not line or PAGE.match(line):
            continue
        m = MARK.match(line)
        kind = None if not m else "AYAT" if m[1][0] == "(" else "ANGKA" if m[1][0].isdigit() else "HURUF"
        if kind and not (out and REF_END[kind].search(out[-1].text)):
            mark = m[1] if kind == "AYAT" else m[1][:-1]
            while stack and kind in [u.unit_type for u in stack]:
                stack.pop()  # penanda sejenis = saudara: tutup unit sejenis beserta anaknya
            label = f"{NAME[kind]} {mark}"
            path = "/".join([u.label for u in stack] + [label])
            u = Unit(path, kind, label, len(stack), line[len(m[1]):].strip())
            out.append(u)
            stack.append(u)
        elif out:
            out[-1].text = f"{out[-1].text} {line}".strip()
    return out


def find_unit(text: str, path: str) -> Unit | None:
    want = " ".join((path or "").lower().split()).replace(" / ", "/")
    return next((u for u in parse_units(text) if u.path.lower() == want), None)


def as_dicts(text: str) -> list[dict]:
    return [asdict(u) for u in parse_units(text)]
