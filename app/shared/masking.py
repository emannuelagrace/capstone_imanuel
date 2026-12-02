"""Masking data sensitif untuk keluaran yang dibaca/diekspor (PDF hal. 24: sensitive-data masking)."""
import re
from typing import Any

_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+)")
_LONG_DIGITS = re.compile(r"(?<![\w-])(\d{2})\d{6,}(\d{2})(?![\w-])")   # NIK, nomor rekening, telepon


def mask_text(s: str | None) -> str | None:
    if not s:
        return s
    s = _EMAIL.sub(r"\1***@\2", s)
    return _LONG_DIGITS.sub(r"\1******\2", s)


def mask_any(value: Any) -> Any:
    """Masking rekursif untuk str / dict / list (mis. kolom JSON); tipe lain dikembalikan apa adanya."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {k: mask_any(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_any(v) for v in value]
    return value