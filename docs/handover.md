# Dokumen Serah Terima (Handover) — RCIP

Capstone 01 V-TEKI × UKDW · Regulatory & Compliance Intelligence Platform · status: siap demonstrasi akhir (Gate G6).

Dokumen ini adalah deliverable **Handover document** (proposal V-TEKI hal. 22) dan bagian dari dokumentasi final serta serah terima Minggu 16 (FRD §16.3). Isinya dua bagian:

- **Bagian A — Status deliverable capstone**: deliverable, baseline enterprise, ukuran keberhasilan, hasil uji.
- **Bagian B — Panduan untuk kelompok penerima**: cara memahami, menjalankan, dan melanjutkan aplikasi.

Versi utama dokumen ini adalah berkas `docs/handover.md` di repository. Versi PDF hanyalah salinan pada hari serah terima; bila ada perubahan, perbarui berkas ini dulu, lalu buat ulang PDF-nya.

| Dokumen | Fungsi | Rujukan TRD |
|---|---|---|
| `README.md` | Instalasi, konfigurasi `.env`, API key, menjalankan aplikasi, akun, fitur per peran | §14.2 Penyiapan lokal |
| `docs/deployment_guide.md` | Upgrade, backup/restore, operasional, troubleshooting (setara runbook) | §14.6 Runbook |
| `docs/handover.md` (dokumen ini) | Status deliverable + panduan serah terima | — |

## Bagian A — Status deliverable capstone

### 1. Ringkasan

RCIP adalah aplikasi web yang menjaga rantai bukti kepatuhan sebagai relasi basis data: *pasal pada versi tertentu → keberlakuan → kewajiban → risiko/kontrol → bukti → asesmen → temuan → remediasi → persetujuan → laporan → audit*. AI hanya menyusun draf; enam titik kendali maker-checker ditegakkan di aplikasi dan di database.

### 2. Status deliverable (proposal V-TEKI hal. 22)

| Kelompok | Deliverable | Lokasi / status |
|---|---|---|
| Produk | Working web application | `app/` (API) + `web/` (frontend) ✅ |
| Produk | Integrated end-to-end workflow | `docs/demo_scenario.md` (17 langkah), `tests/test_flagship_flow.py` ✅ |
| Produk | Management dashboard | Beranda (FRD §14) ✅ |
| Produk | Demonstration scenario | `docs/demo_scenario.md` ✅ |
| Teknis | Source code | repositori ini ✅ |
| Teknis | Architecture diagram | `docs/architecture.md` (C4 L1–L3 + sekuens) ✅ |
| Teknis | Database schema | `alembic/versions/001–018`, `docs/erd.md`, `docs/data_dictionary.md` (dibangkitkan) ✅ |
| Teknis | API documentation | `docs/api.md` + `docs/openapi.json` (dibangkitkan), Swagger `/docs` ✅ |
| Teknis | AI/model documentation | `docs/ai_model.md` ✅ |
| Teknis | Synthetic data & data dictionary | `seed/generate.py`, `docs/synthetic_data.md`, `docs/data_dictionary.md` ✅ |
| Teknis | Automated tests | `tests/` — 183 test, CI `.github/workflows/ci.yml` ✅ |
| Teknis | Deployment guide | `docs/deployment_guide.md` ✅ |
| Bisnis | Functional Requirement Specification | RCIP-FRD-001 (dokumen tim) ✅ |
| Bisnis | Technical Requirement Specification | RCIP-TRD-001 (dokumen tim) ✅ |
| Bisnis | User manual | `docs/user_manual.md` ✅ |
| Bisnis | Product pitch deck | ✅ deck 15 slide dalam bentuk PowerPoint (.pptx), disimpan tim di luar repository |
| Bisnis | Final demonstration video | ⬜ direkam tim mengikuti `docs/demo_scenario.md` |
| Bisnis | Handover document | dokumen ini ✅ |
| Governance | Risk register | `docs/risk_register.md` ✅ |
| Governance | Security & privacy checklist | `docs/security_privacy_checklist.md` ✅ |
| Governance | AI evaluation report | `docs/ai_evaluation_report.md` (+ `.json`, dibangkitkan) ✅ |
| Governance | Audit-trail demonstration | halaman Jejak audit, timeline temuan, demo langkah 15 ✅ |
| Governance | Known limitations & roadmap | `docs/known_limitations_roadmap.md` ✅ |

### 3. Enterprise baseline (proposal hal. 21)

| Komponen | Implementasi |
|---|---|
| Web-based application | React 18 + FastAPI |
| Clear user roles | 8 persona (FRD §4), matriks izin di server; multi-peran per akun dengan aturan SoD peran |
| Authentication & authorization | JWT, PBKDF2, RBAC, lingkup pemilik, rate limit |
| Configurable workflow | Parameter runtime teraudit (`platform.config`): jendela remediasi, ambang AI, SLA, batas berkas & login |
| API-first integration | `/api/v1`, OpenAPI, kontrak `citations/resolve` |
| Data validation | Pydantic + CHECK/FK/trigger DB + `seed.validate` |
| Human-in-the-loop | AI_DRAFT, 6 titik kendali, konfirmasi tinjauan keyakinan rendah |
| Explainable AI / reason code | frasa pendukung disorot, model/templat/grounding/keyakinan; kode alasan keberlakuan |
| Audit trail | append-only, sebelum/sesudah, correlation ID, ekspor CSV |
| Logging & monitoring | log JSON per permintaan, `ai_call_log`, `/metrics` |
| Error handling | amplop RFC 7807 + `offending`, tanpa kebocoran stack trace |
| Security controls | lihat checklist |
| Privacy protection | data sintetis, aturan data AI |
| Automated testing | 183 test + CI |
| Deployment documentation | `deployment_guide.md` |
| User manual | `user_manual.md` |
| Technical documentation | `architecture.md`, `ai_model.md`, `api.md`, `data_dictionary.md` |
| Product demonstration | `demo_scenario.md` |

### 4. Ukuran keberhasilan (FRD §2.4) — status terukur

| ID | Target | Hasil | Bukti |
|---|---|---|---|
| SM-01 | 30–50 dokumen, ≥8 per sumber | 30 (OJK 14, BI 8, JDIH 8) — sintetis | `seed.generate`, Beranda |
| SM-02 | ≥90% batas Pasal benar | segmenter lulus uji unit; belum diuji pada 10 PDF nyata | `test_segmenter_hierarchy` |
| SM-03 | 100% relasi diketahui tercatat | 1/1 relasi pencabutan di dataset demo | `corpus.relationship` |
| SM-04 | recall diff ≥95% pada ≥4 rantai | 100% (8/8) pada 5 rantai | `ai_evaluation_report.md` §3 |
| SM-05 | keputusan keberlakuan lengkap | sitasi ≥1, alasan, pemilik, persetujuan diwajibkan | `test_applicability_maker_checker_and_profile_change` |
| SM-06 | ≥40 kewajiban tervalidasi | 45 di dataset demo | `seed.validate` |
| SM-07 | kewajiban berlaku dipetakan atau ditandai kesenjangan | kesenjangan dihitung & dipindai menjadi temuan | Beranda, `gaps/scan` |
| SM-08 | ≥10 temuan, ≥3 ditutup, ≥1 dibuka kembali | 15 / 6 / 1 | dataset demo |
| SM-09 | 100% jawaban copilot bersitasi | 100% | evaluasi §4 |
| SM-10 | 100% dari 10 pertanyaan luar korpus ditolak | 100% | evaluasi §4 |
| SM-11 | angka laporan dapat di-drill | `referenced_object_versions`, `drill` dasbor, drill-through rantai | `test_report_maker_checker_and_immutability` |
| SM-12 | 100% event audit lengkap | aktor, aksi, objek, waktu, sebelum/sesudah, correlation ID | `governance.audit` |
| SM-13 | 0 persetujuan diri dari ≥12 percobaan | 0 dari 16 | `tests/test_sod_negative.py` |
| SM-14 | kontrak stabil di CI | contract test `citations/resolve` + CI | `test_contract_citation_resolve` |

### 5. Hasil pengujian

`pytest -q` → **183 passed**, dijalankan pada DB baru hasil migrasi + seed dan pada DB tim yang di-upgrade 015→018 (setelah integrasi peran Administrator, Auditor Internal, Eksekutif, dan Pemilik Kontrol). Alur UI (ekstraksi → validasi → kontrol → bukti → asesmen → sign-off → remediasi → penutupan → laporan, serta reviu perubahan, keberlakuan, penjelasan AI, pembukaan kembali kewajiban, dan konfigurasi admin) diuji di browser selama pengembangan; skrip pengujian UI tidak disimpan di repository, sehingga pengujian otomatis yang dapat diulang ada di level API (`tests/`) dan build TypeScript di CI. `python -m seed.validate` → 15/15 invarian terpenuhi.

| Berkas test | Cakupan |
|---|---|
| `test_unit.py` | segmenter, diff, grounding, ekstraktor, SoD |
| `test_traceability.py` | invarian ketertelusuran & imutabilitas DB |
| `test_flagship_flow.py` | 16 langkah end-to-end, kontrak, RBAC |
| `test_findings_flow.py` | remediasi→penutupan, SoD penutupan, jendela severity, risk acceptance, asesmen & sign-off, laporan, audit, lingkup pemilik |
| `test_governance.py` | titik 1 & 2, propagasi dampak, reopen, profil, konfigurasi, scan berkas, rate limit, correlation ID, relasi & taksonomi |
| `test_sod_negative.py` | SM-13: 16 percobaan persetujuan diri |
| `test_ai_evaluation.py` | recall diff, guardrail grounding, regresi ekstraktor, human override draf AI (suntingan tercatat di audit, keluaran mentah AI tetap ada) |
| `test_synthetic_data.py` | generator reproducible & idempoten, validator, evaluasi copilot |
| `test_rbac_matrix.py` | matriks izin per peran (FRD §4.2) |
| `test_analyst.py`, `test_frd_alignment.py`, `test_renumber_status_manual.py`, `test_withdrawal_status.py` | sumber regulasi, URL asal & tanggal pengambilan, tarik versi, relasi, status dokumen, jalur manual kewajiban |
| `test_executive_owner.py` | Beranda eksekutif (postur, tren) dan Kontrol saya (ringkasan, self-assessment) |
| `test_auditor_role.py` | ruang auditor: ketertelusuran dua arah, verifikasi hash bukti, kelengkapan jejak audit, hanya-baca |
| `test_admin_taxonomy.py`, `test_masking.py` | aturan taksonomi oleh Administrator; penyamaran data di ekspor audit |
| `test_integrasi_peran.py` | penonaktifan pengguna dengan objek yatim, persetujuan sumber oleh Manajer, penolakan kombinasi peran (SoD) |

### 6. Struktur repositori

```
app/            API: platform (auth, audit, config), corpus (Group A), compliance (Group B), ai, copilot, shared
alembic/        migrasi 001 (skema dasar) · 002 (temuan/asesmen/laporan) · 003 (titik 1–2, relasi, taksonomi, config) · 004 (OCR) · 005–008 (metadata dokumen, status akun, pelengkap analis) · 009–010 (posisi hukum) · 011 (URL asal) · 012 (relasi SUPERSEDES) · 013 (detail temuan) · 014 (penyesuaian FRD: tanggal pengambilan, persetujuan tarik versi, pasal terdampak relasi, change set lintas dokumen, nomor kanonik) · 015 (dasar status dokumen & override, FR-RKM-010) · 016 (self-assessment Pemilik Kontrol) · 017 (multi-peran per akun) · 018 (aturan taksonomi)
seed/           seed minimal, generator data sintetis, validator, data dictionary, ground truth
tests/          test otomatis + tests/ai (dataset evaluasi)
web/            frontend React (src/pages per halaman, ui.tsx komponen bersama)
docs/           seluruh deliverable dokumen
```

### 7. Akun demo

`analyst`, `officer`, `officer2`, `owner`, `owner_it`, `owner_ops`, `owner_fin`, `legal`, `manager`, `manager2`, `auditor`, `executive`, `admin` — password = nama pengguna + `123` (mis. `analyst123`, `officer2123`) (akun `*2` dan `owner_*` hanya ada di dataset hasil generator).

### 8. Pemeliharaan

- Setelah mengubah skema: buat migrasi baru di `alembic/versions`, lalu `python -m seed.data_dictionary`.
- Setelah mengubah endpoint: `python -m app.api_docs`.
- Setelah mengubah AI: `python -m app.ai.evaluate`; jangan menyetel pada `tests/ai/heldout_extraction.yaml`.
- Riwayat perubahan per tahap: `CHANGELOG_TAHAP2.md`, `CHANGELOG_TAHAP3.md`.

### 9. Keputusan terbuka

Keputusan yang masih perlu dikonfirmasi mentor: jendela remediasi MEDIUM (90 hari) dan LOW (180 hari) adalah asumsi tim; ambang cakupan copilot 0,5; perlakuan keputusan keberlakuan lama sebagai APPROVED (warisan) saat migrasi.

---

## Bagian B — Panduan untuk kelompok penerima

Bagian ini untuk kelompok yang melanjutkan RCIP: apa yang sudah ada, bagaimana menjalankannya, dan apa yang perlu dijaga atau dilanjutkan. Langkah teknis lengkap ada di `README.md`.

### 10. Gambaran umum

RCIP membantu lembaga keuangan mengikuti regulasi OJK, BI, dan JDIH dengan menyimpan setiap klaim kepatuhan sebagai rantai relasi yang bisa ditelusuri mundur sampai pasal sumbernya. Aplikasi berjalan penuh **tanpa API key**.

Masalah yang diselesaikan (FRD §2.1): pemantauan peraturan masih manual, perubahan pasal sulit dilacak, keputusan "berlaku atau tidak" sering tanpa alasan tertulis, dan bukti kepatuhan tersebar di spreadsheet dan email.

Tiga prinsip yang menjaga rantai kepatuhan:

- **AI hanya menyusun draf.** Hasil AI berstatus `AI_DRAFT`, harus lolos *grounding check*, dan wajib ditinjau manusia.
- **Maker-checker di 6 titik kendali.** Pembuat tidak bisa menyetujui pekerjaannya sendiri; dijaga di kode aplikasi dan CHECK constraint database.
- **Tidak bisa diubah diam-diam.** Versi peraturan terbit, persetujuan, dan jejak audit dikunci trigger PostgreSQL.

| Peran | Tugas utama |
|---|---|
| Analis Regulasi | Memasukkan peraturan, memeriksa teks pasal, menilai perubahan, mengusulkan relasi |
| Peninjau Hukum | Menjawab eskalasi dengan posisi hukum bersitasi pasal |
| Pejabat Kepatuhan | Keberlakuan, kewajiban, risiko/kontrol, asesmen, temuan, draf laporan |
| Manajer Kepatuhan | Penyetuju di 6 titik kendali, relasi, sumber, penarikan versi |
| Pemilik Kontrol | Mengunggah bukti dan mengerjakan remediasi untuk kontrol miliknya |
| Auditor Internal | Menelusuri dan memverifikasi (hanya baca) |
| Eksekutif | Melihat postur kepatuhan |
| Administrator Sistem | Pengguna, peran, konfigurasi, taksonomi, status sumber |

Seluruh data organisasi, pengguna, bukti, dan temuan adalah **sintetis** (organisasi contoh: PT Bank Sinar Nusantara). Korpus berisi dokumen sintetis berawalan `S-` ditambah beberapa peraturan publik asli.

### 11. Arsitektur dan teknologi

```
Browser (React 18 + Vite, localhost:5173)
   |  /api  (proxy Vite)
   v
[ Docker Compose di laptop ]
   API · FastAPI (port 8000, /api/v1, JWT + RBAC + SoD, AI Gateway) ----> PostgreSQL 16
   Worker · Celery (outbox tiap 10 dtk, aktivasi tiap jam) ------------> PostgreSQL 16
   Worker · Celery ----> Redis 7 (antrean tugas)
   Folder proyek di-mount: kode · data/korpus · storage/ · .env

AI Gateway ----> OpenAI (hanya bila OPENAI_API_KEY diisi)
```

| Lapisan | Teknologi | Lokasi | Catatan |
|---|---|---|---|
| Frontend | React 18, TypeScript, Vite 5 | `web/` | Port 5173; Vite meneruskan `/api` ke `localhost:8000` |
| API | Python 3.11, FastAPI, SQLAlchemy 2, Pydantic 2 | `app/`, layanan `api` | Port 8000; REST `/api/v1`, JWT Bearer; Swagger di `/docs` |
| Database | PostgreSQL 16 | layanan `postgres` (`rcip_postgres`) | Skema `corpus`, `compliance`, `platform`; migrasi Alembic 001–018 |
| Tugas latar | Celery 5 + Redis 7 | layanan `worker`, `redis` | Kirim event outbox tiap 10 detik; aktivasi dokumen jatuh tempo tiap jam |
| Penyimpanan berkas | Folder lokal `storage/` | volume proyek | MinIO ada di kode tetapi dinonaktifkan di `docker-compose.yml` |
| OCR | Tesseract (`ind`, `eng`) | image Docker | Membaca PDF hasil pindaian |
| AI | AI Gateway | `app/ai/gateway.py` | `rule-based-v2` bawaan; OpenAI opsional lewat `OPENAI_API_KEY` |
| CI | GitHub Actions | `.github/workflows/ci.yml` | Migrasi, seed, validate, pytest, build frontend di setiap push/PR |

Keputusan arsitektur penting:

- **Aturan bisnis dijaga dua kali**: kode memeriksa hak akses (`require()` berdasarkan `app/shared/rbac_matrix.py`) dan maker-checker (`enforce_maker_checker`); database mengulang lewat CHECK constraint dan trigger imutabilitas.
- **Satu pintu AI**: tidak ada kode fitur yang memanggil model AI langsung; semuanya lewat `app/ai/gateway.py`, yang mencatat setiap panggilan di `platform.ai_call_log`.
- **Error seragam**: `error_code` + `message` (RFC 7807), tanpa kebocoran stack trace.
- **Migrasi otomatis**: container `api` menjalankan `alembic upgrade head` setiap menyala, lalu mengimpor korpus tim dari `data/korpus`.

Diagram C4 dan sekuens lengkap: `docs/architecture.md`.

### 12. Status fitur

Alur inti dari pasal sampai laporan sudah berjalan lengkap. Yang belum ada sebagian besar otomatisasi lanjutan dan rincian FRD di luar lingkup MVP; semuanya tercatat di `docs/known_limitations_roadmap.md`.

**Sudah berjalan**

| Area | Fitur | Kode utama |
|---|---|---|
| Korpus | Registri sumber (maker-checker), daftar dokumen dengan format nomor per jenis instrumen, ubah data dokumen lewat tombol **Ubah** per dokumen, unggah versi PDF/TXT dengan URL asal wajib, OCR, segmentasi sampai Pasal, konfirmasi/koreksi teks, publikasi, versi imutabel, deteksi duplikat SHA-256, penarikan versi | `app/corpus/router.py`, `segmenter.py`, `sources.py` |
| Perubahan | Diff per pasal, penanda material, penilaian Analis, eskalasi hukum, konfirmasi Manajer (titik 1), penandaan dampak hilir | `app/corpus/diff_engine.py`, `review.py` |
| Relasi & status | Relasi mengubah/mencabut/mencabut sebagian/menggantikan/merujuk, catatan & minta revisi Legal, persetujuan Manajer, status dokumen otomatis dan override berjustifikasi | `app/corpus/review.py` |
| Taksonomi & katalog | Label saran otomatis, aturan klasifikasi oleh Admin, katalog dan detail peraturan | `app/corpus/catalog.py` |
| Keberlakuan | Profil organisasi, saran aturan + kode alasan, keputusan bersitasi, eskalasi hukum, persetujuan (titik 2), tinjau ulang | `app/compliance/applicability.py` |
| Kewajiban | Ekstraksi `rule-based-v2` + grounding, susun manual, validasi, eskalasi hukum, persetujuan (titik 3), *Mengapa AI mengusulkan ini?*, telusur rantai | `app/compliance/router.py`, `app/ai/gateway.py` |
| Posisi hukum | Jawaban Legal berversi dengan sitasi wajib untuk perubahan, keberlakuan, kewajiban | `app/compliance/legal_position.py` |
| Kontrol & bukti | Risiko, kontrol, pemilik, pemetaan ke kewajiban, unggah dan tinjau bukti, self-assessment Pemilik Kontrol | `app/compliance/router.py`, `owner.py` |
| Asesmen | Kesimpulan efektivitas desain/operasional, temuan otomatis bila tidak efektif, sign-off (titik 4) | `app/compliance/router.py` |
| Temuan | Pindai kesenjangan, catat temuan, remediasi, perpanjangan, penutupan (titik 5), terima risiko, buka kembali | `app/compliance/findings.py` |
| Laporan | Draf 10 bagian dengan kutipan pasal, penerbitan (titik 6), laporan lama otomatis digantikan, tarik laporan, cetak PDF via browser | `app/compliance/reporting.py` |
| Dasbor | Beranda dan Beranda Eksekutif | `app/compliance/reporting.py`, `executive.py` |
| Copilot | Tanya regulasi bersitasi, penolakan di luar korpus, antrean tinjauan jawaban | `app/copilot/` |
| Tata kelola | Login JWT, RBAC 8 peran + multi-peran, SoD, jejak audit append-only + ekspor CSV tersamar, konfigurasi runtime teraudit, metrik, ruang auditor | `app/platform/`, `app/compliance/auditor.py` |
| Sinkronisasi tim | Ekspor/impor korpus otomatis lewat `data/korpus` | `app/corpus/sync.py` |

**Sebagian**

| Fitur | Yang sudah ada | Yang belum |
|---|---|---|
| Ekstraksi lewat LLM | Kode OpenAI di AI Gateway | Belum diaktifkan dan belum dievaluasi (tidak ada API key) |
| Multi-peran per akun | Server dan menu Administrasi | Sebagian besar halaman masih mengikuti peran utama |
| Deteksi duplikat | Berkas identik ditolak `DUPLICATE_SUSPECTED` | Keputusan Analis dan relasi `REISSUE_OF` (FR-RKM-002, E2.3) |
| Penyimpanan berkas | Folder lokal `storage/` | MinIO dinonaktifkan; untuk cloud, `app/shared/storage.py` perlu mendukung HTTPS (`secure=False` saat ini) |
| Akun | Rate limit login | Penguncian akun, ganti password, MFA |

**Belum diimplementasikan (utama)**: pengambilan peraturan otomatis lewat URL terjadwal dan segmentasi Ayat/Huruf; copilot generatif dan ringkasan perubahan oleh AI; kampanye asesmen dan permintaan bukti; notifikasi email/in-app; aksi khusus Legal untuk menolak tafsir draf AI; ekspor laporan PDF/DOCX dari server; `docker-compose.prod.yml` dan uji beban.

### 13. Modul kunci dan aturan kerja

| Folder / berkas | Isi | Kapan disentuh |
|---|---|---|
| `app/main.py` | Titik masuk API, daftar router, `/health`, impor korpus saat start | Menambah router |
| `app/corpus/` | Sumber, dokumen, versi, segmentasi, diff, tinjauan perubahan & relasi, katalog, sinkronisasi | Fitur Pusat Regulasi |
| `app/compliance/` | Keberlakuan, kewajiban & kontrol, posisi hukum, temuan, laporan & dasbor, eksekutif, auditor, pemilik | Fitur Kepatuhan |
| `app/copilot/` | Tanya regulasi retrieval-only + tinjauan jawaban | Copilot |
| `app/ai/` | `gateway.py` (satu-satunya pintu AI), templat prompt, `evaluate.py` | Mengaktifkan/mengganti model AI |
| `app/platform/` | Login & JWT (`auth.py`), RBAC (`permissions.py`), maker-checker (`governance.py`), audit, konfigurasi, pengguna | Hak akses, keamanan |
| `app/shared/` | `config.py` (.env), `database.py`, `rbac_matrix.py` (sumber tunggal hak akses), `storage.py`, `masking.py`, `vocabularies.py` | Aturan lintas modul |
| `alembic/versions/` | Migrasi 001–018 | **Setiap** perubahan skema: buat migrasi baru `019_...`, jangan ubah yang lama |
| `web/src/` | `App.tsx` (menu, login), `api.ts`, `ui.tsx` (komponen & akses halaman), `permissions.ts` (salinan matriks RBAC), `pages/*.tsx` | Tampilan |

Aturan kerja:

- Hak akses baru ditambahkan di `app/shared/rbac_matrix.py`, lalu salinan frontend dibangkitkan ulang dengan `python scripts/gen_permissions_ts.py` (ada test yang memastikan keduanya sama).
- Perubahan skema selalu lewat migrasi Alembic baru; migrasi berjalan otomatis saat `api` menyala.
- Gunakan branch fitur + pull request ke `main`; CI harus hijau sebelum merge. Tambahkan file dengan `git add <file>` spesifik, bukan `git add .`.

### 14. Informasi akses

| Item | Nilai |
|---|---|
| Repository | https://github.com/vivianawahyu-alt/RCIP_Platform (branch `main`) |
| Hak akses GitHub | Pemilik repo menambahkan anggota kelompok penerima sebagai *collaborator* (Settings → Collaborators) |
| Frontend | http://localhost:5173 |
| API + Swagger | http://localhost:8000/docs |
| Health check | http://localhost:8000/health |
| Database | `localhost:5432`, database `rcip_db`, user `rcip`, password = `POSTGRES_PASSWORD` di `.env` masing-masing |
| Database test | `rcip_test` (dibuat otomatis oleh pytest) |

Aplikasi belum di-hosting; setiap anggota menjalankannya di laptop sendiri. File `.env` tidak diserahkan lewat Git: kelompok penerima membuatnya dari `.env.example` (README bagian 3). Akun aplikasi dan password ada di bagian 7 dokumen ini dan README bagian 8 (password = nama pengguna + `123`); wajib diganti sebelum aplikasi dibuka ke jaringan lain.

### 15. Konfigurasi penting

| Variabel `.env` | Wajib | Catatan |
|---|---|---|
| `POSTGRES_USER`, `POSTGRES_DB` | Ya | `rcip`, `rcip_db` |
| `POSTGRES_PASSWORD` + password di `DATABASE_URL` | Ya | Harus **sama**; hanya dipasang saat volume database pertama kali dibuat, jangan diganti setelahnya |
| `DATABASE_URL` | Ya | Host `postgres` (nama layanan Docker), bukan `localhost` |
| `JWT_SECRET_KEY` | Ya | ≥ 32 karakter acak (`scripts/gen_secret_key.py`) |
| `ENVIRONMENT` | – | `production` membuat API menolak start dengan secret lemah |
| `OPENAI_API_KEY`, `LLM_MODEL_NAME` | Tidak | Kosong = `rule-based-v2` |
| `CORPUS_SYNC_AUTO` | Tidak | Bawaan `true`; tidak tertulis di `.env.example` |
| `MINIO_*` | Tidak | MinIO dinonaktifkan; nilainya tidak dipakai |

**Data awal**

| Pilihan | Perintah | Hasil |
|---|---|---|
| Data minimal | `python -m seed.run` | 8 akun + profil organisasi + korpus tim; data kepatuhan kosong |
| Dataset demo lengkap | `CORPUS_SYNC_AUTO=false` sebelum `api` pertama kali menyala, lalu `python -m seed.generate --seed 42` dan `python -m seed.validate` | 13 akun, 30 dokumen sintetis, semua status kepatuhan terisi |

Tanpa `CORPUS_SYNC_AUTO=false`, generator tidak membuat data apa pun karena korpus tim sudah terimpor lebih dulu. Menyalakan kembali `CORPUS_SYNC_AUTO=true` setelah generator selesai hanya menambah dokumen nyata dari korpus tim, tanpa duplikasi.

**Sinkronisasi korpus (`data/korpus`)**

- Tersinkron: dokumen, versi, teks pasal, berkas, label taksonomi — setelah folder itu di-commit, di-push, di-pull, dan `api` di-restart.
- **Tidak** tersinkron: akun, relasi dan status dokumen, keberlakuan, kewajiban, kontrol, bukti, asesmen, temuan, laporan, jejak audit.
- Karena itu data antar laptop pasti berbeda. Untuk menyamakan: salin database (`pg_dump` + folder `storage/`, README bagian 11) atau gunakan satu server bersama.

**AI**: tanpa API key, keyakinan ekstraksi selalu 0,60 (di bawah ambang `ai.confidence_floor` 0,70) sehingga setiap draf wajib ditinjau. Dengan `OPENAI_API_KEY`, hanya ekstraksi kewajiban yang memakai LLM; copilot tetap retrieval-only. Parameter runtime (ambang AI, jendela remediasi, SLA, batas berkas dan login) diatur Admin di menu **Administrasi** dan tercatat di audit.

### 16. Kondisi saat serah terima

Kode `main` diuji ulang pada instalasi bersih (clone baru, database kosong) pada 4 Desember 2026:

| Pemeriksaan | Hasil |
|---|---|
| Migrasi database | `001` → `018_taxonomy_rule` tanpa error |
| Impor korpus tim saat `api` menyala | 34 dokumen, 38 versi |
| `seed.run` + login 8 akun lewat API | Berhasil |
| `pytest -q` | 183 passed |
| `seed.generate --seed 42` + `seed.validate` (dengan `CORPUS_SYNC_AUTO=false`) | Berhasil; 15/15 invarian terpenuhi |
| `npm install` + `npm run build` | Berhasil, tanpa error TypeScript (termasuk perbaikan form dokumen) |

Semua branch fitur (`fiturAnalyst`, `fiturLegal`, `fiturrole`, `integrasi-4-peran`, `katalog`, `keamanan-db`, `perbaikan-korpus`, `perbaikan-login`, `testingManager`) sudah tergabung ke `main`.

Tidak ada database bersama. Database paling lengkap ada di laptop pengembang (dataset demo + hasil uji coba tim); bila diperlukan, minta salinan `pg_dump` dan folder `storage/` lewat Google Drive, bukan lewat Git. Di luar repository (minta ke tim): FRD (RCIP-FRD-001), TRD (RCIP-TRD-001), pitch deck (PowerPoint .pptx), dan laporan akhir.

### 17. Catatan penting dan rekomendasi kelanjutan

| Perhatian | Alasan | Yang dilakukan |
|---|---|---|
| Jangan `docker compose down -v` / `make clean` | Menghapus volume database | Pakai `docker compose stop` / `down` tanpa `-v` |
| Jangan mengganti `POSTGRES_PASSWORD` setelah database dibuat | API tidak tersambung (*password authentication failed*) | Pertahankan password lama |
| Jangan mengubah migrasi lama | Database yang sudah berjalan tidak ikut berubah | Buat migrasi baru |
| Jangan memakai satu volume database untuk dua versi kode | Muncul *Can't locate revision* dan `api` berhenti | Cadangkan, hapus volume itu saja, isi data ulang |
| Jangan commit `.env`, file `.sql`, `storage/`, `web/dist/` | Rahasia / data lokal | Sudah di `.gitignore`; `git add <file>` spesifik |
| Hak akses baru | Server dan frontend punya salinan matriks RBAC | Ubah `rbac_matrix.py`, lalu `python scripts/gen_permissions_ts.py` |
| Port API 8000 terbuka ke jaringan | `api` tidak dibatasi ke localhost (berbeda dengan 5432 dan 6379) | Ubah menjadi `127.0.0.1:8000:8000` bila laptop dipakai di jaringan publik |
| Password demo dan `JWT_SECRET_KEY` bawaan | Mudah ditebak, tertulis di README | Ganti sebelum aplikasi dibuka untuk orang lain |
| `npm run dev` dan `uvicorn --reload` | Mode pengembangan | Untuk server: build produksi, HTTPS, compose produksi |

Dokumentasi yang masih perlu diperbarui:

- `docs/deployment_guide.md` bagian 2 opsi (b) belum menyebut `CORPUS_SYNC_AUTO=false`; ikuti README bagian 6.
- `docs/known_limitations_roadmap.md` belum mencatat: duplikat identik langsung ditolak tanpa keputusan Analis/`REISSUE_OF`, dan MinIO dinonaktifkan.

| Prioritas | Pekerjaan berikutnya | Alasan |
|---|---|---|
| 1 | Kurasi korpus resmi 30–50 dokumen publik + ground truth nyata | Klaim akurasi saat ini hanya pada data sintetis |
| 1 | Integrasi LLM + evaluasi ulang dengan dataset dari mentor | Perlu API key/anggaran dari V-TEKI (TRD T-04); kode siap di AI Gateway |
| 1 | Kampanye asesmen dan permintaan bukti | Melengkapi alur FRD W10–W11 |
| 1 | Server bersama (kampus/VPS) | Satu database untuk semua anggota dan mentor (TRD T-02) |
| 2 | Notifikasi otomatis, UI multi-peran penuh, segmentasi Ayat/Huruf | Mengurangi kerja manual |
| 2 | Penguncian akun, ganti password, MFA | Syarat sebelum dipakai di luar demo |
| 2 | Keputusan Analis untuk duplikat + `REISSUE_OF` | Melengkapi FR-RKM-002 |
| 2 | Aksi khusus Legal untuk menolak tafsir draf AI | Persona Peninjau Hukum (FRD §4.1.4) |
| 3 | Ekspor laporan PDF/DOCX dari server, filter tanggal ekspor audit | Kebutuhan auditor |
| 3 | Kesiapan produksi: compose prod, HTTPS, antivirus, enkripsi at-rest, uji beban | Sebelum deployment nyata |
| 3 | Copilot generatif + promosi jawaban menjadi draf rekaman | Setelah LLM aktif |

### 18. Langkah pertama kelompok penerima

- [ ] Mendapat akses *collaborator* ke repository dan clone branch `main`.
- [ ] Membuat `.env` dari `.env.example` dengan password database dan `JWT_SECRET_KEY` sendiri (README bagian 3).
- [ ] Menjalankan `docker compose up -d --build`; `api` berstatus Up dan http://localhost:8000/health menjawab `healthy`.
- [ ] Mengisi dataset demo lengkap (README bagian 6, Opsi B); `seed.validate` menghasilkan 15/15 invarian terpenuhi.
- [ ] Menjalankan `npm install` + `npm run dev`, lalu login dengan kedelapan akun.
- [ ] Menjalankan `docker compose exec api pytest -q` dengan hasil 183 passed.
- [ ] Menjalankan skenario `docs/demo_scenario.md` sekali dari awal sampai akhir.
- [ ] Membaca `docs/known_limitations_roadmap.md` dan memilih prioritas pekerjaan berikutnya.
- [ ] Membuat branch fitur pertama dan pull request kecil untuk memastikan CI hijau.

Pertanyaan terbuka sebelum serah terima: siapa pemilik repository setelah capstone selesai, dan apakah V-TEKI menyediakan server bersama serta API key LLM.
