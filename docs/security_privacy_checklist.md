# Security & Privacy Checklist RCIP

✅ = diterapkan & diuji · 🟡 = sebagian · ⬜ = belum (perlu sebelum produksi). Bukti merujuk ke kode/test.

## Autentikasi & sesi
| | Kontrol | Bukti |
|---|---|---|
| ✅ | Password di-hash Argon2id; hash PBKDF2 lama diperbarui saat login | `app/platform/auth.py` |
| ✅ | Token akses 30 menit; token penyegar 7 hari yang berotasi, pemakaian ulang mencabut sesi; keluar mencabut sesi di server | `test_session_refresh_rotation_reuse_and_logout` |
| ✅ | Akun terkunci setelah 5 kali gagal (dapat disetel) | `auth.lockout_threshold` |
| ✅ | Aplikasi menolak start di production dengan JWT secret bawaan/lemah | `Settings.assert_safe_for_environment` |
| ✅ | Pembatasan laju login gagal per akun+IP (default 5/menit, dapat disetel) + audit `LOGIN_FAILED` | `test_login_rate_limit_correlation_id_and_error_envelope` |
| 🟡 | Password akun demo berbeda per akun tetapi sederhana (nama pengguna + `123`); wajib diganti sebelum dipakai di luar demo | `seed/demo_passwords.py` |
| ⬜ | MFA, ganti password oleh pengguna, kebijakan kerumitan password | roadmap |

## Otorisasi
| | Kontrol | Bukti |
|---|---|---|
| ✅ | RBAC ditegakkan di server pada setiap endpoint (UI hanya cermin) | `require_roles`, `test_rbac_server_side` |
| ✅ | Auditor & Admin tanpa kapabilitas approve/create domain (R-01, R-02) | `test_sod_negative.py` |
| ✅ | Pemisahan tugas pada 6 titik kendali di aplikasi + CHECK DB | `test_sod_negative.py` (16 percobaan) |
| ✅ | Lingkup Pemilik Bisnis/Kontrol hanya objek miliknya (R-05) | `test_owner_scope_hides_foreign_findings` |
| ✅ | Jejak audit dibatasi per peran (Analis/Pejabat hanya event sendiri) | `test_audit_scope_and_export` |
| ✅ | Kombinasi peran yang melanggar pemisahan tugas ditolak dan diaudit (`SOD_ROLE_CONFLICT`) | `test_role_combination_violating_sod_is_rejected_and_audited` |
| ✅ | Perubahan peran/status akun wajib justifikasi; penonaktifan mendaftarkan objek yatim | `test_deactivating_owner_of_active_obligation_lists_orphans_without_error` |
| ✅ | Auditor Internal hanya-baca, termasuk di Ruang auditor | `test_auditor_is_strictly_read_only`, `test_auditor_endpoints_closed_to_other_roles` |

## Integritas & audit
| | Kontrol | Bukti |
|---|---|---|
| ✅ | Audit & approval append-only (trigger DB) | `test_audit_is_append_only` |
| ✅ | Versi terbit, bukti ACCEPTED, laporan ISSUED imutabel (trigger) | `test_published_version_is_immutable`, `test_accepted_evidence_is_immutable_in_db`, `test_report_maker_checker_and_immutability` |
| ✅ | Setiap transisi diaudit dengan aktor, waktu, sebelum/sesudah, alasan, IP, sesi, peramban, dan correlation ID; aksi mesin tercatat `SYSTEM` beserta event pemicunya | `test_audit_records_context_reason_and_sod_attempts` |
| ✅ | Checksum SHA-256 setiap bukti/dokumen; auditor dapat menghitung ulang (Verifikasi hash) | `store_evidence`, `test_auditor_verify_evidence_integrity` |
| ✅ | Ekspor jejak audit menyamarkan email dan nomor panjang | `app/shared/masking.py`, `test_audit_export_is_masked` |
| ✅ | Validator invarian data | `python -m seed.validate` |

## Input & berkas
| | Kontrol | Bukti |
|---|---|---|
| ✅ | Validasi skema request (Pydantic) dengan error yang menyebut field | `VALIDATION_ERROR` + `offending` |
| ✅ | Query SQL berparameter (SQLAlchemy / `text()` dengan bind) | seluruh `app/` |
| ✅ | Diff HTML di-escape di server (hanya `<ins>/<del>`) | `diff_engine.py` |
| ✅ | Unggahan: blok ekstensi executable, tanda tangan MZ/ELF/shebang, EICAR; batas ukuran | `app/shared/filescan.py`, `test_upload_scan_rejects_malware_and_executables` |
| ✅ | Path penyimpanan lokal dicegah keluar folder (path traversal) | `storage._local_path` |
| 🟡 | ClamAV: terpasang di `docker-compose.prod.yml` dan menolak unggahan bila mati; belum dijalankan di server | `test_clamav_required_fails_closed` |
| ✅ | Pengambilan URL: hanya sumber yang disetujui, alamat privat ditolak (SSRF), robots.txt dan jeda dihormati | `app/corpus/fetcher.py` |

## Transport & header
| | Kontrol | Bukti |
|---|---|---|
| ✅ | Header `X-Content-Type-Options`, `X-Frame-Options: DENY`, `Referrer-Policy`, `Cache-Control: no-store` | `SECURITY_HEADERS` |
| ✅ | CORS dibatasi ke origin frontend | `app/main.py` |
| 🟡 | HTTPS, HSTS, dan CSP disiapkan di nginx; belum dijalankan di server | `docker/nginx/nginx.conf`, `deployment_guide.md` §6 |

## Data & privasi
| | Kontrol | Bukti |
|---|---|---|
| ✅ | Seluruh data organisasi, pengguna, bukti, dan korpus demo sintetis (A-01, A-06) | `docs/synthetic_data.md` |
| ✅ | Secara bawaan hanya teks peraturan publik yang dikirim ke LLM; bukti dan profil diblokir `AGENT_ALLOW_INTERNAL_DATA=false` | `test_agent_stages_only_create_labelled_drafts` |
| ✅ | Penafian berversi di laporan & copilot; label data sintetis di UI | §13.6 |
| ✅ | Tidak ada kunci konfigurasi untuk mematikan audit/SoD/label AI | `test_runtime_config_is_admin_only_bounded_and_audited` |
| 🟡 | `.env` ada di `.gitignore`, tetapi **pernah ter-commit** pada riwayat Git: semua rahasia di dalamnya wajib diganti | riwayat repo |
| ⬜ | Enkripsi berkas bukti at-rest, kebijakan retensi & penghapusan terjadwal | roadmap |
| ⬜ | DPIA bila data nyata/pribadi akan diproses | sebelum pilot |

## Operasional
| | Kontrol | Bukti |
|---|---|---|
| ✅ | Error 500 tidak membocorkan stack trace; dicatat dengan correlation ID | `register_error_handlers` |
| ✅ | Metrik layanan (Admin/Auditor) | `GET /api/v1/metrics` |
| ✅ | Cadangan harian terjadwal (database + berkas), diuji pulih | `scripts/backup.sh`, `deployment_guide.md` §6 |
| ✅ | CI menjalankan migrasi, seed, validator, seluruh test, dan build frontend | `.github/workflows/ci.yml` |
| ✅ | Pemindaian dependensi (`pip-audit`, `npm audit`), lint, dan pemeriksaan rahasia di CI; hasil terakhir 0 kerentanan | `.github/workflows/ci.yml` |
| ⬜ | Pemeriksaan lisensi open source di CI | roadmap |

## Isu kritis terbuka

Satu tindakan wajib: ganti seluruh rahasia yang pernah ter-commit di `.env` (password database, JWT, kunci API). Selain itu tidak ada isu kritis yang diketahui untuk lingkungan demo dengan data sintetis. Butir ⬜ wajib ditangani sebelum dipakai dengan data nyata.
