# Known Limitations & Future Roadmap

Dinyatakan terbuka sesuai TRD §15.4 agar tidak ada penguji atau pengguna yang mengira cakupan aplikasi lebih luas dari kenyataan.
Fitur yang ditutup pada tahap 4 tercatat di [CHANGELOG_TAHAP4.md](../CHANGELOG_TAHAP4.md).

## Keterbatasan yang diketahui

### Korpus & ingestion
1. **Korpus resmi belum mencapai 30–50 dokumen (A-01).** `data/korpus` berisi 7 peraturan resmi dan 30 dokumen sintetis berlabel *Sintetis*. Sisanya harus dikurasi tim lewat `data/kurasi/daftar_kurasi.csv`. POJK 1/POJK.04/2021 masih draf karena tanggal berlakunya bergantung pada peraturan lain, dan dua POJK dari unggahan manual ditandai *Sumber belum terverifikasi* sampai URL resminya dicatat.
2. **UU omnibus** (mis. UU 4/2023) belum dapat dipecah dengan benar: pasal undang-undang yang disisipkan memakai nomor yang sama dengan pasal induknya. Dokumennya dikeluarkan dari korpus.
3. Instruksi peraturan perubahan dibaca dari pola baku (*diubah sehingga berbunyi*, *disisipkan*, *dihapus*). Yang tidak cocok ditandai untuk ditinjau manual, bukan ditebak. Perubahan pada tingkat ayat di dalam satu pasal dibaca sebagai perubahan pasal itu.
4. **Koreksi segmentasi** hanya teks pasal; memecah, menggabung, atau memindah induk pasal (`PATCH /segmentation`) belum ada.
5. `ALIGNMENT_UNCERTAIN` dan peta penyelarasan manual (FR-RCI-002 b, krit. 5) belum ada, begitu juga pasal yang nomornya bergeser sekaligus teksnya berubah.
6. Pengambilan lewat URL sudah diuji pada pengamannya dan pada kegagalan jaringan, tetapi **belum pada situs OJK/BI yang sebenarnya**. Halaman yang membutuhkan JavaScript atau captcha tetap harus diunduh manual.
7. **Riwayat pasal lintas versi** (FR-RCI-007) dan **halaman metrik kualitas korpus** (FR-RKM-012) belum ada.

### AI
8. Ekstraktor tanpa LLM (`rule-based-v2`) berbasis pola; akurasi held-out 10/10 hanya pada 10 kasus. **Mutu dengan LLM belum pernah dievaluasi** karena tidak ada API key di lingkungan pengembangan; alurnya diuji dengan LLM tiruan.
9. Materialitas tidak pernah diisi AI. Kondisi dan bukti yang dibutuhkan sering kosong dan harus dilengkapi Pejabat.
10. Copilot **retrieval-only**: tidak menyusun narasi dan tidak memahami sinonim yang tidak berbagi kata dasar.
11. Dataset evaluasi disusun tim pengembang (risiko optimisme).

### Alur kerja
12. **Hari kerja** dihitung tanpa libur nasional; jadwalnya diberi keterangan.
13. **Notifikasi hanya di dalam aplikasi**; email belum ada.
14. **Multi-peran per akun**: server memeriksa semua peran, tetapi sebagian besar tombol masih mengikuti peran utama.
15. Peninjau Hukum menyampaikan keberatan atas draf AI lewat posisi hukum; tombol khusus untuk menolak tafsir belum ada.
16. Judul bahasa Inggris dan revisi metadata bernomor (FR-RKM-008) belum ada. Laporan berbahasa Inggris menerjemahkan judul dan label, bukan kutipan pasal atau isian pengguna.
17. Kewajiban aktif dari data lama yang belum memuat skema lengkap tetap aktif dan ditandai; dilengkapi saat ditinjau berikutnya.
18. Paginasi cursor hanya ada pada jejak audit; `Idempotency-Key` belum diterapkan.

### Platform & keamanan
19. MFA, ganti password oleh pengguna, dan kebijakan kerumitan password belum ada. Akun demo memakai password sederhana dan wajib diganti di luar demo.
20. Token disimpan di `sessionStorage`, bukan cookie httpOnly.
21. Berkas belum dienkripsi *at-rest*; retensi terjadwal belum ada.
22. `docker-compose.prod.yml`, nginx, dan ClamAV sudah disiapkan tetapi **belum dijalankan utuh di server**. Skrip cadangan sudah diuji mencadangkan dan memulihkan.
23. Metrik masih per proses; belum ada pengujian beban maupun peringatan terpusat.

## Roadmap

| Prioritas | Butir | Alasan |
|---|---|---|
| 1 | Kurasi 30–50 peraturan resmi + ground truth dari teks primer | Klaim akurasi hanya dapat dipertahankan dengan data nyata |
| 1 | Evaluasi dengan LLM setelah API key tersedia | Mutu ekstraksi dan ringkasan belum terukur |
| 1 | Uji `docker-compose.prod.yml` di server + uji beban | Syarat sebelum dibuka ke pengguna |
| 2 | Kalender libur nasional, notifikasi email | Ketepatan dan jangkauan tenggat |
| 2 | Ganti password, MFA, UI multi-peran penuh | Keamanan akun |
| 2 | Koreksi segmentasi struktural, UU omnibus, `ALIGNMENT_UNCERTAIN` | Banyak ditemui pada korpus nyata |
| 3 | Riwayat pasal lintas versi, metrik kualitas korpus, enkripsi *at-rest* | Prioritas S di FRD / kesiapan produksi |
