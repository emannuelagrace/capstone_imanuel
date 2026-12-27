# Kurasi peraturan resmi

FRD (A-01) meminta 30–50 peraturan **resmi**. Berkas resminya harus diunduh dan diperiksa oleh tim, lalu dicatat di
`daftar_kurasi.csv`. Kolomnya:

| Kolom | Isi |
|---|---|
| `nomor` | nomor lengkap beserta penerbitnya, mis. `16/POJK.04/2020` atau `UU 21 TAHUN 2011` |
| `jenis` | UU, PP, PERPRES, POJK, SEOJK, PBI, PADG, … (daftar tertutup di `app/shared/vocabularies.py`) |
| `judul`, `penerbit` | persis seperti di halaman depan |
| `tgl_penetapan`, `tgl_pengundangan`, `tgl_berlaku` | `YYYY-MM-DD`, dibaca dari halaman penutup |
| `url_resmi` | alamat berkas di situs resmi (ojk.go.id, bi.go.id, peraturan.go.id) |
| `diperiksa_oleh`, `status` | nama pemeriksa · `SIAP`, `PERLU_DICEK`, atau `BELUM` |

Setiap baris `SIAP` dimasukkan lewat **Pusat Regulasi → Korpus & pasal**: daftarkan dokumen, lalu *Ambil dari situs resmi*
atau unggah berkasnya. Baris yang sudah terisi berasal dari berkas resmi yang memang sudah ada di `data/korpus`.
