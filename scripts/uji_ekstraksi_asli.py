import csv, glob, json, random, re, sys

from app.ai.gateway import _rule_based_extract

OUT = "data/label_pojk.csv"


def pasal_asli():
    for f in sorted(glob.glob("data/korpus/*/dokumen.json")):
        d = json.load(open(f, encoding="utf-8"))
        no = d.get("canonical_number") or ""
        if d.get("is_synthetic") or d.get("deleted_at") or "OJK" not in no.upper():
            continue
        versi = sorted((json.load(open(v, encoding="utf-8")) for v in glob.glob(f.replace("dokumen.json", "versi/*.json"))),
                       key=lambda v: v.get("retrieved_at") or "")
        for p in (versi[-1].get("provisions") or []) if versi else []:
            if p.get("text"):
                yield no, p.get("hierarchical_path", ""), p["text"]


def prediksi(teks):
    return int(bool(json.loads(_rule_based_extract(teks)).get("obligations")))


def sampel(n=60):
    semua = list(pasal_asli())
    print(f"{len({s[0] for s in semua})} peraturan, {len(semua)} pasal, {sum(prediksi(s[2]) for s in semua)} ditandai berisi kewajiban")
    if len(sys.argv) > 2 or not glob.glob(OUT):  # label yang sudah diisi tidak ditimpa
        with open(OUT, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(["peraturan", "pasal", "teks", "label"])
            w.writerows([*s, ""] for s in random.Random(42).sample(semua, min(n, len(semua))))
        print("Isi kolom label di", OUT)


def nilai():
    raw = open(OUT, encoding="utf-8-sig", newline="").read()
    baris = list(csv.DictReader(raw.splitlines(keepends=True), delimiter=";" if raw.split("\n")[0].count(";") > 2 else ","))
    data = [(int(b["label"].strip()), b["teks"]) for b in baris if b["label"].strip() in ("0", "1")]
    if not data:
        sys.exit("Belum ada label 0/1.")
    for nama, f in (("rule-based-v2", prediksi), ("baseline 'wajib'", lambda t: int(bool(re.search(r"\bwajib\b", t, re.I))))):
        h = [(y, f(t)) for y, t in data]
        tp, fp, fn, tn = (h.count(x) for x in ((1, 1), (0, 1), (1, 0), (0, 0)))
        print(f"{nama}: n={len(h)} TP={tp} FP={fp} FN={fn} TN={tn} "
              f"presisi={tp / (tp + fp) if tp + fp else 0:.1%} recall={tp / (tp + fn) if tp + fn else 0:.1%}")


if __name__ == "__main__":
    nilai() if sys.argv[1:2] == ["nilai"] else sampel()