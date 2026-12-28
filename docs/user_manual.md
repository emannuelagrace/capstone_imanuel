# Panduan Pengguna RCIP

RCIP membantu organisasi membuktikan kepatuhan: setiap kewajiban dapat ditelusuri dari pasal regulasi sampai bukti pelaksanaan dan laporannya. Panduan ini disusun per peran.

## Masuk & navigasi

Buka `http://localhost:5173`, ketik username dan password akun Anda (akun demo: password = nama pengguna + `123`, mis. `analyst123`). Bagian atas layar:
- **Strip atas** — organisasi, tanggal, akun dan perannya, tombol Keluar.
- **Menu** — *Pusat Regulasi* (korpus, perubahan, tanya regulasi), *Kepatuhan* (keberlakuan, kewajiban, risiko & kontrol, asesmen), *Temuan & Remediasi*, *Laporan & Audit* (laporan, jejak audit, administrasi).
- **Pencarian** — ketik kata kunci, pilih kategori (Semua/Peraturan/Kewajiban/Temuan).
- **Sitasi** (kotak emas bertanda §) — klik untuk membaca teks pasal pada versi yang tepat.

Aturan umum: tombol yang tidak sesuai peran Anda tidak ditampilkan, dan server tetap menolak aksi tersebut. Setiap keputusan bertingkat (6 titik kendali) tidak dapat disetujui oleh orang yang membuatnya.

## Padanan istilah di layar

Tampilan aplikasi berbahasa Inggris (NFR-27). Panduan ini memakai istilah Indonesia; padanannya di layar:

| Menu di panduan | Di layar | Menu di panduan | Di layar |
|---|---|---|---|
| Beranda | Home | Keberlakuan | Applicability |
| Kontrol saya | My controls | Kewajiban | Obligations |
| Antrian hukum | Legal queue | Risiko & kontrol | Risks and controls |
| Ruang auditor | Auditor workspace | Tenggat & kepemilikan | Deadlines and owners |
| Katalog peraturan | Regulation library | Permintaan bukti | Evidence |
| Korpus & pasal | Corpus management | Asesmen & sign-off | Assessments |
| Sumber regulasi | Source registry | Kampanye asesmen | Assessment campaigns |
| Perubahan regulasi | Regulatory changes | Temuan & remediasi | Findings |
| Tanya regulasi | Regulatory copilot | Laporan kepatuhan | Compliance reports |
| Asisten AI | AI assistance | Jejak audit / Administrasi | Audit trail / Administration |

| Tombol di panduan | Di layar | Tombol di panduan | Di layar |
|---|---|---|---|
| Daftarkan dokumen | Register document | Setujui / Kembalikan | Approve / Return |
| Unggah versi | Upload version | Beri sign-off | Sign off |
| Konfirmasi teks / Koreksi teks | Confirm text / Correct text | Pindai kesenjangan | Scan for gaps |
| Publikasikan | Publish version | Catat temuan | Record finding |
| Bandingkan | Compare versions | Tambah tindakan | Add action |
| Konfirmasi material | Confirm material | Ajukan penutupan | Submit for closure |
| Eskalasi | Ask for a legal position | Tutup temuan | Close finding |
| Susun keputusan | Prepare decision | Terima risiko | Accept risk |
| Validasi & ajukan persetujuan | Submit for approval | Bangkitkan draf | Generate report |
| Ekstrak kewajiban / Susun manual | Draft obligation with AI / Write manually | Tarik versi | Request withdrawal |
| Tambah kontrol | Add control | Ajukan penerbitan | Submit for issue |
| Minta bukti | Request evidence | Terbitkan | Issue report |

## Analis Regulasi (`analyst`)

1. **Korpus & pasal** — daftarkan dokumen, unggah versi (.pdf/.txt), periksa hasil segmentasi pasal, lalu **Publikasikan** (versi terbit tidak dapat diubah). Data dokumen (nomor, judul, jenis, tahun) dapat diubah lewat tombol **Ubah** di daftar dokumen; isian nomor menampilkan contoh format sesuai jenis instrumen dan tahun dibatasi 4 digit.
2. **Klasifikasi & silsilah** (panel kanan Korpus) — konfirmasi atau hapus label saran aturan; usulkan relasi *mengubah/mencabut/menggantikan* dengan memilih pasal penetap. Bila Peninjau Hukum meminta revisi (status *Analis sedang melakukan revisi*), perbaiki jenis relasi atau pasal penetap lalu klik **Ajukan ulang**. Analis tidak dapat menyetujui relasinya sendiri.
3. **Perubahan regulasi** — klik *Bandingkan* untuk dokumen dengan dua versi terbit. Untuk tiap perubahan: pilih materialitas dan jenis, tulis alasan, **Simpan validasi**. Bila ragu secara hukum, **Eskalasi** ke Peninjau Hukum. Indikasi material dari sistem hanyalah petunjuk.
4. **Sumber regulasi** — daftarkan sumber baru (otoritas/portal); sumber baru berlaku setelah disetujui Manajer Kepatuhan. Sumber dapat *Tangguhkan*, *Aktifkan kembali*, atau *Pensiunkan*.
5. **Teks OCR** — untuk versi draf hasil pindai, bandingkan setiap pasal dengan *Lihat berkas asli*, lalu **Konfirmasi teks** atau **Koreksi teks** (baris yang terpotong PDF sudah digabung per paragraf/butir; teks baru berubah setelah *Simpan koreksi*).
6. **Tarik versi & status dokumen** — versi terbit tidak dapat dihapus; gunakan *Tarik* (alasan wajib) yang berlaku setelah disetujui Manajer. Panel *Status dokumen* menampilkan status beserta dasarnya; *Ubah status (override)* wajib justifikasi.

## Pejabat Kepatuhan (`officer`)

1. **Keberlakuan** — *Susun keputusan*: pilih peraturan, baca saran aturan (beserta kode alasannya), pilih keputusan, tulis alasan, centang pasal yang disitasi (dan pasal yang berlaku bila *Berlaku sebagian*), **Ajukan ke Manajer**. Perbarui profil organisasi bila izin berubah — keputusan terkait otomatis ditandai *Perlu ditinjau ulang*.
2. **Ekstrak kewajiban** — di Korpus, klik *Ekstrak kewajiban* pada pasal versi terbit yang keputusan keberlakuannya disetujui.
3. **Kewajiban** — buka *Mengapa AI mengusulkan ini?* untuk melihat frasa yang dipakai AI. Perbaiki ringkasan, pilih pemilik, centang konfirmasi tinjauan manual bila keyakinan rendah, **Validasi & ajukan persetujuan**. Kewajiban *Perlu ditinjau* (pasal sumber berubah) dibuka kembali dan dapat diarahkan ke pasal versi terbaru.
4. **Risiko & kontrol** — tambah risiko dan kontrol, tetapkan pemilik, petakan ke kewajiban aktif. Tinjau bukti (Terima/Tolak + rasional). Catat kesimpulan **desain** dan **operasional** beserta rasional, lalu **Ajukan sign-off**. Hasil sebagian/tidak efektif otomatis membuat temuan.
5. **Temuan & Remediasi** — *Pindai kesenjangan* untuk kewajiban tanpa kontrol; *Catat temuan* manual; tambah tindakan remediasi (tenggat dibatasi jendela tingkat keparahan); terima bukti penutupan.
6. **Laporan** — *Bangkitkan draf*, periksa 10 bagian, **Ajukan penerbitan**.

## Pemilik Bisnis/Kontrol (`owner`, `owner_it`, …)

Hanya melihat temuan, tindakan, dan bukti milik sendiri. Halaman awal: **Kontrol saya** — ringkasan kontrol, bukti yang perlu diunggah, temuan terbuka, tindakan terlambat, serta daftar *Kewajiban saya*.
1. **Kontrol saya** — unggah bukti untuk kontrol yang Anda miliki (*Kirim bukti untuk ditinjau*), dan isi **self-assessment** (apakah kontrol dirancang dan dijalankan sesuai kewajiban: Ya/Sebagian/Tidak; selain *Ya* wajib keterangan). Self-assessment menjadi masukan bagi Pejabat Kepatuhan, bukan sign-off.
2. **Temuan** — pada tindakan Anda: *Mulai kerjakan*, unggah bukti penutupan, tunggu bukti diterima Pejabat, *Tandai selesai*; bila perlu *Perpanjang jatuh tempo* (alasan wajib, tanggal asli tetap tercatat). Setelah semua tindakan selesai: **Ajukan penutupan**.

## Peninjau Hukum (`legal`)

Peninjau Hukum memberi pendapat hukum, bukan keputusan. Peran ini tidak menilai materialitas, tidak memvalidasi kewajiban, dan tidak mengubah relasi (hak relasi: hanya baca).

1. **Antrian hukum** (halaman awal setelah login) — semua eskalasi yang menunggu posisi hukum dari Perubahan regulasi, Keberlakuan, dan Kewajiban, ditambah relasi yang menunggu persetujuan Manajer. Klik **Buka** untuk menuju halamannya.
2. **Jawab eskalasi** (status *Menunggu Peninjau Hukum*): tulis posisi hukum lalu pilih minimal satu pasal yang disitasi. Tanpa sitasi, jawaban ditolak. Setelah dikirim, objek kembali ke pembuatnya (Analis atau Pejabat Kepatuhan) untuk dilanjutkan.
3. **Relasi dokumen** — dari Antrian hukum atau panel Relasi dokumen: pilih **Simpan catatan** (Manajer tetap dapat memutuskan) atau **Minta revisi** (catatan wajib; Manajer harus menunggu sampai Analis mengajukan ulang).
4. Posisi hukum disimpan berversi (v1, v2, …) di tabel `compliance.legal_position` beserta versi pasal yang disitasi; nomor versinya tampil di samping tulisan *Posisi hukum*. Jawaban baru untuk objek yang sama menjadi versi berikutnya tanpa menghapus versi lama.
5. Dapat membaca jejak audit.

## Manajer Kepatuhan (`manager`, `manager2`)

Pemberi persetujuan di enam titik kendali:

| # | Titik kendali | Halaman |
|---|---|---|
| 1 | Konfirmasi materialitas perubahan | Perubahan regulasi → *Konfirmasi material* |
| 2 | Keputusan keberlakuan | Keberlakuan → *Setujui* |
| 3 | Validasi kewajiban | Kewajiban → *Setujui* |
| 4 | Sign-off asesmen | Asesmen & sign-off → *Beri sign-off* |
| 5 | Penutupan temuan | Temuan → *Tutup temuan* / *Tolak penutupan* / *Terima risiko* / *Buka kembali* |
| 6 | Penerbitan laporan | Laporan → *Terbitkan* / *Tarik laporan* |

Selain enam titik kendali di atas, Manajer memutuskan **relasi dokumen** (Korpus atau Perubahan regulasi → panel Relasi dokumen): **Setujui** mengubah status dokumen target secara otomatis (mis. *Diubah*/*Dicabut*/*Dicabut sebagian*/*Digantikan*), **Tolak** wajib alasan dan tidak mengubah status. Selama status *Analis sedang melakukan revisi*, persetujuan belum dapat diberikan.

Manajer juga menyetujui atau menolak **sumber regulasi** baru (Sumber regulasi → *Setujui*/*Tolak*) dan **permintaan tarik versi** dari Analis (Korpus & pasal → *Setujui penarikan*); pengaju tidak dapat memutuskan permintaannya sendiri.

Pengembalian/penolakan selalu wajib alasan. Bila Anda pemilik tindakan atau pembuat objek, sistem menolak (gunakan `manager2`).

## Auditor Internal (`auditor`)

Hanya-baca di seluruh aplikasi. **Ruang auditor** (Laporan & Audit) berisi ringkasan (event audit, persetujuan maker-checker, bukti, panggilan AI) dan empat tab:
- **Ketertelusuran** — telusuri mundur dari butir laporan ke pasal sumber, atau maju dari pasal ke kewajiban, persetujuan, kontrol, asesmen, bukti, dan temuan.
- **Bukti & Integritas** — saring bukti per status, lalu **Verifikasi hash** untuk menghitung ulang SHA-256 berkas tersimpan.
- **Kelengkapan Jejak Audit** — **Jalankan pemeriksaan** untuk menguji bahwa setiap keputusan penting punya persetujuan, pemisahan tugas, dan event audit (termasuk kewajiban aktif yang pemiliknya nonaktif); hasilnya ikut tercatat di jejak audit.
- **Tata Kelola & Log AI** — log eksekusi AI (templat, model, validasi skema, sitasi, keyakinan, tinjauan manusia); klik baris untuk melihat prompt & respons.

**Ekspor jejak audit (CSV)** menyamarkan email dan nomor panjang. **Jejak audit** tetap dapat disaring per jenis objek, aksi, atau aktor. Laporan lama tetap dapat dibuka (terbit = beku).

## Eksekutif (`executive`)

**Beranda**: postur kepatuhan (kewajiban aktif, kontrol efektif, temuan terbuka, laporan terbit), temuan kritis & tinggi yang masih terbuka beserta pasal sumbernya, gap material (kewajiban tanpa kontrol), temuan per tingkat, dan tren bulanan (temuan baru vs asesmen efektif). Klik pasal untuk membaca teks sumbernya.

## Administrator Sistem (`admin`)

**Administrasi**:
- **Konfigurasi** — ubah parameter runtime (wajib justifikasi; tercatat di audit).
- **Pengguna & penetapan peran** — tambah pengguna, centang satu atau lebih peran per akun (wajib justifikasi). Kombinasi yang melanggar pemisahan tugas ditolak (Administrator + peran pengambil keputusan; Auditor Internal + peran yang dapat menulis). **Nonaktifkan** akun melepaskan kepemilikan kontrol/temuan/tindakan dan mendaftarkannya untuk ditetapkan ulang; riwayat tetap utuh.
- **Aturan taksonomi** — kelola aturan kata kunci → label (tema/populasi) yang dipakai untuk saran label; perubahan wajib justifikasi.
- **Pemantauan job** — lihat antrean outbox dan **Jalankan pemrosesan outbox**.

Administrator tidak dapat membuat atau menyetujui rekaman kepatuhan.

## Tanya regulasi (semua peran)

Ajukan pertanyaan; jawaban berupa kutipan pasal bersitasi. Bila korpus tidak memuat dasar yang cukup, jawabannya *INSUFFICIENT_BASIS*. Copilot bukan nasihat hukum.

## Istilah status

| Status | Arti |
|---|---|
| Draf AI | hasil mesin, belum divalidasi; tidak dihitung di mana pun |
| Menunggu persetujuan | diajukan ke Manajer |
| Aktif / Disetujui / Terbit | catatan resmi |
| Perlu ditinjau | sumbernya berubah material atau profil berubah |
| Risiko diterima | kesenjangan yang diterima, bukan diselesaikan |
| Digantikan | ada versi/keputusan/laporan yang lebih baru; tetap dapat dibaca |
| Menunggu Peninjau Hukum | dieskalasi ke Peninjau Hukum; belum dapat diajukan atau dipetakan |
| Analis sedang melakukan revisi | relasi diminta direvisi oleh Peninjau Hukum; Manajer menunggu |

## Fitur tahap 4

**Notifikasi** (kanan atas, semua peran): tugas, tenggat, eskalasi, dan persetujuan. Klik untuk membuka halamannya.

**Validasi kewajiban** (Pejabat): formulir *Validasi draf* memuat seluruh isian FRD §11.3. Isian wajib yang kosong disebutkan di bawah formulir. Centang *Selalu berlaku tanpa syarat* bila tidak ada kondisi. Materialitas selalu ditentukan manusia. Kewajiban dari peraturan yang belum berlaku berstatus *Menunggu tanggal berlaku* dan aktif sendiri pada harinya.

**Tenggat & kepemilikan**: pemilik *Terima* atau *Tolak* penugasan, Manajer *Setujui*. Pejabat menandai jadwal *Terpenuhi* dengan menunjuk bukti yang sudah diterima. Kewajiban yang tenggatnya tidak dapat dihitung tampil terpisah.

**Permintaan bukti**: Pejabat *Minta bukti*; pemilik *Tanggapi* dengan mengunggah atau *Nyatakan tidak tersedia* (menjadi temuan). Lewat tenggat diteruskan ke Manajer.

**Unggah bukti**: centang pernyataan data sintetis. Jenis, periode, sistem asal, dan masa berlaku dapat diisi. Pengunggah tidak dapat meninjau buktinya sendiri.

**Kampanye asesmen**: *Rencanakan* (pilih kontrol, kewajiban, peraturan, atau tema) → *Mulai* → nilai tiap kontrol di *Risiko & kontrol* → *Ajukan pengesahan* → Manajer *Sahkan*. Setelah disahkan terkunci; informasi baru memakai *Buka siklus*.

**Risiko & kontrol**: tingkat risiko dihitung dari kemungkinan × dampak. Kontrol menjadi aktif setelah pemilik dan jenis buktinya terisi. Pemetaan mencatat cakupan penuh atau sebagian beserta kekurangannya.

**Perubahan regulasi**: *Ambil untuk ditinjau* mencegah dua orang mengerjakan hal yang sama; *Tandai beberapa sebagai redaksional* untuk banyak perubahan sekaligus. Setelah Manajer mengonfirmasi, Pejabat mengisi *Konfirmasi dampak*.

**Profil & kriteria** (Keberlakuan): perubahan profil diusulkan Pejabat dan diputuskan Manajer. Kriteria menentukan saran keberlakuan, bukan keputusannya.

**Laporan**: dapat dibatasi pada peraturan tertentu dan diunduh sebagai PDF, DOCX, atau CSV (Indonesia/Inggris). Laporan yang ditarik tetap terlihat dengan tanda *DITARIK*.

**Administrasi**: bila tidak ada penyetuju yang sah, persetujuan muncul di *Persetujuan yang terblokir pemisahan tugas*; Administrator mengalihkannya kepada pengguna yang memenuhi syarat, tidak menyetujui sendiri.
