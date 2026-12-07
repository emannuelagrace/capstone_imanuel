import difflib
import html
import re

# Ambang materialitas: bila skor kemiripan (similarity) di bawah 0,98, perubahan diberi indikasi material. Ini hanya penanda awal; keputusan material tetap oleh Analis dan Manajer.
MATERIAL_THRESHOLD = 0.98


# Normalisasi spasi: spasi ganda, tab, dan baris baru dijadikan satu spasi, supaya perbedaan tata letak tidak terbaca sebagai perubahan isi pasal.
def _norm(t: str) -> str:
    return re.sub(r"\s+", " ", t).strip()


# Membandingkan teks satu pasal versi lama dengan versi baru memakai difflib.SequenceMatcher (pustaka bawaan Python, tanpa AI). Mengembalikan similarity 0–1, indikasi material, dan diff_html: kata yang dihapus diberi tag <del>, kata yang ditambah diberi tag <ins>.
def compare_texts(base: str, new: str) -> dict:
    """Diff deterministik (tanpa AI). change_type None bila teks identik setelah normalisasi spasi."""
    a, b = _norm(base), _norm(new)
    if a == b:
        return {"change_type": None, "similarity": 1.0, "is_material": False, "diff_html": html.escape(a)}
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    # tampilan diff per kata (lebih terbaca untuk teks hukum); skor kemiripan tetap per karakter
    wa, wb = a.split(" "), b.split(" ")
    wm = difflib.SequenceMatcher(None, wa, wb, autojunk=False)
    parts = []
    for tag, i1, i2, j1, j2 in wm.get_opcodes():
        if tag == "equal":
            parts.append(html.escape(" ".join(wa[i1:i2])))
        else:
            if i2 > i1:
                parts.append(f"<del>{html.escape(' '.join(wa[i1:i2]))}</del>")
            if j2 > j1:
                parts.append(f"<ins>{html.escape(' '.join(wb[j1:j2]))}</ins>")
    sim = round(m.ratio(), 4)
    # angka berubah (mis. 24 jam -> 12 jam) selalu material
    numbers_changed = re.findall(r"\d+", a) != re.findall(r"\d+", b)
    return {"change_type": "TEXT_MODIFIED", "similarity": sim,
            "is_material": numbers_changed or sim < MATERIAL_THRESHOLD, "diff_html": " ".join(x for x in parts if x)}

# FR-RCI-002 krit. 4: pasal yang teksnya sama persis tetapi nomornya berubah (mis. Pasal 5 lama menjadi Pasal 6)
# dipasangkan sebagai PROVISION_RENUMBERED, bukan "dihapus + ditambah" atau "teks diubah". Deterministik, tanpa AI.
def pair_renumbered(base: list, new: list) -> list[tuple]:
    """base/new: ProvisionVersion yang belum berpasangan. Mengembalikan [(pasal_lama, pasal_baru)] yang teksnya identik."""
    pairs, used = [], set()
    for b in base:
        n = next((x for x in new if x.id not in used and x.provision_id != b.provision_id
                  and _norm(x.text) == _norm(b.text)), None)
        if n is not None:
            pairs.append((b, n))
            used.add(n.id)
    return pairs


# Tampilan perubahan nomor: nomor lama dicoret, nomor baru disisipkan, lalu teks pasalnya (tidak berubah)
def renumber_html(old_label: str, new_label: str, text: str) -> str:
    return f"<del>{html.escape(old_label)}</del> <ins>{html.escape(new_label)}</ins> {html.escape(_norm(text))}"