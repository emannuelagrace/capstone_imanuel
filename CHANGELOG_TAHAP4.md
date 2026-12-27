# Tahap 4 — Kelengkapan terhadap FRD-001 dan TRD-001

## Yang ditambahkan (25 butir "belum ada")

| # | Butir | Backend | Layar |
|---|---|---|---|
| 1 | Ambil satu URL terkurasi | `app/corpus/fetcher.py` | Korpus & pasal, Sumber regulasi |
| 2 | Bagian, ayat, huruf, angka | `app/corpus/units.py`, `segmenter.py` | Korpus & pasal |
| 3 | Peraturan perubahan antar-dokumen | `app/corpus/amendments.py`, `services.py` | Perubahan regulasi |
| 4 | `REISSUE_OF`, `CORRECTION_OF`, penarikan relasi | `app/corpus/review.py` | Klasifikasi & silsilah |
| 5 | Penanda sumber belum terverifikasi | `app/corpus/router.py`, `app/compliance/services.py` | Korpus & pasal, Laporan |
| 6 | Profil kedua dan mesin kriteria | `app/compliance/applicability.py`, `seed/organisations_extra.yaml` | Keberlakuan |
| 7 | Jadwal kemunculan dan tenggat | `app/compliance/deadlines.py` | Tenggat & kepemilikan |
| 8 | `PENDING_EFFECTIVE` | `app/compliance/router.py`, `scheduled.py` | Kewajiban |
| 9 | Isian lengkap kewajiban | `app/compliance/obligation_schema.py` | `KewajibanForm.tsx` |
| 10 | Riwayat dan konfirmasi pemilik | `app/compliance/ownership.py` | Tenggat & kepemilikan |
| 11 | Risiko: kemungkinan × dampak, kategori, pemilik | `app/compliance/router.py` | Risiko & kontrol |
| 12 | Atribut dan siklus hidup kontrol | `app/compliance/router.py` | Risiko & kontrol |
| 13 | Cakupan FULL / PARTIAL / NONE | `app/compliance/router.py`, `status.py` | Risiko & kontrol |
| 14 | Kampanye asesmen | `app/compliance/campaigns.py` | Kampanye asesmen |
| 15 | Permintaan bukti | `app/compliance/evidence_requests.py` | Permintaan bukti |
| 16 | Masa berlaku bukti, `UNAVAILABLE` | `evidence_requests.py`, `scheduled.py` | Permintaan bukti |
| 17 | Eskalasi keterlambatan | `app/compliance/scheduled.py` | Notifikasi |
| 18 | `BLOCKED_SOD` | `app/platform/governance.py`, `router.py` | Administrasi |
| 19 | Notifikasi | `app/platform/notify.py` | `Notifikasi.tsx` |
| 20 | Sembilan event kontrak | `app/platform/events.py` | — |
| 21 | Token penyegar, keluar, penguncian akun | `app/platform/auth.py` | `api.ts`, `App.tsx` |
| 22 | Alasan, IP, sesi, peramban pada jejak audit | `governance.py`, `app/shared/observability.py` | Jejak audit |
| 23 | Laporan dua bahasa dan ekspor | `app/compliance/report_export.py` | Laporan kepatuhan |
| 24 | Promosi jawaban copilot | `app/copilot/router.py` | Tanya regulasi |
| 25 | ClamAV, TLS, compose produksi, cadangan, lint & audit | `docker-compose.prod.yml`, `docker/nginx/`, `scripts/backup.sh`, `.github/workflows/ci.yml` | — |

## Yang diperbaiki ("belum sesuai")

- Asesmen kontrol tanpa kewajiban tidak lagi gagal (galat 500); temuannya tertaut ke kontrol.
- Crawler dan pengambil Google Drive dihapus; pengganti satu-satunya adalah URL yang dipilih orang.
- Agen AI hanya membuat usulan berlabel, tidak punya wewenang, dan mati secara bawaan. Persetujuan massal dihapus.
- Data internal tidak dikirim ke LLM secara bawaan. `.env` tidak ikut dikirim.
- Dokumen yang dicabut tidak hidup lagi saat versi barunya terbit atau korpus disinkronkan.
- Tanggal penetapan dan pengundangan wajib sebelum terbit; jenis instrumen memakai daftar tertutup.
- Kewajiban tidak dapat diajukan bila isiannya belum lengkap; penolakan wajib beralasan.
- Asesmen dan kampanye terkunci setelah disahkan, dijaga trigger database.
- Penerima bukti harus berbeda dari pengunggahnya; tanda malware dicari di seluruh isi berkas.
- Laporan yang ditarik tetap terlihat; isi laporan memuat versi setiap objek.
- Dasbor Pemilik Kontrol hanya menghitung miliknya; Administrator tidak dapat memakai copilot; versi templat di log sama dengan berkasnya.
- Pustaka JWT `python-jose` diganti `PyJWT` dan Vite dinaikkan ke versi 6 karena kerentanan yang diketahui.
- Korpus: 16 dokumen (dan 3 folder kosong) yang tidak relevan, ganda, atau rusak segmentasinya dikeluarkan; "23 Tahun 1999" diperbaiki menjadi 24/3/PBI/2022; tanggal dan penerbit dilengkapi dari berkas resminya.
- Bug lama yang ditemukan saat uji layar: panel *Susun draf* copilot tidak pernah tampil, daftar bukti pada *Kontrol saya* tercetak berulang, dan pilihan *Pasal penetap* kosong setelah publikasi.

## Memasang di proyek yang sudah ada

1. Cadangkan database dan folder `storage/`.
2. Salin isi paket ke folder utama proyek dan pilih **timpa**. `.env` Anda tidak tersentuh.
3. Jalankan `hapus_berkas_lama.bat` (Windows) atau `sh hapus_berkas_lama.sh` dari folder utama proyek, lalu hapus kedua skrip itu.
4. Di `.env`: `ACCESS_TOKEN_EXPIRE_MINUTES=30`, `AGENT_ENABLED=false`, `AGENT_ALLOW_INTERNAL_DATA=false`, `AGENT_SEND_EVIDENCE_TEXT=false`. Baris lain dapat dibandingkan dengan `.env.example`.
5. `docker compose up -d --build` (migrasi 022 berjalan sendiri), lalu di folder `web`: `npm ci` dan `npm run dev`.
6. `docker compose exec api python -m seed.validate`. Semua pengguna perlu masuk ulang.

## Berkas baru

| Lokasi | Isi |
|---|---|
| `.dockerignore` | rahasia dan berkas lokal tidak masuk image |
| `CHANGELOG_TAHAP4.md` | dokumen ini |
| `alembic/versions/022_frd_completion.py` | migrasi: semua tabel, kolom, dan trigger baru |
| `app/compliance/campaigns.py` | kampanye asesmen |
| `app/compliance/deadlines.py` | jadwal kemunculan kewajiban |
| `app/compliance/evidence_requests.py` | permintaan bukti |
| `app/compliance/obligation_schema.py` | skema kewajiban lengkap (FRD §11.3) dan pembacaan tenggat |
| `app/compliance/ownership.py` | riwayat dan konfirmasi kepemilikan |
| `app/compliance/report_export.py` | ekspor laporan PDF/DOCX/CSV, Indonesia dan Inggris |
| `app/compliance/scheduled.py` | pekerjaan harian: eskalasi, kedaluwarsa, aktivasi |
| `app/corpus/amendments.py` | pembaca instruksi peraturan perubahan |
| `app/corpus/fetcher.py` | ambil satu URL terkurasi (pengganti crawler) |
| `app/corpus/units.py` | pemecahan ayat, huruf, angka |
| `app/platform/events.py` | sembilan event kontrak antarkelompok dan penangannya |
| `app/platform/notify.py` | notifikasi dalam aplikasi |
| `data/kurasi/README.md` | cara mengisi daftar kurasi |
| `data/kurasi/daftar_kurasi.csv` | daftar kurasi peraturan resmi |
| `docker-compose.prod.yml` | susunan produksi |
| `docker/nginx/Dockerfile` | image web produksi |
| `docker/nginx/certs/.gitkeep` | tempat sertifikat |
| `docker/nginx/nginx.conf` | TLS dan proksi API |
| `requirements-dev.txt` | alat lint dan audit |
| `ruff.toml` | aturan lint |
| `scripts/backup.sh` | cadangan database dan berkas |
| `seed/enrichment.py` | data demo untuk fitur baru |
| `seed/organisations_extra.yaml` | profil organisasi kedua |
| `tests/test_frd_completion.py` | 36 tes fitur baru |
| `web/src/KewajibanForm.tsx` | formulir skema kewajiban lengkap |
| `web/src/Notifikasi.tsx` | lonceng notifikasi |
| `web/src/TarikUrl.tsx` | ambil dari situs resmi |
| `web/src/UnggahBukti.tsx` | formulir unggah bukti |
| `web/src/pages/Kampanye.tsx` | halaman kampanye asesmen |
| `web/src/pages/PermintaanBukti.tsx` | halaman permintaan bukti |
| `web/src/pages/Tenggat.tsx` | halaman tenggat & kepemilikan |

Korpus (folder baru di `data/korpus/`): `1_POJK_04_2021-57031f`, `24_3_PBI_2022-9b71b1`, `POJK_25_TAHUN_2026-18d7dc`, `UU_21_TAHUN_2011-3eb11e`, `UU_3_TAHUN_2011-8c1d14`, `UU_7_TAHUN_2011-a73f76`.

## Berkas yang diubah

| Folder | Berkas |
|---|---|
| (folder utama) | `.env.example`, `.gitattributes`, `.gitignore`, `Dockerfile`, `Makefile`, `README.md`, `docker-compose.yml`, `render.yaml`, `requirements.txt` |
| `.github/workflows/` | `ci.yml` |
| `app/` | `api_docs.py`, `main.py`, `worker.py` |
| `app/agent/` | `pipeline.py`, `prompts.py`, `router.py` |
| `app/ai/` | `gateway.py` |
| `app/compliance/` | `applicability.py`, `auditor.py`, `executive.py`, `findings.py`, `models.py`, `reporting.py`, `router.py`, `services.py`, `status.py` |
| `app/copilot/` | `router.py`, `services.py` |
| `app/corpus/` | `catalog.py`, `models.py`, `review.py`, `router.py`, `segmenter.py`, `services.py`, `sync.py` |
| `app/platform/` | `auth.py`, `config_service.py`, `governance.py`, `models.py`, `router.py` |
| `app/shared/` | `config.py`, `filescan.py`, `observability.py`, `rbac_matrix.py`, `schemas.py`, `vocabularies.py` |
| `docs/` | `ai_model.md`, `api.md`, `architecture.md`, `data_dictionary.md`, `demo_scenario.md`, `deployment_guide.md`, `erd.md`, `handover.md`, `known_limitations_roadmap.md`, `openapi.json`, `risk_register.md`, `security_privacy_checklist.md`, `synthetic_data.md`, `user_manual.md` |
| `scripts/` | `gen_permissions_ts.py` |
| `seed/` | `data_dictionary.py`, `generate.py`, `run.py`, `scale.py`, `validate.py` |
| `tests/` | `conftest.py`, `test_findings_flow.py`, `test_flagship_flow.py`, `test_governance.py`, `test_rbac_matrix.py`, `test_sod_negative.py`, `test_storage.py`, `test_traceability.py` |
| `web/` | `package-lock.json`, `package.json` |
| `web/src/` | `App.tsx`, `api.ts`, `permissions.ts`, `styles.css`, `types.ts`, `ui.tsx` |
| `web/src/pages/` | `Admin.tsx`, `Audit.tsx`, `Autopilot.tsx`, `Beranda.tsx`, `Copilot.tsx`, `Keberlakuan.tsx`, `Kewajiban.tsx`, `Kontrol.tsx`, `KontrolSaya.tsx`, `Laporan.tsx`, `Regulasi.tsx`, `Sumber.tsx`, `Temuan.tsx` |

Selain itu `dokumen.json` pada setiap folder `data/korpus` yang tersisa (penanda sintetis, tanggal, penerbit).

## Berkas yang dihapus

- `app/corpus/crawler.py`
- `app/corpus/drive.py`
- `web/src/AmbilOtomatis.tsx`
- Folder di `data/korpus/`: `10_TAHUN_2026-b69415`, `11_TAHUN_2026-65f378`, `13_TAHUN_2026-d7c6db`, `16_POJK_04_2020-397689`, `16_TAHUN_2026-33ec95`, `18_TAHUN_2026-a67973`, `1_POJK_04_2021-8c76f5`, `1_TAHUN_2026-954383`, `21_TAHUN_2011-88cfb4`, `21_TAHUN_2026-46b334`, `23_SEOJK_06_2025-16f54e`, `23_TAHUN_2026-0ae3f7`, `23_Tahun_1999-9130a1`, `24_TAHUN_2026-04926f`, `25_TAHUN_2026-1ee67f`, `28_TAHUN_2026-2c6536`, `33_TAHUN_2026-e574f5`, `3_TAHUN_2011-b63ced`, `4_2023-af1ca2`, `4_TAHUN_2023-a9ee4f`, `5_TAHUN_2026-9a5ff4`, `6_TAHUN_2026-8ca303`, `7_TAHUN_2011-c6b127`, `7_TAHUN_2026-a7270e`, `NOMOR_15_TAHUN_2026-d88329`
