# Panduan Deployment RCIP

Target: satu server lokal/universitas + satu lingkungan demo (asumsi A-07). Diuji dengan Docker Desktop (Windows + Git Bash) dan Linux.

## 1. Prasyarat

| Komponen | Versi |
|---|---|
| Docker Desktop / Docker Engine + Compose v2 | terbaru |
| Node.js | 18+ (disarankan 20) untuk frontend |
| Git Bash (Windows) | untuk perintah di bawah; `make` opsional |
| Port bebas | 5432 (PostgreSQL), 6379 (Redis), 8000 (API), 5173 (frontend dev) |

## 2. Instalasi baru

```bash
cd /d/capstone_imanuel            # folder hasil git clone
cp .env.example .env              # isi JWT_SECRET_KEY acak ≥ 32 karakter untuk server bersama
docker compose up -d --build
docker compose exec api alembic upgrade head      # migrasi 001 → 022 (juga berjalan otomatis saat api menyala)
```

Pilih salah satu jenis data:

```bash
# a) data minimal (8 akun + 1 dokumen) — untuk mencoba alur dari nol
docker compose exec api python -m seed.run
# b) dataset demo lengkap (50 dokumen, semua status) — HANYA di DB kosong: set CORPUS_SYNC_AUTO=false di .env sebelum api pertama kali menyala
docker compose exec api python -m seed.generate --seed 42
docker compose exec api python -m seed.scale
docker compose exec api python -m seed.validate
```

Frontend:

```bash
cd web && npm install && npm run dev      # http://localhost:5173  (API: http://localhost:8000/docs)
```

Login akun demo: `analyst`, `officer`, `owner`, `legal`, `manager`, `auditor`, `executive`, `admin` — password = nama pengguna + `123` (mis. `analyst123`). Ganti seluruh password ini sebelum dipakai di luar lingkungan demo.

## 3. Memperbarui instalasi yang sudah berjalan (data dipertahankan)

```bash
make backup   # atau: docker compose exec -T postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB"' > rcip_backup.sql
# ganti kode dengan versi baru, pertahankan .env Anda
docker compose up -d --build              # --build karena requirements/Dockerfile dapat berubah
docker compose exec api alembic upgrade head
docker compose restart api worker
docker compose exec api python -m seed.validate     # cek invarian data lama
docker compose exec api python -m seed.demo_passwords   # sekali saja: akun lama "demo1234" → nama pengguna + 123
cd web && npm install && npm run dev
```

Catatan upgrade ke versi ini:
- Keputusan keberlakuan lama otomatis dianggap **APPROVED** (warisan) agar kewajiban yang ada tetap tertelusur.
- Asesmen lama berstatus CONCLUDED dan buktinya SUBMITTED: terima bukti lalu ulangi asesmen + sign-off agar dihitung skor (validator menampilkannya sebagai peringatan).
- Ekstraksi baru kini mewajibkan keputusan keberlakuan yang disetujui (halaman Kepatuhan → Keberlakuan).
- Upgrade ke tahap 4 (migrasi 022): semua pengguna harus masuk ulang; ubah `ACCESS_TOKEN_EXPIRE_MINUTES` di `.env` lama menjadi 30; jenis instrumen di luar daftar menjadi `OTHER`; kewajiban aktif lama tetap aktif tetapi ditandai belum lengkap.
- `seed.validate` pada data demo lama dapat melaporkan *Persetujuan tanpa jejak audit*: itu berasal dari `seed.scale` versi lama, bukan dari migrasi. Buat ulang data demonya bila ingin bersih.
- **Jangan** menjalankan `docker compose down -v` kecuali sengaja menghapus database.

## 4. Konfigurasi

| Variabel `.env` | Fungsi |
|---|---|
| `DATABASE_URL` | koneksi PostgreSQL (`postgres:5432` di dalam Docker) |
| `REDIS_URL` | broker Celery |
| `JWT_SECRET_KEY` | wajib acak ≥ 32 karakter; aplikasi **menolak start** bila `ENVIRONMENT=production` dan secret bawaan |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | masa berlaku token akses (default 30); sesi diperpanjang otomatis sampai `REFRESH_TOKEN_EXPIRE_DAYS` (default 7) |
| `OPENAI_API_KEY`, `LLM_MODEL_NAME` | kosong = ekstraktor aturan; terisi = LLM via AI Gateway |
| `MINIO_*` | penyimpanan objek; bila MinIO tidak dijalankan, berkas disimpan di folder `./storage` |

Parameter runtime (jendela remediasi, ambang keyakinan AI, SLA reviu, ukuran bukti, batas login gagal) diubah lewat **Laporan & Audit → Administrasi** oleh `admin`, teraudit, dan dibatasi min/maks.

## 5. Operasional

| Kebutuhan | Perintah |
|---|---|
| Log API & worker | `docker compose logs -f api worker` (log permintaan JSON berisi `correlation_id`) |
| Kesehatan | `curl http://localhost:8000/health` |
| Metrik | `GET /api/v1/metrics` (login admin/auditor) atau halaman Administrasi |
| Backup | `make backup` → berkas `.sql`; juga salin folder `storage/` (berkas bukti) |
| Restore | DB kosong → `docker compose exec -T postgres sh -c 'PGPASSWORD="$POSTGRES_PASSWORD" psql -U "$POSTGRES_USER" -d "$POSTGRES_DB"' < backup.sql` |
| Test | `docker compose exec api pytest -q` (224 test, termasuk generator & evaluasi AI; memakai database terpisah `rcip_test`) |
| Evaluasi AI | `docker compose exec api python -m app.ai.evaluate` (perlu korpus sintetis) |
| Regenerasi dokumentasi | `python -m app.api_docs` · `python -m seed.data_dictionary` |

## 6. Produksi

`docker-compose.prod.yml` berdiri sendiri: nginx dengan TLS (satu-satunya port terbuka, 80 dan 443), API tanpa `--reload`, penjadwal terpisah, ClamAV wajib, dan cadangan harian. Berkas unggahan disimpan di volume `app_storage` (image MinIO resmi tidak lagi tersedia di Docker Hub).

1. Lengkapi `.env`: password database, `JWT_SECRET_KEY` acak, dan `CORS_ORIGINS=https://domain-anda`.
2. Letakkan sertifikat di `docker/nginx/certs/fullchain.pem` dan `docker/nginx/certs/privkey.pem`. Untuk percobaan:
   ```bash
   openssl req -x509 -newkey rsa:2048 -nodes -days 30 -subj "/CN=localhost" -keyout docker/nginx/certs/privkey.pem -out docker/nginx/certs/fullchain.pem
   ```
3. Jalankan:
   ```bash
   docker compose -f docker-compose.prod.yml up -d --build
   docker compose -f docker-compose.prod.yml exec api python -m seed.run      # sekali, pada database kosong
   ```
4. Ganti semua password akun demo sebelum alamatnya dibagikan. Server membutuhkan RAM ≥ 4 GB (ClamAV ±2 GB); selama ClamAV mengunduh basis datanya pertama kali, unggahan ditolak.

### Cadangan dan pemulihan

Layanan `backup` menulis ke folder `backups/` setiap pukul 02.00 WIB dan menyimpan 14 hari. Cadangan langsung: `docker compose -f docker-compose.prod.yml exec backup sh /scripts/backup.sh`. **Salin folder itu ke mesin lain**; cadangan di server yang sama tidak melindungi dari kerusakan server.

```bash
C="docker compose -f docker-compose.prod.yml"
$C stop api worker beat
$C exec backup sh -c 'dropdb --force "$PGDATABASE" && createdb "$PGDATABASE" && pg_restore --no-owner --exit-on-error -d "$PGDATABASE" /backups/rcip_db_TANGGAL.dump'
$C start api worker beat
```

## 7. Pemecahan masalah

| Gejala | Penyebab & solusi |
|---|---|
| `vite: Permission denied` / esbuild error | `node_modules` dari OS lain → hapus `web/node_modules`, `npm install` ulang |
| `relation ... does not exist` | migrasi belum dijalankan → `alembic upgrade head` |
| Ekstraksi `409 APPLICABILITY_NOT_APPROVED` | buat & setujui keputusan keberlakuan untuk versi tersebut |
| `seed.generate` "Korpus tidak kosong" | jalankan di DB terpisah (lihat docs/synthetic_data.md) |
| Port 5432 bentrok | hentikan PostgreSQL lokal atau ubah port di `docker-compose.yml` |
| `429 TOO_MANY_ATTEMPTS` saat login | tunggu 1 menit (batas dapat diubah di Administrasi) |
