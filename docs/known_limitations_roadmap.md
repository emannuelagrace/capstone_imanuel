# Known Limitations & Future Roadmap

Dinyatakan terbuka sesuai TRD §15.4 agar tidak ada penguji atau pengguna yang mengira cakupan MVP lebih luas dari kenyataan.

## Keterbatasan yang diketahui

### Korpus & ingestion
1. **Korpus demo sintetis** (30 dokumen, nomor berawalan `S-`). Korpus resmi 30–50 dokumen publik (A-01) belum dikurasi; unggah PDF asli lewat Korpus & pasal.
2. **OCR** sudah tersedia untuk PDF hasil pindai (FR-RKM-004); hasil OCR wajib dikonfirmasi analis (*Konfirmasi teks* / *Koreksi teks*; kotak koreksi menggabungkan baris yang terpotong per paragraf/butir) dan akurasinya bergantung pada kualitas pindaian. Segmentasi hanya sampai **Pasal** (BAB → Pasal); Ayat/Huruf belum (CGR-06 mengizinkan granularitas Pasal).
3. **Registri sumber (W1)** sudah tersedia (halaman Sumber regulasi; sumber baru diajukan Analis dan disetujui Manajer Kepatuhan); **pengambilan dokumen lewat URL terkurasi dan terjadwal** (FR-RKM-003) belum ada — dokumen masih diunggah manual.
4. **Koreksi segmentasi** hanya ubah teks pasal; pecah/gabung/ubah induk (TRD `PATCH /segmentation`) belum ada.
5. Diff: pasal yang hanya **dinomori ulang** dengan teks identik sudah dikenali sebagai `PROVISION_RENUMBERED` (FR-RCI-002 krit. 4). Belum ada: penanda pasangan ambigu `ALIGNMENT_UNCERTAIN`, peta penyelarasan manual (FR-RCI-002 b, krit. 5), penanda `PARSE_ARTEFACT_SUSPECTED` (versi OCR vs teks asli, E5.2), serta pasal yang nomornya bergeser sekaligus teksnya berubah. Indikasi material berbasis ambang kemiripan menghasilkan positif palsu pada perubahan redaksional (ditangani oleh reviu manusia).

### AI
6. Ekstraktor tanpa LLM (`rule-based-v2`) berbasis pola: tidak memahami konteks, rujukan silang, atau lampiran; akurasi held-out 10/10 pada set kecil (10 kasus), belum bermakna secara statistik. Evaluasi LLM belum dijalankan (tidak ada API key di lingkungan pengembangan).
7. Klasifikasi semantik perubahan (AI_SUMMARISED) dan ringkasan dampak AI belum diimplementasikan; jenis semantik diisi analis.
8. Copilot **retrieval-only**: tidak menyusun narasi, tidak memahami sinonim yang tidak berbagi kata dasar ("tindak lanjut" vs "menindaklanjuti"); promosi jawaban menjadi draf rekaman (PROMOTED_TO_RECORD) belum ada.
9. Dataset evaluasi disusun oleh tim pengembang (risiko optimisme).

### Alur kerja
10. **Kampanye asesmen** (PLANNED → IN_PROGRESS → EVIDENCE_PENDING …) belum ada; asesmen dicatat per kontrol. Pemilik Kontrol dapat mengisi **self-assessment** (desain & operasional: Ya/Sebagian/Tidak) di *Kontrol saya*, tetapi itu hanya masukan bagi Pejabat Kepatuhan, bukan asesmen resmi atau sign-off (BR-CAS-005-2). Belum ada (FR-CAS-005): penugasan per kampanye, pilihan "tidak dapat mengasesmen" yang memunculkan temuan, dan sanggahan kepemilikan.
11. **Permintaan bukti** (FR-EVR-001, status REQUESTED) dan bukti `UNAVAILABLE` yang otomatis memunculkan temuan belum ada; bukti diunggah langsung. Masa berlaku bukti (EXPIRED otomatis) belum dijadwalkan.
12. Status pemetaan kontrol PROPOSED/CONFIRMED dan pewarisan hasil asesmen yang ditampilkan eksplisit di laporan (E9.1) belum ada; penanda `SOURCE_CHANGED` sudah ada.
13. Kewajiban: eskalasi ke Peninjau Hukum (PENDING_LEGAL) sudah ada; VALIDATED/PENDING_EFFECTIVE (tanggal berlaku di masa depan), RETIRED, SUPERSEDED, sitasi pendukung lintas dokumen (E8.2) belum diimplementasikan.
14. **Multi-peran per akun** sudah ada (kolom `roles`, diatur di menu Administrasi dengan justifikasi wajib) beserta aturan SoD peran (`SOD_ROLE_CONFLICT`: Administrator tidak boleh digabung dengan peran pengambil keputusan; Auditor Internal tidak boleh digabung dengan peran yang dapat menulis). Keterbatasan: server memeriksa izin dari **semua** peran akun, tetapi sebagian besar halaman dan tombol masih mengikuti **peran utama** (`role`), sehingga akun multi-peran belum melihat seluruh aksinya di UI; status `BLOCKED_SOD` belum ada (pemisahan tugas ditegakkan per objek: penyetuju ≠ pembuat).
15. **Penonaktifan pengguna**: kepemilikan kontrol, temuan, dan tindakan remediasi dilepas lalu didaftarkan sebagai objek yang perlu ditetapkan ulang (audit `USER_ASSIGNMENTS_ORPHANED`, pemeriksaan auditor `OBLIGATION_OWNER_INACTIVE`); kewajiban aktif tetap menunjuk pemilik lamanya karena batasan DB. Penetapan ulang masih manual, dan mengaktifkan kembali akun tidak memulihkan kepemilikan lama.
16. **Notifikasi & eskalasi** (email/in-app) belum ada; keterlambatan hanya tampil sebagai hitungan & penanda.
17. Laporan: ruang lingkup per unit/regulator belum dapat dipilih; ekspor via cetak/PDF browser (belum ada ekspor DOCX/PDF server-side).
18. Paginasi berbasis cursor (TRD §8.1) dan `Idempotency-Key` belum diterapkan; daftar memuat semua baris (memadai untuk volume demo).

### Platform & keamanan
19. Tanpa MFA/refresh token; JWT disimpan di sessionStorage.
20. **Akun demo** memakai password sederhana yang berbeda per akun (nama pengguna + `123`) (halaman login tidak lagi mengisi akun maupun menampilkan petunjuk password); wajib diganti sebelum dipakai di luar lingkungan demo. Belum ada kebijakan kompleksitas password maupun fitur ganti password oleh pengguna.
21. Pemeriksaan berkas statis (bukan antivirus penuh); belum ada enkripsi berkas at-rest. Ekspor jejak audit sudah menyamarkan email dan nomor panjang (`app/shared/masking.py`).
22. Ekspor jejak audit (FR-GOV-005) dapat disaring per jenis objek, objek, aksi, dan aktor, tetapi belum per rentang tanggal.
23. Metrik in-process (hilang saat restart, per proses); belum ada Prometheus/alerting. Pemantauan job di menu Administrasi hanya menampilkan antrean outbox dan memicu worker secara manual.
24. Belum ada `docker-compose.prod.yml` dan pengujian beban (NFR kinerja belum diukur).

### Rincian FRD di luar lingkup MVP (Proposal slide 29)
Fungsi dasarnya tersedia dan memenuhi kriteria penerimaan Proposal slide 28; rincian FRD berikut belum diimplementasikan.

25. **Skema kewajiban lengkap** (FR-AOM-005, §11.3): entitas yang diatur, kondisi pemicu, penerima laporan, dan materialitas belum menjadi field tersendiri; keluaran mentah AI tersimpan di `ai_call_log` dan suntingan ringkasan oleh Pejabat tercatat sebelum/sesudah di jejak audit, tetapi field asli AI belum disimpan sebagai kolom terpisah pada kewajiban. Jalur manual saat AI tidak tersedia (FR-AOM-004 d) sudah ada.
26. **Risiko & kontrol** (FR-RCM-001/002): skor kemungkinan × dampak, jenis kontrol, tingkat otomasi, dan jenis bukti belum ada; risiko memakai satu tingkat keparahan.
27. **Cakupan pemetaan** (FR-RCM-003): pemetaan kewajiban–kontrol belum mencatat cakupan FULL/PARTIAL/NONE beserta rasionalnya.
28. **Persetujuan profil organisasi dan penetapan pemilik kontrol** (FR-AOM-001, FR-RCM-004) belum melalui persetujuan Manajer (maker-checker).
29. **Metadata dokumen berversi dan judul bahasa Inggris** (FR-RKM-008): perubahan metadata tercatat di jejak audit, tetapi belum sebagai revisi metadata bernomor. Normalisasi nomor (termasuk format BI) sudah ada.
30. **Status dokumen** (FR-RKM-010): dasar status (RELATIONSHIP/DATE/MANUAL_OVERRIDE) dan override berjustifikasi sudah ada; belum ada penetapan UNKNOWN otomatis selain saat seluruh versi terbit ditarik, langkah konfirmasi status yang terpisah dari persetujuan relasi oleh Manajer, dan penanda telaah tetap untuk SUPERSEDED_WITH_TRANSITION (saat ini berupa peringatan di layar).
31. **Peninjau Hukum** belum memiliki aksi khusus untuk menolak tafsir draf AI (Persona 4.1.4); keberatan disampaikan lewat posisi hukum dan permintaan revisi.
32. **Tenggat kewajiban** (FR-AOM-008): kemunculan tenggat berulang per periode belum dibangkitkan; tenggat disimpan sebagai teks.
33. **Riwayat pasal lintas versi** (FR-RCI-007) dan **halaman metrik kualitas korpus** (FR-RKM-012, termasuk jumlah dokumen UNKNOWN dan peringatan korpus < 30 dokumen) belum ada.
34. **Akun** (FR-GOV-001): pembatasan 5 percobaan login gagal per menit sudah ada, tetapi penguncian akun setelah 5 kali gagal belum ada.
35. **Tampilan kesenjangan material** (FR-DBR-002): Beranda Eksekutif menampilkan kewajiban aktif tanpa kontrol (bersitasi pasal) dan temuan kritis/tinggi yang terbuka; belum ada kontrol INEFFECTIVE pada kewajiban material, kewajiban tanpa pemilik, risiko diterima yang lewat tanggal tinjau, urutan berdasarkan materialitas, dan ekspor.

## Roadmap setelah capstone

| Prioritas | Butir | Alasan |
|---|---|---|
| 1 | Kurasi korpus resmi 30–50 dokumen + ground truth perubahan dari teks primer (SM-01, SM-04 nyata) | Klaim akurasi hanya dapat dipertahankan dengan data nyata |
| 1 | Integrasi LLM + evaluasi ulang (ekstraksi, klasifikasi perubahan) dengan dataset tambahan dari mentor | Menaikkan recall ekstraksi; tetap di balik gerbang grounding |
| 1 | Kampanye asesmen & permintaan bukti (FR-CAS, FR-EVR-001) | Melengkapi W10/W11 sesuai FRD |
| 2 | Notifikasi & eskalasi otomatis (tenggat, SLA reviu, risiko diterima lewat tinjau) | Mengurangi ketergantungan pada dasbor |
| 2 | UI multi-peran penuh (semua halaman membaca seluruh peran akun) + BLOCKED_SOD; penetapan ulang objek yatim dari menu Administrasi | Melengkapi multi-peran yang sudah ada di server (FRD §4.3) |
| 2 | Segmentasi Ayat/Huruf; koreksi segmentasi struktural | Korpus nyata banyak PDF pindai |
| 2 | Skema kewajiban lengkap, risiko kemungkinan × dampak, atribut kontrol, cakupan pemetaan (FR-AOM-005, FR-RCM-001–003) | Melengkapi W8–W9 sesuai FRD |
| 2 | Penyelarasan pasal manual, ALIGNMENT_UNCERTAIN, PARSE_ARTEFACT_SUSPECTED (FR-RCI-002) | Korpus nyata sering dinomori ulang massal |
| 2 | Penguncian akun, kebijakan & penggantian password, MFA (FR-GOV-001) | Kontrol keamanan akun sebelum dipakai di luar demo |
| 2 | Tampilan kesenjangan material lengkap (FR-DBR-002) dan self-assessment per kampanye (FR-CAS-005) | Melengkapi tampilan Eksekutif & Pemilik Kontrol |
| 3 | Ekspor laporan PDF/DOCX server-side bertanda tangan; scope laporan; filter tanggal ekspor jejak audit | Kebutuhan auditor |
| 3 | Produksi: compose prod, HTTPS, ClamAV, enkripsi at-rest, pemindaian dependensi, observabilitas terpusat | Kesiapan deployment |
| 3 | Promosi jawaban copilot menjadi draf rekaman (W15) | Sesuai FRD, setelah copilot generatif |
| 3 | Riwayat pasal lintas versi, metrik kualitas korpus, tenggat berulang (FR-RCI-007, FR-RKM-012, FR-AOM-008) | Prioritas S di FRD |
