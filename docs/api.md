# Dokumentasi API RCIP v1

_Dibangkitkan otomatis (`python -m app.api_docs`) dari kode. Spesifikasi lengkap: [openapi.json](openapi.json); Swagger interaktif saat aplikasi berjalan: http://localhost:8000/docs._

## Konvensi

- Base path `/api/v1`; semua endpoint kecuali `/auth/login` dan `/health` memerlukan `Authorization: Bearer <JWT>`.
- Respons sukses: `{success, message, data, timestamp}`.
- Error (RFC 7807 + field lama): `{success:false, error_code, message, type, title, status, code, detail, instance, correlation_id, offending}`.
- Kirim `X-Correlation-Id` (UUID) untuk menelusuri permintaan; server mengembalikannya di header respons dan mencatatnya di audit.
- Otorisasi ditegakkan di server per peran (matriks FRD §4.2); UI hanya cermin.

## Kode error penting

| Kode | Arti |
|---|---|
| `SOD_VIOLATION` | Checker sama dengan maker / penyunting terakhir / pemilik tindakan |
| `BLOCKED_SOD` | Tidak ada penyetuju yang memenuhi syarat; Administrator harus mengalihkannya |
| `OBLIGATION_NOT_VALIDATED` | Kewajiban yang belum divalidasi tidak boleh dipetakan/ditautkan |
| `OBLIGATION_INCOMPLETE` | Isian wajib kewajiban kosong; lihat `offending.fields` |
| `PUBLICATION_METADATA_REQUIRED` | Tanggal penetapan/pengundangan belum terisi |
| `SYNTHETIC_ACK_REQUIRED` | Pernyataan data sintetis belum dicentang saat mengunggah bukti |
| `URL_NOT_ALLOWED` / `FETCH_FAILED` | URL di luar daftar sumber / situs tidak dapat diambil |
| `ASSESSMENT_IMMUTABLE` / `CAMPAIGN_IMMUTABLE` | Terkunci setelah disahkan |
| `ACCOUNT_LOCKED` / `SESSION_REVOKED` | Akun terkunci sementara / sesi sudah dicabut |
| `APPLICABILITY_NOT_APPROVED` | Ekstraksi butuh keputusan keberlakuan yang disetujui |
| `LOW_CONFIDENCE_REVIEW_REQUIRED` | Draf berkeyakinan rendah wajib dikonfirmasi telah ditinjau |
| `EVIDENCE_REQUIRED` / `CLOSURE_EVIDENCE_REQUIRED` | Butuh bukti berstatus ACCEPTED |
| `EVIDENCE_IMMUTABLE` / `REPORT_IMMUTABLE` / `VERSION_IMMUTABLE` | Objek terkunci setelah diterima/terbit |
| `DUE_DATE_EXCEEDS_WINDOW` | Tenggat melebihi jendela remediasi severity |
| `SCAN_FAILED` | Berkas unggahan ditolak pemeriksaan keamanan |
| `TOO_MANY_ATTEMPTS` | Pembatasan laju login |
| `VALIDATION_ERROR` | Body/parameter tidak valid; lihat `offending.field` |

## agent

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/v1/agent/batch/{gate}` | Konfirmasi label TERPILIH sekaligus. Keputusan kepatuhan tidak dapat disetujui massal. |
| POST | `/api/v1/agent/controls/approve` | Pejabat menetapkan pemilik + mengesahkan kontrol usulan AI; baru setelah ini kontrol menutup gap. |
| GET | `/api/v1/agent/inbox` | Titik kendali manusia yang menunggu setelah AI bekerja. |
| POST | `/api/v1/agent/run` | Run |
| GET | `/api/v1/agent/runs` | Runs |

## applicability

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/applicability` | List Decisions |
| POST | `/api/v1/compliance/applicability` | Create Decision |
| GET | `/api/v1/compliance/applicability-criteria` | List Criteria |
| POST | `/api/v1/compliance/applicability-criteria` | Create Criterion |
| POST | `/api/v1/compliance/applicability-criteria/{cid}/toggle` | Toggle Criterion |
| POST | `/api/v1/compliance/applicability/suggest` | Suggest |
| PATCH | `/api/v1/compliance/applicability/{did}` | Sunting draf. Penyunting terakhir tercatat sehingga tidak dapat menyetujuinya sendiri. |
| POST | `/api/v1/compliance/applicability/{did}/decision` | Titik kendali #2: penyetuju ≠ pembuat keputusan (juga CHECK di DB). |
| POST | `/api/v1/compliance/applicability/{did}/escalate` | Escalate |
| POST | `/api/v1/compliance/applicability/{did}/legal-answer` | Legal Answer |
| POST | `/api/v1/compliance/applicability/{did}/reopen` | REVIEW_REQUIRED → draf baru IN_ASSESSMENT. Keputusan lama tetap catatan resmi sampai draf baru disetujui. |
| POST | `/api/v1/compliance/applicability/{did}/submit` | Submit |
| GET | `/api/v1/compliance/profiles` | List Profiles |
| POST | `/api/v1/compliance/profiles/changes/{vid}/decision` | E7.1: setelah disetujui, keputusan APPROVED yang bersandar pada atribut yang berubah menjadi REVIEW_REQUIRED. |
| PUT | `/api/v1/compliance/profiles/{pid}` | Pejabat MENGUSULKAN perubahan profil. Profil baru berlaku setelah disetujui Manajer Kepatuhan; versi lama tetap tersimpan. |
| GET | `/api/v1/compliance/profiles/{pid}/versions` | Profile Versions |

## auditor

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/auditor/ai-logs` | Inspeksi log panggilan AI, validasi skema, grounding sitasi, dan tinjauan manusia (PDF hal. 18 & 21). |
| GET | `/api/v1/compliance/auditor/completeness` | Completeness |
| GET | `/api/v1/compliance/auditor/evidence` | List Evidence |
| POST | `/api/v1/compliance/auditor/evidence/{eid}/verify` | Hitung ulang SHA-256 berkas tersimpan dan bandingkan dengan hash saat unggah. |
| GET | `/api/v1/compliance/auditor/governance-logs` | Riwayat persetujuan maker-checker & log aktivitas/akses dokumen terkini (PDF hal. 24). |
| GET | `/api/v1/compliance/auditor/overview` | Overview |
| GET | `/api/v1/compliance/auditor/reports` | Reports For Audit |
| GET | `/api/v1/compliance/auditor/trace/provision/{pv_id}` | Arah maju: pasal -> kewajiban -> persetujuan -> kontrol -> asesmen -> bukti -> temuan. |
| GET | `/api/v1/compliance/auditor/trace/report/{rid}` | Arah mundur: butir laporan -> sitasi -> versi dokumen terbit; menandai butir yang tidak lagi terresolusi. |

## campaigns

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/campaigns` | List Campaigns |
| POST | `/api/v1/compliance/campaigns` | Create Campaign |
| GET | `/api/v1/compliance/campaigns/{cid}` | Campaign Detail |
| POST | `/api/v1/compliance/campaigns/{cid}/controls` | Perubahan lingkup setelah berjalan selalu tercatat beserta alasannya, bukan suntingan diam-diam. |
| POST | `/api/v1/compliance/campaigns/{cid}/reopen` | Informasi baru setelah sign-off → siklus baru; siklus lama dan kesimpulannya tetap utuh. |
| POST | `/api/v1/compliance/campaigns/{cid}/signoff` | Penandatangan ≠ setiap penilai pada kampanye (BR-CAS-004-1). Asesmen di dalamnya ikut disahkan. |
| POST | `/api/v1/compliance/campaigns/{cid}/start` | Start Campaign |
| POST | `/api/v1/compliance/campaigns/{cid}/submit` | Submit Campaign |

## compliance

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/assessments` | List Assessments |
| POST | `/api/v1/compliance/assessments/{aid}/signoff` | Titik kendali #4: pemberi sign-off ≠ asesor dan ≠ pengaju. |
| POST | `/api/v1/compliance/assessments/{aid}/submit` | Submit Assessment |
| GET | `/api/v1/compliance/controls` | List Controls |
| POST | `/api/v1/compliance/controls` | Create Control |
| GET | `/api/v1/compliance/controls/{control_id}` | Control Detail |
| PATCH | `/api/v1/compliance/controls/{control_id}` | Update Control |
| POST | `/api/v1/compliance/controls/{control_id}/assessments` | Assess |
| POST | `/api/v1/compliance/controls/{control_id}/evidence` | Upload Evidence |
| POST | `/api/v1/compliance/controls/{control_id}/evidence/{evidence_id}/link` | Link Evidence |
| POST | `/api/v1/compliance/controls/{control_id}/owner` | Set Control Owner |
| POST | `/api/v1/compliance/controls/{control_id}/retire` | BR-RCM-002-2: kontrol dipensiunkan, tidak dihapus; pemetaan aktifnya menjadi REVIEW_REQUIRED. |
| POST | `/api/v1/compliance/draft` | Draft |
| GET | `/api/v1/compliance/legal-queue` | Antrian Peninjau Hukum: semua eskalasi yang menunggu posisi hukum, dikumpulkan di satu tempat |
| GET | `/api/v1/compliance/obligations` | List Obligations |
| POST | `/api/v1/compliance/obligations/extract` | Extract |
| POST | `/api/v1/compliance/obligations/manual` | FR-AOM-004 (d) & krit. 5: Pejabat Kepatuhan menyusun kewajiban sendiri (tanpa AI), lalu kewajiban itu |
| GET | `/api/v1/compliance/obligations/vocabulary` | Pilihan nilai untuk formulir kewajiban (kosakata tertutup FRD §11.3). |
| PATCH | `/api/v1/compliance/obligations/{ob_id}` | Simpan suntingan tanpa mengajukan. Penyunting terakhir tercatat sehingga tidak dapat menyetujui sendiri. |
| POST | `/api/v1/compliance/obligations/{ob_id}/controls/{control_id}` | FR-RCM-003: pemetaan memuat cakupan FULL/PARTIAL; PARTIAL wajib menjelaskan kesenjangannya. |
| PUT | `/api/v1/compliance/obligations/{ob_id}/controls/{control_id}` | Ubah cakupan atau konfirmasi ulang pemetaan yang REVIEW_REQUIRED. |
| POST | `/api/v1/compliance/obligations/{ob_id}/decision` | Decide |
| POST | `/api/v1/compliance/obligations/{ob_id}/escalate` | W8 (FRD Eksibit 33; TRD AOM.ESCALATED_TO_LEGAL): IN_VALIDATION → PENDING_LEGAL oleh Pejabat Kepatuhan, pertanyaan wajib. |
| POST | `/api/v1/compliance/obligations/{ob_id}/legal-answer` | W8 (FRD Eksibit 33; TRD AOM.LEGAL_POSITION_RECORDED): PENDING_LEGAL → IN_VALIDATION oleh Peninjau Hukum. |
| POST | `/api/v1/compliance/obligations/{ob_id}/reopen` | W8: REVIEW_REQUIRED → IN_VALIDATION. Opsional: arahkan sitasi ke ketentuan yang sama pada versi terbit terbaru. |
| POST | `/api/v1/compliance/obligations/{ob_id}/retire` | FR-AOM-006: ACTIVE/REVIEW_REQUIRED/PENDING_EFFECTIVE → RETIRED, atau SUPERSEDED bila penggantinya disebutkan. |
| POST | `/api/v1/compliance/obligations/{ob_id}/risks/{risk_id}` | Link Risk |
| POST | `/api/v1/compliance/obligations/{ob_id}/uncontrolled-gap` | Cakupan NONE yang dicatat eksplisit → temuan otomatis; tingkatnya mengikuti materialitas kewajiban (BR-RCM-003-3). |
| POST | `/api/v1/compliance/obligations/{ob_id}/validate` | Validate |
| POST | `/api/v1/compliance/profiles` | Create Profile |
| GET | `/api/v1/compliance/risks` | List Risks |
| POST | `/api/v1/compliance/risks` | Create Risk |
| DELETE | `/api/v1/compliance/risks/{risk_id}` | BR-RCM-001-3: risiko yang tertaut kewajiban/kontrol tidak dapat dihapus, hanya dipensiunkan. Setiap risiko di sini |
| PATCH | `/api/v1/compliance/risks/{risk_id}` | Update Risk |
| POST | `/api/v1/compliance/risks/{risk_id}/retire` | Retire Risk |

## copilot

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/copilot/interactions` | FR-COP-004: log interaksi (pertanyaan, pasal yang diambil, model, templat). review=pending → antrean tinjauan. |
| POST | `/api/v1/copilot/interactions/{iid}/promote` | Hasil promosi SELALU draf dan melewati validasi + persetujuan biasa (BR-COP-006-1). Tautan ke interaksi permanen. |
| POST | `/api/v1/copilot/interactions/{iid}/request-review` | Request Review |
| POST | `/api/v1/copilot/query` | Query |
| POST | `/api/v1/copilot/reviews/{rid}/verdict` | Verdict |

## corpus

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/v1/citations/resolve` | KONTRAK ANTAR-MODUL (dibekukan Minggu 4). |
| GET | `/api/v1/corpus/catalog` | Catalog Search |
| POST | `/api/v1/corpus/changes` | Compute |
| GET | `/api/v1/corpus/documents` | List Documents |
| POST | `/api/v1/corpus/documents` | Create Document |
| DELETE | `/api/v1/corpus/documents/{doc_id}` | Dokumen hanya dapat dihapus bila belum pernah terbit (semua versinya draf) dan tidak dirujuk relasi. |
| GET | `/api/v1/corpus/documents/{doc_id}` | Get Document |
| PATCH | `/api/v1/corpus/documents/{doc_id}` | Perbaiki judul/jenis/penerbit kapan saja; nomor regulasi hanya selama belum pernah terbit |
| GET | `/api/v1/corpus/documents/{doc_id}/as-of` | Document As Of |
| POST | `/api/v1/corpus/documents/{doc_id}/status` | FR-RKM-010 (b): Analis menetapkan status berbeda dari usulan sistem dengan justifikasi wajib. |
| POST | `/api/v1/corpus/documents/{doc_id}/versions` | Upload Version |
| GET | `/api/v1/corpus/facets` | Catalog Facets |
| PATCH | `/api/v1/corpus/provision-versions/{pv_id}` | Correct Provision |
| POST | `/api/v1/corpus/provision-versions/{pv_id}/confirm-text` | FR-RKM-004: analis menyatakan teks hasil OCR sudah sesuai PDF aslinya (tanpa mengubah teks). |
| GET | `/api/v1/corpus/search` | Search |
| DELETE | `/api/v1/corpus/versions/{version_id}` | Hanya versi DRAF yang dapat dihapus. Versi terbit imutabel (trigger DB) → gunakan 'tarik versi'. |
| PATCH | `/api/v1/corpus/versions/{version_id}` | Perbaiki tanggal berlaku versi yang MASIH DRAF. Versi terbit imutabel: tarik lalu unggah ulang. |
| GET | `/api/v1/corpus/versions/{version_id}/file` | Berkas asli (PDF/TXT) sebuah versi, untuk dibandingkan dengan teks pasal (mis. memeriksa hasil OCR). |
| PATCH | `/api/v1/corpus/versions/{version_id}/origin-url` | Lengkapi URL asal versi lama yang belum tercatat. Sekali terisi URL http(s), URL dikunci. |
| GET | `/api/v1/corpus/versions/{version_id}/provisions` | List Provisions |
| POST | `/api/v1/corpus/versions/{version_id}/publish` | Publish |
| POST | `/api/v1/corpus/versions/{version_id}/withdraw` | FRD transisi PUBLISHED → WITHDRAWN: Analis MENGAJUKAN penarikan (alasan wajib); versi baru ditarik setelah |
| GET | `/api/v1/corpus/withdrawals` | Daftar permintaan tarik versi (bawaan semua; ?state=PENDING untuk antrian Manajer). |
| POST | `/api/v1/corpus/withdrawals/{wid}/decision` | Manajer Kepatuhan memutuskan penarikan (maker-checker: bukan pengaju). Disetujui → versi WITHDRAWN dan |

## corpus-fetch

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/corpus/curated-urls` | List Curated |
| POST | `/api/v1/corpus/curated-urls` | Propose Curated |
| POST | `/api/v1/corpus/curated-urls/{cid}/decision` | Decide Curated |
| POST | `/api/v1/corpus/curated-urls/{cid}/disable` | Disable Curated |
| POST | `/api/v1/corpus/documents/{doc_id}/fetch` | Fetch Document |

## corpus-review

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/v1/corpus/changes/{cid}/acknowledge-impact` | Group B menutup lingkar propagasi: dampak perubahan material sudah dipahami (event IMPACT_ACKNOWLEDGED). |
| POST | `/api/v1/corpus/changes/{cid}/claim` | Ambil (atau lepaskan) satu perubahan dari antrean supaya tidak dikerjakan dua orang. |
| POST | `/api/v1/corpus/changes/{cid}/confirm-materiality` | Titik kendali #1: konfirmasi materialitas oleh Manajer Kepatuhan (≠ analis validator). |
| POST | `/api/v1/corpus/changes/{cid}/escalate` | Escalate Change |
| POST | `/api/v1/corpus/changes/{cid}/legal-answer` | Answer Change |
| POST | `/api/v1/corpus/changes/{cid}/validate` | Validate Change |
| GET | `/api/v1/corpus/changesets` | List Changesets |
| GET | `/api/v1/corpus/changesets/{cs_id}` | Get Changeset |
| POST | `/api/v1/corpus/changesets/{cs_id}/mark-editorial` | E5.2: tandai beberapa perubahan sekaligus sebagai EDITORIAL_ONLY dengan satu justifikasi yang tercatat. |
| GET | `/api/v1/corpus/documents/{doc_id}/labels` | List Labels |
| POST | `/api/v1/corpus/documents/{doc_id}/labels` | Add Label |
| POST | `/api/v1/corpus/documents/{doc_id}/labels/suggest` | Suggest |
| POST | `/api/v1/corpus/labels/{lid}/confirm` | Confirm Label |
| POST | `/api/v1/corpus/labels/{lid}/remove` | Remove Label |
| GET | `/api/v1/corpus/relationships` | List Relationships |
| POST | `/api/v1/corpus/relationships` | Propose Relationship |
| DELETE | `/api/v1/corpus/relationships/{rid}` | Relasi regulasi: D = Analis. Hanya usulan (PROPOSED); relasi CONFIRMED sudah mengubah status dokumen → tidak boleh hilang. |
| PATCH | `/api/v1/corpus/relationships/{rid}` | Relasi regulasi: hanya Analis yang menyunting, selama masih diajukan atau sedang direvisi. |
| POST | `/api/v1/corpus/relationships/{rid}/confirm` | Konfirmasi relasi mengubah status dokumen. |
| POST | `/api/v1/corpus/relationships/{rid}/legal-note` | Peninjau Hukum memberi catatan hukum tanpa mengubah relasi; Manajer tetap boleh memutuskan. |
| POST | `/api/v1/corpus/relationships/{rid}/reject` | Manajer menolak usulan relasi (alasan wajib); status dokumen tidak berubah. Pengusul tidak boleh memutuskan. |
| POST | `/api/v1/corpus/relationships/{rid}/request-revision` | Peninjau Hukum minta revisi (catatan wajib): PROPOSED → REVISION_REQUESTED. Manajer menunggu revisi Analis. |
| POST | `/api/v1/corpus/relationships/{rid}/resubmit` | Analis merevisi lalu mengajukan ulang: REVISION_REQUESTED → PROPOSED (kembali menunggu Manajer). |
| POST | `/api/v1/corpus/relationships/{rid}/retract` | FRD Eksibit 23: Analis menarik relasi. Relasi yang mengubah status hukum menunggu persetujuan Manajer. |
| POST | `/api/v1/corpus/relationships/{rid}/retract-decision` | Disetujui → status dokumen target dihitung ulang dan objek hilirnya ditandai lewat event. |
| GET | `/api/v1/corpus/taxonomy/overview` | Vocabulary terkendali, aturan klasifikasi, dan daftar label lintas dokumen. |
| POST | `/api/v1/corpus/taxonomy/rules` | Create Rule |
| POST | `/api/v1/corpus/taxonomy/rules/{rid}` | Update Rule |

## corpus-sources

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/corpus/sources` | List Sources |
| POST | `/api/v1/corpus/sources` | Create Source |
| POST | `/api/v1/corpus/sources/{sid}/approve` | Decide Source |
| POST | `/api/v1/corpus/sources/{sid}/status` | Tangguhkan / aktifkan kembali / pensiunkan. RETIRED memerlukan hak D (hapus lunak) pada registri. |
| POST | `/api/v1/corpus/sources/{sid}/submit` | Ajukan ulang sumber yang dikembalikan (setelah diperbaiki). |

## deadlines

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/obligations/{ob_id}/occurrences` | Obligation Occurrences |
| GET | `/api/v1/compliance/occurrences` | Tenggat mendatang/terlambat + dua daftar pengecualian: tenggat tak terurai dan kewajiban berbasis peristiwa. |
| POST | `/api/v1/compliance/occurrences/{oid}/decision` | Pejabat menandai kemunculan terpenuhi (wajib menunjuk bukti yang sudah diterima) atau tidak terpenuhi (alasan wajib). |

## evidence-requests

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/evidence-requests` | List Requests |
| POST | `/api/v1/compliance/evidence-requests` | Create Request |
| POST | `/api/v1/compliance/evidence-requests/{rid}/cancel` | Cancel Request |
| POST | `/api/v1/compliance/evidence-requests/{rid}/unavailable` | E11.1: pemilik menyatakan bukti tidak dapat dihasilkan → temuan otomatis, bukan kesenjangan tersembunyi. |

## executive

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/executive/posture` | Posture |
| GET | `/api/v1/compliance/executive/trend` | Tren bulanan dari data transaksi: temuan baru, asesmen sign-off, asesmen sign-off EFFECTIVE, dan |

## findings

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/v1/compliance/actions/{aid}/cancel` | Cancel Action |
| POST | `/api/v1/compliance/actions/{aid}/complete` | BR-EVR-005-2: tindakan tidak dapat selesai tanpa bukti penutupan berstatus ACCEPTED. |
| POST | `/api/v1/compliance/actions/{aid}/evidence` | Upload Action Evidence |
| POST | `/api/v1/compliance/actions/{aid}/extend` | BR-EVR-005-3: perpanjangan tidak menimpa tanggal asli; riwayat dipertahankan. |
| POST | `/api/v1/compliance/actions/{aid}/start` | Start Action |
| GET | `/api/v1/compliance/evidence/{eid}/download` | Download Evidence |
| POST | `/api/v1/compliance/evidence/{eid}/review` | FR-EVR-003: penerimaan/penolakan wajib rasional; bukti ACCEPTED menjadi imutabel. |
| GET | `/api/v1/compliance/findings` | List Findings |
| POST | `/api/v1/compliance/findings` | FR-EVR-004: temuan manual wajib tertaut ke kewajiban, memiliki severity dan pemilik. |
| GET | `/api/v1/compliance/findings/{fid}` | Finding Detail |
| POST | `/api/v1/compliance/findings/{fid}/accept-risk` | Accept Risk |
| POST | `/api/v1/compliance/findings/{fid}/close` | FR-EVR-006: validator ≠ pemilik tindakan mana pun, ≠ pemunculan temuan, ≠ pengaju penutupan. |
| POST | `/api/v1/compliance/findings/{fid}/remediation` | Create Action |
| POST | `/api/v1/compliance/findings/{fid}/reopen` | Reopen |
| POST | `/api/v1/compliance/findings/{fid}/submit-closure` | Submit Closure |
| POST | `/api/v1/compliance/gaps/scan` | Scan |

## lain

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/health` | Health |

## owner

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/v1/compliance/owner/controls/{cid}/self-assessment` | Submit Self Assessment |
| POST | `/api/v1/compliance/owner/findings/{fid}/plan` | Save Plan |
| GET | `/api/v1/compliance/owner/workspace` | Workspace |

## ownership

| Metode | Path | Keterangan |
|---|---|---|
| POST | `/api/v1/compliance/obligations/{ob_id}/owner` | Reassign Obligation |
| GET | `/api/v1/compliance/ownership` | Riwayat pemilik. on_date menjawab "siapa pemiliknya pada tanggal itu". |
| GET | `/api/v1/compliance/ownership/pending` | Penetapan yang menunggu konfirmasi SAYA, dan (untuk Manajer) yang menunggu pengesahan. |
| POST | `/api/v1/compliance/ownership/{oid}/acknowledge` | Acknowledge |
| POST | `/api/v1/compliance/ownership/{oid}/approve` | Manajer Kepatuhan mengesahkan penetapan (≠ yang menetapkan). |

## platform

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/admin/jobs` | Admin Jobs |
| POST | `/api/v1/admin/jobs/outbox/run` | Memicu worker terjadwal; tidak memproses job di dalam request HTTP. |
| GET | `/api/v1/admin/sod-blocks` | List Sod Blocks |
| POST | `/api/v1/admin/sod-blocks/{bid}/reassign` | Reassign Sod Block |
| GET | `/api/v1/admin/users` | Admin List Users |
| POST | `/api/v1/admin/users` | Admin Create User |
| DELETE | `/api/v1/admin/users/{uid}` | D (soft): menonaktifkan akun, melepaskan assignment aktif, dan mempertahankan seluruh rekam historis. |
| PATCH | `/api/v1/admin/users/{uid}` | Admin Update User |
| GET | `/api/v1/audit` | Audit Log |
| GET | `/api/v1/audit/export` | Audit Export |
| POST | `/api/v1/auth/login` | FR-GOV-001: 5 kegagalan berturut-turut mengunci akun 15 menit (auth.lockout_threshold / auth.lockout_minutes). |
| POST | `/api/v1/auth/logout` | Akhiri sesi ini; token akses dan refresh token-nya langsung tidak berlaku. |
| GET | `/api/v1/auth/me` | Me |
| POST | `/api/v1/auth/refresh` | Tukar refresh token (sekali pakai) dengan token akses dan refresh token baru. |
| GET | `/api/v1/config` | List Config |
| PUT | `/api/v1/config/{key}` | Update Config |
| GET | `/api/v1/metrics` | Metrics |
| GET | `/api/v1/notifications` | My Notifications |
| POST | `/api/v1/notifications/read` | Tandai satu notifikasi (atau semuanya bila notification_id kosong) sebagai sudah dibaca. |
| GET | `/api/v1/users` | Direktori ringkas (id, username, peran) untuk pemilih pemilik/penanggung jawab di formulir. |

## reporting

| Metode | Path | Keterangan |
|---|---|---|
| GET | `/api/v1/compliance/dashboard` | Dashboard |
| GET | `/api/v1/compliance/reports` | List Reports |
| POST | `/api/v1/compliance/reports` | FR-DBR-006: Pejabat Kepatuhan membangkitkan draf; gagal bila ada angka/sitasi yang tak dapat ditelusuri. |
| GET | `/api/v1/compliance/reports/{rid}` | Get Report |
| POST | `/api/v1/compliance/reports/{rid}/decision` | DRR-10: penerbit harus berbeda dari pembangkit laporan. |
| GET | `/api/v1/compliance/reports/{rid}/export` | Ekspor laporan (PDF, Word, CSV) dalam bahasa Indonesia atau Inggris. Kutipan pasal selalu teks asli Indonesia (DRR-12). |
| POST | `/api/v1/compliance/reports/{rid}/regenerate` | Regenerate Report |
| POST | `/api/v1/compliance/reports/{rid}/submit` | Submit Report |
| POST | `/api/v1/compliance/reports/{rid}/withdraw` | Withdraw Report |
| GET | `/api/v1/compliance/trace/obligations/{ob_id}` | Rantai: pasal → versi → dokumen → kewajiban → persetujuan → kontrol → asesmen → bukti → temuan → remediasi. |
