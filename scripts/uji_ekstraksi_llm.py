import hashlib, json, os, time

from app.ai.gateway import AIUnavailableException, call_extractor, parse_and_ground
from app.shared.config import settings

import scripts.uji_ekstraksi_asli as uji

CACHE = "data/cache_llm.json"
cache = json.load(open(CACHE)) if os.path.exists(CACHE) else {}
tidak_valid = 0


def panggil(teks):
    for tunggu in (20, 40, 60, 90, 120, None):
        try:
            raw = call_extractor(teks)[2]
            time.sleep(8)  # jeda agar tidak melewati batas per menit
            return raw
        except AIUnavailableException as e:
            if "429" not in str(e) or tunggu is None:
                raise SystemExit(f"Berhenti: {e}\n{len(cache)} pasal sudah tersimpan. Jalankan lagi nanti untuk melanjutkan.")
            print(f"Kena batas, tunggu {tunggu} detik...", flush=True)
            time.sleep(tunggu)


def prediksi(teks):
    global tidak_valid
    kunci = hashlib.sha256((settings.LLM_MODEL_NAME + teks).encode()).hexdigest()
    if kunci not in cache:
        cache[kunci] = panggil(teks)
        json.dump(cache, open(CACHE, "w"))
        print(f"{len(cache)} pasal selesai", flush=True)
    hasil = parse_and_ground(cache[kunci], teks)[0]
    tidak_valid += hasil is None
    return int(bool(hasil and hasil.obligations))


if not settings.OPENAI_API_KEY:
    raise SystemExit("OPENAI_API_KEY belum diisi di .env")
print("Model LLM:", settings.LLM_MODEL_NAME, "(baris 'rule-based-v2' di bawah = hasil LLM ini)")
uji.prediksi = prediksi
uji.nilai()
print("Jawaban LLM yang tidak sesuai skema (dihitung 0):", tidak_valid)