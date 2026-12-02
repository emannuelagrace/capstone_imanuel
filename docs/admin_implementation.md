# Implementasi Administrator Sistem (FRD/TRD)

## Perubahan

1. **Multi-role account**
   - `platform.app_user.roles` menyimpan array role; kolom `role` tetap dipertahankan sebagai role utama untuk kompatibilitas halaman lama.
   - Migration `012_user_multi_roles.py` mengisi array `roles` untuk akun yang sudah ada dari kolom `role`.
   - Endpoint `GET/POST/PATCH /api/v1/admin/users` mendukung `roles[]`.
   - Setiap perubahan role/status memerlukan `justification` dan menghasilkan audit event. Password tetap hanya disimpan sebagai salted hash.

2. **Pemisahan tugas role**
   - `SYSTEM_ADMINISTRATOR` tidak dapat digabung dengan `COMPLIANCE_OFFICER` atau `COMPLIANCE_MANAGER`.
   - `INTERNAL_AUDITOR` tidak dapat digabung dengan role yang memiliki kapabilitas tulis pada matriks RBAC.
   - Konflik ditolak (`409 SOD_ROLE_CONFLICT`) dan dicatat sebagai `SOD_CONFLICT_DETECTED`.

3. **Deaktivasi pengguna**
   - Deaktivasi tetap soft-delete; akun dan jejak historis tidak dihapus.
   - Assignment `owner_id` pada obligation, control, finding, dan remediation action dilepas, lalu daftar `{object_type, object_id}` dikembalikan sebagai `orphaned_object_ids` dan dicatat di audit.
   - Akun sendiri tidak dapat dinonaktifkan/diubah rolenya; akun Administrator Sistem aktif terakhir tidak dapat dicabut.

4. **Sumber regulasi**
   - Persetujuan pernyataan permitted-use mengikuti FR-RKM-001 dan TRD endpoint `POST /sources/{id}/approve`: hanya Manajer Kepatuhan yang dapat menyetujui/menolak.
   - Administrator Sistem tetap dapat membuat, memperbarui status operasional (suspend/reactivate/retire), dan menghapus lunak sumber sesuai matriks. Persetujuan permitted-use bukan kewenangan Admin.

5. **Konfigurasi dan job**
   - Konfigurasi tetap melalui `GET /config` dan `PUT /config/{key}` dengan justifikasi, batas min/max, dan audit.
   - `GET /admin/jobs` menampilkan antrean Outbox dan 50 event terakhir.
   - `POST /admin/jobs/outbox/run` memasukkan task Outbox ke worker Celery; pemrosesan tetap asinkron, bukan di request HTTP.

6. **UI**
   - Halaman Administrasi menyediakan pemilihan multi-role, alasan perubahan, aktivasi/nonaktif akun, konfigurasi, metrik, dan pemantauan Outbox.
   - Operasi label taksonomi yang sudah ada tetap memakai permission `taxonomy` dari matriks; Admin memiliki CRUD.

## Migrasi dan menjalankan

Dari root project:

```bash
alembic upgrade head