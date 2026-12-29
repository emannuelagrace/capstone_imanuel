"""Buang pasal ganda dan isi DRAF label. Periksa ulang setiap baris sebelum dipakai di laporan."""
import csv, re

F = "data/label_pojk.csv"
# pasal yang menurut draf ini berisi kewajiban atau larangan; selain itu 0
WAJIB = {
    "25": "BAB II/Pasal 2|BAB II/Pasal 5|BAB II/Pasal 6",
    "16": "BAB I/Pasal 2|BAB II/Pasal 4|BAB III/Pasal 6|BAB III/Pasal 7|BAB IV/Pasal 8|BAB IV/Pasal 10|BAB IV/Pasal 11|BAB IV/Pasal 12",
    "1": "BAB II/Pasal 3|BAB II/Pasal 4|BAB II/Pasal 5|BAB II/Pasal 11",
}

unik = {}
for b in csv.DictReader(open(F, encoding="utf-8-sig", newline="")):
    no = re.search(r"\d+", b["peraturan"]).group()
    b["label"] = int(b["pasal"] in WAJIB.get(no, "").split("|"))
    unik.setdefault((no, b["pasal"]), b)

with open(F, "w", encoding="utf-8-sig", newline="") as fh:
    w = csv.DictWriter(fh, ["peraturan", "pasal", "teks", "label"])
    w.writeheader()
    w.writerows(unik.values())
print(len(unik), "pasal unik,", sum(b["label"] for b in unik.values()), "berlabel 1")