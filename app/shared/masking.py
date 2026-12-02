import re

_EMAIL = re.compile(r"([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+)")
_LONG_DIGITS = re.compile(r"\b(\d{2})\d{6,}(\d{2})\b")   # NIK, nomor rekening, telepon


def mask_text(s: str | None) -> str | None:
    if not s:
        return s
    s = _EMAIL.sub(r"\1***@\2", s)
    return _LONG_DIGITS.sub(r"\1******\2", s)