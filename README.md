# RCIP — Regulatory & Compliance Intelligence Platform

Capstone 01 V-TEKI × UKDW. Aplikasi web yang menjaga rantai bukti kepatuhan sebagai relasi basis data:

**pasal pada versi tertentu → keberlakuan → kewajiban → risiko/kontrol → bukti → asesmen → temuan → remediasi → persetujuan → laporan → audit**

AI hanya menyusun draf. Enam titik kendali *maker-checker* ditegakkan di aplikasi **dan** di database.

| Komponen | Teknologi |
|---|---|
| Backend API | Python 3.11, FastAPI, SQLAlchemy, Alembic (berjalan di Docker) |
| Database | PostgreSQL 16 di Docker — skema `corpus`, `compliance`, `platform`; trigger imutabilitas & CHECK SoD |
| Tugas latar | Celery + Redis (worker di Docker) |
| Frontend | React 18 + TypeScript + Vite (dijalankan dengan Node.js di laptop) |
| OCR | Tesseract (bahasa Indonesia & Inggris, terpasang di image Docker) |
| AI | Ekstraktor kewajiban `rule-based-v2` (bawaan, tanpa API key); LLM OpenAI opsional |

> Dokumen serah terima (handover) — status deliverable, arsitektur, status fitur, catatan lanjutan — ada di [docs/handover.md](docs/handover.md) (salinan PDF dibagikan saat serah terima). README ini fokus pada langkah teknis.

---

## Daftar isi

1. [Prasyarat](#1-prasyarat)
2. [Ambil kode](#2-ambil-kode)
3. [Konfigurasi environment (.env)](#3-konfigurasi-environment-env)
4. [API key dan LLM](#4-api-key-dan-llm)
5. [Menjalankan backend](#5-menjalankan-backend)
6. [Mengisi data awal](#6-mengisi-data-awal)
7. [Menjalankan frontend](#7-menjalankan-frontend)
8. [Akun login per peran](#8-akun-login-per-peran)
9. [Panduan fitur per peran](#9-panduan-fitur-per-peran)
10. [Pengujian](#10-pengujian)
11. [Operasional sehari-hari](#11-operasional-sehari-hari)
12. [Troubleshooting](#12-troubleshooting)
13. [Struktur repository](#13-struktur-repository)
14. [Keamanan](#14-keamanan)
15. [Dokumentasi lain](#15-dokumentasi-lain)

Perintah di README ini ditulis untuk **Windows CMD** (Command Prompt). Untuk Git Bash / Linux / Mac, ganti `copy` → `cp` dan `cd /d D:\...` → `cd /d/...`.

---

## 1. Prasyarat

| Perangkat | Versi | Kegunaan |
|---|---|---|
| Git | terbaru | mengambil kode |
| Docker Desktop (dengan Docker Compose v2) | terbaru | menjalankan PostgreSQL, Redis, API, worker |
| Node.js | 18 ke atas (disarankan 20) | menjalankan frontend |
| RAM | ≥ 8 GB disarankan | Docker + browser |

Port yang harus kosong: **5432** (PostgreSQL), **6379** (Redis), **8000** (API), **5173** (frontend).

PostgreSQL, Redis, Python, dan Tesseract **tidak perlu** dipasang di Windows — semuanya berjalan di dalam Docker.

---

## 2. Ambil kode

```
cd /d D:\
git clone https://github.com/emannuelagrace/capstone_imanuel.git
cd /d D:\capstone_imanuel
```

---

## 3. Konfigurasi environment (.env)

Semua rahasia hanya disimpan di file `.env` (tidak ikut Git). Aplikasi dan Docker Compose **menolak berjalan** bila `DATABASE_URL`, `JWT_SECRET_KEY`, atau `POSTGRES_*` belum diisi.

### 3.1 Salin contoh konfigurasi

```
copy .env.example .env
notepad .env
```

### 3.2 Isi nilai wajib

1. **Password database** — ganti `ganti_dengan_password_database` di **dua tempat** dengan password yang **sama**:
   ```
   POSTGRES_PASSWORD=PasswordAndaDiSini
   DATABASE_URL=postgresql+psycopg://rcip:PasswordAndaDiSini@postgres:5432/rcip_db
   ```
   Gunakan huruf dan angka saja (tanpa `@ : / #`), karena password juga menjadi bagian URL.
2. **JWT secret** — ganti nilai `JWT_SECRET_KEY` dengan teks acak ≥ 32 karakter. Cara membuatnya (setelah `.env` ada):
   ```
   docker compose run --rm --no-deps api python scripts/gen_secret_key.py
   ```
   Salin baris `JWT_SECRET_KEY=...` dari hasilnya ke `.env`.

> Password database hanya dipasang saat volume database **pertama kali** dibuat. Jangan mengganti `POSTGRES_PASSWORD` setelah database terbentuk — aplikasi tidak akan bisa tersambung.

### 3.3 Daftar variabel

| Variabel | Wajib | Contoh / bawaan | Keterangan |
|---|---|---|---|
| `PROJECT_NAME` | – | `Regulatory & Compliance Intelligence Platform (RCIP)` | Nama di dokumentasi API |
| `ENVIRONMENT` | – | `development` | Bila `production`, API menolak start jika `JWT_SECRET_KEY` lemah/bawaan |
| `POSTGRES_USER` / `POSTGRES_DB` | Ya | `rcip` / `rcip_db` | Pengguna dan nama database |
| `POSTGRES_PASSWORD` | Ya | – | Harus sama dengan password di `DATABASE_URL` |
| `DATABASE_URL` | Ya | `postgresql+psycopg://rcip:<password>@postgres:5432/rcip_db` | Host `postgres` = nama layanan Docker |
| `REDIS_URL` | – | `redis://redis:6379/0` | Antrean Celery |
| `JWT_SECRET_KEY` | Ya | – | ≥ 32 karakter acak |
| `JWT_ALGORITHM` | – | `HS256` | |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | – | `30` | Masa berlaku token akses; diperbarui otomatis selama aplikasi dipakai |
| `REFRESH_TOKEN_EXPIRE_DAYS` | – | `7` | Setelah ini pengguna harus masuk lagi |
| `CLAMAV_HOST`, `CLAMAV_REQUIRED` | – | kosong, `false` | Pemindai malware; produksi memakai `clamav` dan `true` |
| `CORS_ORIGINS` | – | `http://localhost:5173` | Alamat web yang boleh memanggil API langsung |
| `FETCH_CONTACT` | – | – | Email kontak saat mengambil berkas dari situs regulator |
| `AGENT_ENABLED`, `AGENT_ALLOW_INTERNAL_DATA`, `AGENT_SEND_EVIDENCE_TEXT` | – | `false` | Asisten AI terjadwal dan data yang boleh dikirim ke LLM |
| `OPENAI_API_KEY` | Tidak | kosong | Lihat [bagian 4](#4-api-key-dan-llm) |
| `LLM_MODEL_NAME` | – | `gpt-4o-mini` | Dipakai hanya bila `OPENAI_API_KEY` diisi |
| `CORPUS_SYNC_AUTO` | – | `true` (bila tidak ditulis) | Sinkronisasi korpus tim lewat folder `data/korpus` (lihat [bagian 6](#6-mengisi-data-awal)) |
| `MINIO_ENDPOINT`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`, `MINIO_BUCKET_NAME` | Tidak | – | Hanya bila memakai server MinIO/S3 sendiri; tanpa itu berkas disimpan di folder `storage/` |

---

## 4. API key dan LLM

**Aplikasi tidak membutuhkan API key apa pun untuk berjalan penuh.**

| Kondisi | Perilaku |
|---|---|
| `OPENAI_API_KEY=` kosong (bawaan) | Ekstraksi kewajiban memakai `rule-based-v2` (berbasis aturan, deterministik, gratis, tanpa internet). Sesuai NFR-13 FRD: seluruh alur tetap berjalan tanpa layanan AI. |
| `OPENAI_API_KEY` diisi | Ekstraksi kewajiban memanggil OpenAI Chat Completions (`LLM_MODEL_NAME`, temperature 0, keluaran JSON) lewat `app/ai/gateway.py`. Container perlu akses internet. Bila panggilan gagal, pengguna tetap bisa memakai jalur manual (**Susun manual**). |

Catatan:
- **Copilot "Tanya regulasi" tidak memakai LLM** dalam kondisi apa pun — jawabannya selalu berupa kutipan pasal (*retrieval-only*).
- Semua hasil AI berstatus `AI_DRAFT`, melewati validasi skema + *grounding check* (kutipan harus persis ada di pasal), dan wajib ditinjau manusia sebelum dipakai.
- Secara bawaan hanya teks peraturan publik yang dikirim ke LLM. Bukti dan profil organisasi baru dikirim bila `AGENT_ALLOW_INTERNAL_DATA=true`, dan itu hanya boleh untuk data sintetis.
- Asisten AI terjadwal mati secara bawaan (`AGENT_ENABLED=false`). Bila dinyalakan, hasilnya hanya ringkasan perubahan, usulan label, draf kewajiban, pra-tinjau bukti, dan narasi draf laporan; tidak satu pun keputusan.
- Setelah mengisi API key: `docker compose up -d` lalu evaluasi ulang dengan `docker compose exec api python -m app.ai.evaluate`.

---

## 5. Menjalankan backend

```
docker compose up -d --build
docker compose ps
```

Tunggu ±1 menit (saat pertama kali, korpus tim diimpor lebih dulu) sampai `postgres` dan `redis` berstatus **healthy**, serta `api` dan `worker` berstatus **Up**.

Saat `api` menyala, dua hal terjadi otomatis:
1. Migrasi database `alembic upgrade head` (001 → 022).
2. Impor korpus tim dari folder `data/korpus` (bila `CORPUS_SYNC_AUTO` tidak `false`).

Cek API:
- Health check: http://localhost:8000/health → `"status":"healthy"`
- Dokumentasi API (Swagger): http://localhost:8000/docs

Bila `api` berstatus *Exited*, lihat penyebabnya: `docker compose logs api --tail 60` (lihat [Troubleshooting](#12-troubleshooting)).

---

## 6. Mengisi data awal

Database baru hanya berisi struktur tabel. **Pilih salah satu** jenis data:

| | Opsi A — Data minimal + korpus tim | Opsi B — Dataset demo lengkap (disarankan untuk serah terima) |
|---|---|---|
| Isi | 8 akun, profil organisasi, korpus dari `data/korpus` | 13 akun, 50 dokumen sintetis (350 pasal, 107 kewajiban, 104 kontrol) dengan **semua status**: keberlakuan, kewajiban, kontrol, bukti, asesmen, temuan, laporan |
| Cocok untuk | Mencoba alur dari nol | Melihat semua fitur langsung terisi, demo, pengujian |

### Opsi A — Data minimal

```
docker compose exec api python -m seed.run
```
Hasil yang benar: `SEED OK — login: analyst/officer/owner/legal/manager/auditor/executive/admin, password = nama pengguna + 123`.

### Opsi B — Dataset demo lengkap

Generator hanya mau berjalan di **database kosong**. Karena korpus tim diimpor otomatis setiap `api` menyala, impor itu harus **dimatikan dulu sebelum `api` pertama kali dinyalakan**:

1. Di `.env`, tambahkan baris:
   ```
   CORPUS_SYNC_AUTO=false
   ```
2. Jalankan (pada instalasi baru, sebelum Opsi A):
   ```
   docker compose up -d --build
   docker compose exec api python -m seed.generate --seed 42
   docker compose exec api python -m seed.scale
   docker compose exec api python -m seed.validate
   ```
   Hasil yang benar: `GENERATE OK (seed=42, ...)` lalu `HASIL: SEMUA INVARIAN TERPENUHI`.
3. (Opsional) Ikutkan juga dokumen nyata dari korpus tim: ubah menjadi `CORPUS_SYNC_AUTO=true` lalu `docker compose restart api`. Dokumen sintetis yang sama dikenali dan tidak diduplikasi.

> Jangan menjalankan Opsi B setelah Opsi A atau setelah `api` menyala dengan `CORPUS_SYNC_AUTO=true`: generator akan menolak (*Korpus tidak kosong*) atau berhenti dengan peringatan *Data sintetis sudah ada*. Untuk dataset terpisah tanpa menyentuh database kerja, lihat [docs/synthetic_data.md](docs/synthetic_data.md) (database `rcip_demo`).

### Tentang `data/korpus` (sinkronisasi korpus tim)

- Setiap perubahan korpus di aplikasi (dokumen, versi, teks pasal, berkas, label) diekspor otomatis ke `data/korpus/<nomor>/` dan diimpor ke laptop lain saat `api` menyala.
- Agar sampai ke laptop lain, folder itu harus di-commit + push, lalu laptop lain `git pull` + `docker compose restart api`. Commit hanya bila tim sepakat.
- **Tidak ikut tersinkron**: akun, relasi dokumen & status dokumen, keberlakuan, kewajiban, kontrol, bukti, asesmen, temuan, laporan, jejak audit. Data ini selalu lokal per laptop.
- Matikan dengan `CORPUS_SYNC_AUTO=false`.

---

## 7. Menjalankan frontend

Buka jendela CMD **baru** (biarkan Docker tetap berjalan):

```
cd /d D:\capstone_imanuel\web
npm install
npm run dev
```

Buka **http://localhost:5173**. Vite meneruskan semua alamat `/api` ke `http://localhost:8000`, jadi backend (bagian 5) harus sudah menyala.

Build produksi (cek tipe TypeScript + bundel): `npm run build` → hasil di `web/dist/` (tidak di-commit).

---

## 8. Akun login per peran

Password setiap akun = **nama pengguna + `123`**. Halaman login tidak lagi mengisi akun otomatis — ketik username dan password.

| Username | Password | Peran | Halaman awal |
|---|---|---|---|
| `analyst` | `analyst123` | Analis Regulasi (`REGULATORY_ANALYST`) | Beranda |
| `officer` | `officer123` | Pejabat Kepatuhan (`COMPLIANCE_OFFICER`) | Beranda |
| `manager` | `manager123` | Manajer Kepatuhan (`COMPLIANCE_MANAGER`) | Beranda |
| `legal` | `legal123` | Peninjau Hukum (`LEGAL_REVIEWER`) | Antrian hukum |
| `owner` | `owner123` | Pemilik Kontrol (`BUSINESS_CONTROL_OWNER`) | Kontrol saya |
| `auditor` | `auditor123` | Auditor Internal (`INTERNAL_AUDITOR`) | Ruang auditor |
| `executive` | `executive123` | Eksekutif (`EXECUTIVE`) | Beranda (postur kepatuhan) |
| `admin` | `admin123` | Administrator Sistem (`SYSTEM_ADMINISTRATOR`) | Beranda |

Akun tambahan **hanya pada Opsi B** (dataset demo lengkap):

| Username | Password | Peran |
|---|---|---|
| `manager2` | `manager2123` | Manajer Kepatuhan (untuk uji maker-checker antar-manajer) |
| `officer2` | `officer2123` | Pejabat Kepatuhan |
| `owner_it` | `owner_it123` | Pemilik Kontrol |
| `owner_ops` | `owner_ops123` | Pemilik Kontrol |
| `owner_fin` | `owner_fin123` | Pemilik Kontrol |

> Password ini **hanya untuk demo**. Ganti seluruhnya sebelum aplikasi dipakai di luar lingkungan demo atau dibuka ke jaringan lain. Database lama yang masih memakai password `demo1234`: `docker compose exec api python -m seed.demo_passwords`.

---

## 9. Panduan fitur per peran

> Tampilan aplikasi berbahasa Inggris (NFR-27), sedangkan panduan ini memakai istilah Indonesia. Padanannya ada di [docs/user_manual.md](docs/user_manual.md#padanan-istilah-di-layar).

Penjelasan langkah demi langkah per peran ada di [docs/user_manual.md](docs/user_manual.md); skenario demo 17 langkah di [docs/demo_scenario.md](docs/demo_scenario.md). Ringkasannya:

### Enam titik kendali maker-checker (semua diputuskan Manajer Kepatuhan)

| # | Titik kendali | Pembuat (maker) | Halaman Manajer | Tombol |
|---|---|---|---|---|
| 1 | Konfirmasi materialitas perubahan | Analis | Pusat Regulasi → Perubahan regulasi | **Konfirmasi material** / **Kembalikan** |
| 2 | Keputusan keberlakuan | Pejabat | Kepatuhan → Keberlakuan | **Setujui** / **Kembalikan** |
| 3 | Validasi kewajiban | Pejabat | Kepatuhan → Kewajiban | **Setujui** / **Kembalikan** |
| 4 | Sign-off asesmen | Pejabat/asesor | Kepatuhan → Asesmen & sign-off | **Beri sign-off** / **Kembalikan** |
| 5 | Penutupan temuan | Pejabat | Temuan & Remediasi → Register temuan | **Tutup temuan** / **Tolak penutupan** |
| 6 | Penerbitan laporan | Pejabat | Laporan & Audit → Laporan kepatuhan | **Terbitkan** / **Kembalikan** |

Pembuat tidak pernah bisa menyetujui pekerjaannya sendiri (`SOD_VIOLATION`).

### Analis Regulasi (`analyst`)
- **Sumber regulasi** → **Daftarkan & ajukan** sumber baru (disetujui Manajer).
- **Korpus & pasal** → **Daftarkan dokumen** → isi **URL asal dokumen (wajib)** → **Unggah versi** (.pdf/.txt; PDF pindaian dibaca OCR).
  - Format nomor regulasi mengikuti jenis instrumen, misalnya `4/POJK.05/2021`, `12/SEOJK.05/2026`, `23/1/PBI/2021`, atau `NOMOR 16 TAHUN 2024` (UU, PP, dan jenis lain). Placeholder kolom Nomor menyesuaikan pilihan **Jenis instrumen**. Nomor di luar pola tetap diterima tetapi ditandai *Format nomor tidak lazim*.
  - **Tahun** diisi 4 digit (1945–2100), atau dikosongkan agar diambil dari nomor.
- Periksa teks pasal: **Konfirmasi teks** / **Koreksi teks** → **Publikasikan**. Versi terbit tidak dapat diubah.
- **Perubahan regulasi** → pilih Dokumen, Dari, Ke → **Bandingkan** → isi alasan → **Konfirmasi material** / **Bukan material**; ragu → tulis pertanyaan → **Eskalasi** ke Peninjau Hukum.
- **Relasi dokumen** → **Usulkan relasi** (mengubah, mencabut, mencabut sebagian, menggantikan, merujuk, melaksanakan, terbitan ulang, ralat). Relasi yang keliru ditarik lewat **Relasi ini keliru?** dan disetujui Manajer.
- **Ambil dari situs resmi**: satu dokumen, satu URL dari sumber yang sudah disetujui. **Usulkan pantau mingguan** bila URL itu perlu diperiksa berkala.
- Tanggal penetapan dan pengundangan wajib terisi sebelum dokumen dipublikasikan.
- Peraturan perubahan (Pasal I/II) yang relasinya disetujui otomatis menghasilkan daftar perubahan per pasal pada peraturan yang diubahnya.
- Ubah data dokumen: di daftar **Dokumen**, klik **Ubah** pada dokumen yang dimaksud (juga untuk dokumen yang belum punya versi) → ubah isian → **Simpan**. Nomor dikunci bila dokumen pernah terbit. Penarikan versi terbit: **Ajukan tarik vN**.

### Peninjau Hukum (`legal`)
- **Antrian hukum**: semua eskalasi (perubahan, keberlakuan, kewajiban) dan relasi yang menunggu.
- **Buka** → panel **Posisi hukum** → tulis jawaban + pilih **minimal satu sitasi pasal terbit** → **Kirim**. Objek kembali ke pengaju; Legal tidak menyetujui.
- Relasi: isi **Catatan hukum** → **Simpan catatan** atau **Minta revisi** (Manajer tidak bisa menyetujui sampai Analis **Ajukan ulang**).
- **Tanya regulasi** → tinjau jawaban copilot: **Benar (konfirmasi)** / **Perlu koreksi** / **Tidak dapat dipakai** → **Simpan putusan**.

### Pejabat Kepatuhan (`officer`)
- **Keberlakuan** → **Susun keputusan** → pilih peraturan, keputusan, alasan, sitasi pasal → **Ajukan ke Manajer Kepatuhan**.
- Setelah keberlakuan disetujui: **Korpus & pasal** → pasal → **Ekstrak kewajiban** (draf AI) atau **Susun manual**.
- **Kewajiban** → tab `AI_DRAFT` → **Mengapa AI mengusulkan ini?** → buka **Validasi draf**, lengkapi seluruh isian wajib → **Validasi & ajukan persetujuan**; tafsir diperdebatkan → **Eskalasi**.
- **Risiko & kontrol** → **Tambah risiko**, **Tambah kontrol**, **Petakan ke kewajiban**, tinjau bukti (**Terima** / **Tolak**), **Catat kesimpulan asesmen** → **Ajukan sign-off**.
- **Register temuan** → **Pindai kesenjangan** / **Catat temuan** → **Tambah tindakan** → **Ajukan penutupan**.
- **Permintaan bukti** → **Minta bukti** dari pemilik kontrol dengan tenggat. Bukti yang Anda unggah sendiri harus ditinjau Pejabat lain.
- **Kampanye asesmen** → **Rencanakan** → **Mulai** → nilai setiap kontrol → **Ajukan pengesahan**.
- **Tenggat & kepemilikan** → tandai jadwal *Terpenuhi* (menunjuk bukti) atau *Tidak terpenuhi*.
- **Laporan kepatuhan** → **Bangkitkan draf** (seluruhnya, atau peraturan tertentu) → **Ajukan penerbitan**. Unduh PDF/DOCX/CSV dalam bahasa Indonesia atau Inggris.

### Manajer Kepatuhan (`manager`)
- Menyetujui/mengembalikan di enam titik kendali (tabel di atas), relasi dokumen, sumber regulasi, penarikan versi dan relasi (**Setujui penarikan**), URL yang dipantau, perubahan profil organisasi, dan penetapan pemilik. Mengesahkan kampanye asesmen.
- **Terima risiko** pada temuan (bukan berarti terselesaikan), **Buka kembali** temuan tertutup, **Tarik laporan** terbit.

### Pemilik Kontrol (`owner`)
- **Kontrol saya**: kewajiban & kontrol miliknya sendiri, unggah bukti, self-assessment, kerjakan tindakan remediasi (**Mulai kerjakan**, **Tandai selesai**).
- **Tenggat & kepemilikan**: **Terima** atau **Tolak** penugasan sebagai pemilik.
- **Permintaan bukti**: **Tanggapi** dengan mengunggah bukti atau menyatakan tidak tersedia (menjadi temuan).

### Auditor Internal (`auditor`) — hanya baca
- **Ruang auditor**: telusuri laporan → pasal sumber, pasal → status kepatuhan, kelengkapan jejak audit, log AI & riwayat maker-checker, verifikasi hash bukti.
- **Jejak audit** → saring → **Ekspor CSV** (email & nomor panjang disamarkan).

### Eksekutif (`executive`)
- **Beranda / Postur kepatuhan**: temuan kritis & tinggi, gap material, tren, tenggat remediasi, laporan terbit. Draf AI tidak dihitung.

### Administrator (`admin`)
- **Administrasi**: konfigurasi runtime (teraudit), pengguna & penetapan peran (kombinasi peran berbahaya ditolak `SOD_ROLE_CONFLICT`), pemantauan job, metrik layanan, taksonomi & aturan klasifikasi, serta pengalihan persetujuan yang terblokir pemisahan tugas. Di **Sumber regulasi**, Administrator mengatur status sumber (**Tangguhkan** / **Aktifkan kembali** / **Pensiunkan**).

### Semua peran
- **Notifikasi** di kanan atas: tugas, tenggat, eskalasi, dan persetujuan untuk Anda.
- **Tanya regulasi** (copilot): jawaban selalu bersitasi pasal; pertanyaan di luar korpus ditolak.
- **Pencarian** di bilah atas: peraturan, kewajiban, temuan.

---

## 10. Pengujian

| Perintah | Fungsi | Hasil yang diharapkan |
|---|---|---|
| `docker compose exec api pytest -q` | Seluruh test otomatis (unit, invarian DB, RBAC/SoD, alur end-to-end, AI) | `223 passed` (1 tes OCR dapat dilewati bila Tesseract tidak ada) |
| `docker compose exec api python -m seed.validate` | 20 invarian integritas data | `HASIL: SEMUA INVARIAN TERPENUHI` |
| `docker compose exec api python -m app.ai.evaluate` | Evaluasi AI → `docs/ai_evaluation_report.md` | Semua target tercapai |
| `cd web && npm run build` | Cek tipe TypeScript + build frontend | tanpa error |

Test memakai database terpisah **`rcip_test`** (dibuat otomatis), sehingga data di `rcip_db` tidak tersentuh. CI GitHub Actions (`.github/workflows/ci.yml`) menjalankan `ruff`, `pip-audit`, pemeriksaan rahasia, migrasi (naik-turun-naik), data demo, `seed.validate`, `pytest` dengan cakupan minimal 80%, serta `npm audit` dan `npm run build` pada setiap push dan pull request.

---

## 11. Operasional sehari-hari

### Memperbarui kode (data dipertahankan)
```
cd /d D:\capstone_imanuel
git checkout main
git pull
docker compose up -d --build
docker compose restart api
cd web && npm install && npm run dev
```
Migrasi baru dan impor korpus tim berjalan saat `api` menyala.

### Menghentikan dan menyalakan
```
docker compose stop        # hentikan (data aman)
docker compose start       # nyalakan lagi
```

### Cadangan dan pemulihan database
```
docker compose exec -T postgres sh -c "PGPASSWORD=$POSTGRES_PASSWORD pg_dump -U $POSTGRES_USER -d $POSTGRES_DB --no-owner" > rcip_backup.sql
```
Memulihkan ke database lain (data lama di laptop tujuan akan diganti):
```
docker compose stop api worker
docker compose exec -T postgres sh -c "PGPASSWORD=$POSTGRES_PASSWORD dropdb -U $POSTGRES_USER $POSTGRES_DB && PGPASSWORD=$POSTGRES_PASSWORD createdb -U $POSTGRES_USER $POSTGRES_DB"
docker compose exec -T postgres sh -c "PGPASSWORD=$POSTGRES_PASSWORD psql -v ON_ERROR_STOP=1 -q -U $POSTGRES_USER -d $POSTGRES_DB" < rcip_backup.sql
docker compose start api worker
```
Salin juga folder `storage/` (berkas PDF dan bukti yang diunggah). File `.sql` dan folder `storage/` tidak ikut Git.

### Membuka database secara manual
```
docker compose exec postgres psql -U rcip -d rcip_db
```
Isi password dengan nilai `POSTGRES_PASSWORD` dari `.env`.

> **Jangan menjalankan `docker compose down -v` atau `make clean`** — keduanya menghapus volume database beserta seluruh datanya.

---

## 12. Troubleshooting

| Gejala | Penyebab | Solusi |
|---|---|---|
| Login: *"Permintaan gagal"* | API tidak berjalan/tidak terjangkau | `docker compose ps`; bila `api` *Exited* → `docker compose logs api --tail 60` |
| Login: *"Username atau password salah"* | Akun belum dibuat (database baru) | `docker compose exec api python -m seed.run` |
| `docker compose up` gagal: *isi POSTGRES_USER di file .env* | `.env` belum ada / belum diisi | Ikuti [bagian 3](#3-konfigurasi-environment-env) |
| Log `api`: *Environment variable wajib belum diisi* | `DATABASE_URL` / `JWT_SECRET_KEY` kosong | Lengkapi `.env`, lalu `docker compose up -d` |
| Log `api`: *password authentication failed* | `POSTGRES_PASSWORD` di `.env` berbeda dari password saat volume dibuat | Kembalikan password lama di `.env` |
| Log `api`: *Can't locate revision identified by '...'* | Volume database pernah dipakai versi kode lain | Cadangkan, lalu hapus **hanya** volume itu: `docker compose down` → `docker volume rm <nama_folder>_postgres_data` → `docker compose up -d` → isi data (bagian 6) |
| `seed.generate`: *Korpus tidak kosong* / *Data sintetis sudah ada* | Korpus sudah diimpor | Ikuti Opsi B di [bagian 6](#6-mengisi-data-awal) pada database kosong |
| **Daftarkan dokumen** tidak aktif | Judul kosong atau belum ada sumber regulasi aktif (teks abu-abu di kolom hanya contoh) | Isi nomor dan judul; pilih sumber. Belum ada sumber: Analis ajukan, Manajer setujui |
| Tombol **Simpan** saat mengubah dokumen tidak aktif | Belum ada isian yang diubah | Ubah salah satu isian; nomor tidak bisa diubah bila dokumen pernah terbit |
| **Ekstrak kewajiban** ditolak `APPLICABILITY_NOT_APPROVED` | Keberlakuan versi itu belum disetujui | Pejabat susun keberlakuan → Manajer setujui |
| Data berbeda antar laptop | Database lokal per laptop | Lihat "Tentang `data/korpus`" di bagian 6, atau salin database (bagian 11) |
| `npm run dev` gagal (izin/esbuild) | `node_modules` rusak | Hapus `web\node_modules`, lalu `npm install` |
| Port sudah dipakai | Aplikasi lain memakai 5432/6379/8000/5173 | Matikan aplikasi tersebut (mis. PostgreSQL lokal) |

Panduan operasional lebih lengkap: [docs/deployment_guide.md](docs/deployment_guide.md).

---

## 13. Struktur repository

```
capstone_imanuel/
├── app/                    Backend FastAPI
│   ├── main.py             Titik masuk API, daftar router, /health, impor korpus saat start
│   ├── worker.py           Celery: event outbox (10 dtk), aktivasi dokumen (1 jam), tenggat & eskalasi (harian), URL terkurasi (mingguan)
│   ├── ai/                 AI Gateway (gateway.py), templat prompt, evaluasi (evaluate.py)
│   ├── corpus/             Sumber, dokumen, versi, segmentasi pasal, diff, relasi, taksonomi, sinkronisasi korpus
│   ├── compliance/         Keberlakuan, kewajiban, posisi hukum, risiko/kontrol, bukti, asesmen, temuan, laporan
│   ├── copilot/            Tanya regulasi (retrieval-only) + tinjauan jawaban
│   ├── platform/           Login/JWT, RBAC, maker-checker, audit, konfigurasi, pengguna
│   └── shared/             Konfigurasi .env, database, matriks RBAC, penyimpanan berkas, penyamaran data
├── alembic/versions/       Migrasi database 001–022 (skema, trigger, CHECK constraint)
├── seed/                   seed.run (minimal), generate.py (dataset demo), validate.py, demo_passwords.py
├── data/korpus/            Korpus tim yang dibagikan lewat Git
├── tests/                  224 test pytest
├── web/                    Frontend React + TypeScript (src/pages = satu berkas per halaman)
├── docs/                   Dokumentasi teknis, bisnis, governance
├── data/kurasi/            Daftar kurasi peraturan resmi yang harus dilengkapi tim
├── docker/postgres/        pg_hba.conf (semua koneksi database wajib password)
├── docker/nginx/           Image web produksi: build frontend + TLS + proksi /api
├── scripts/                gen_secret_key.py, gen_permissions_ts.py, backup.sh (cadangan database + berkas)
├── docker-compose.yml      Pengembangan: postgres, redis, api, worker (ClamAV opsional lewat --profile scan)
├── docker-compose.prod.yml Produksi: + nginx/TLS, ClamAV, penjadwal terpisah, cadangan harian
├── Dockerfile              Image Python 3.11 + Tesseract OCR
├── Makefile                Pintasan perintah (make up, make test, make backup, ...)
└── .env.example            Contoh konfigurasi
```

---

## 14. Keamanan

- Kredensial hanya di `.env` (ada di `.gitignore`). Tidak ada password/secret cadangan di kode, `docker-compose.yml`, atau CI.
- Database wajib password untuk semua koneksi, termasuk dari dalam container (`docker/postgres/pg_hba.conf`, SCRAM-SHA-256). Port 5432 dan 6379 hanya terbuka untuk localhost.
- Password pengguna di-hash Argon2id (hash PBKDF2 lama diperbarui sendiri saat login). Token akses 30 menit dengan token penyegar 7 hari yang berotasi; **Keluar** mencabut sesi di server. Akun terkunci 15 menit setelah 5 kali gagal (`429 ACCOUNT_LOCKED`).
- Hak akses diperiksa di server berdasarkan `app/shared/rbac_matrix.py`; frontend hanya menyembunyikan tombol.
- Jejak audit, persetujuan, versi dokumen, dan versi pasal terbit tidak dapat diubah (trigger database).
- Seluruh data organisasi, pengguna, bukti, dan temuan adalah **sintetis**.
- Sebelum dibuka ke jaringan lain: ganti seluruh password akun demo, isi `JWT_SECRET_KEY` acak, set `ENVIRONMENT=production`, gunakan build frontend produksi dan HTTPS. Checklist: [docs/security_privacy_checklist.md](docs/security_privacy_checklist.md).

---

## 15. Dokumentasi lain

| Dokumen | Isi |
|---|---|
| [docs/handover.md](docs/handover.md) | Dokumen serah terima: (A) status deliverable, baseline, ukuran keberhasilan; (B) panduan untuk kelompok penerima |
| [docs/architecture.md](docs/architecture.md) | Diagram arsitektur C4 + sekuens, pagar pengaman DB, ADR |
| [docs/erd.md](docs/erd.md) · [docs/data_dictionary.md](docs/data_dictionary.md) | Skema basis data |
| [docs/api.md](docs/api.md) · [docs/openapi.json](docs/openapi.json) | Dokumentasi API |
| [docs/ai_model.md](docs/ai_model.md) · [docs/ai_evaluation_report.md](docs/ai_evaluation_report.md) | Komponen AI dan hasil evaluasi |
| [docs/synthetic_data.md](docs/synthetic_data.md) | Generator data sintetis |
| [docs/deployment_guide.md](docs/deployment_guide.md) | Instalasi, upgrade, operasional |
| [docs/user_manual.md](docs/user_manual.md) · [docs/demo_scenario.md](docs/demo_scenario.md) | Panduan pengguna dan skenario demo |
| [docs/risk_register.md](docs/risk_register.md) · [docs/security_privacy_checklist.md](docs/security_privacy_checklist.md) | Governance |
| [docs/known_limitations_roadmap.md](docs/known_limitations_roadmap.md) | Keterbatasan dan peta jalan |
| [CHANGELOG_TAHAP2.md](CHANGELOG_TAHAP2.md) · [CHANGELOG_TAHAP3.md](CHANGELOG_TAHAP3.md) · [CHANGELOG_TAHAP4.md](CHANGELOG_TAHAP4.md) | Riwayat perubahan |

Di luar repository (minta ke tim): dokumen FRD (RCIP-FRD-001), TRD (RCIP-TRD-001), dan **pitch deck dalam bentuk PowerPoint (.pptx)**.
