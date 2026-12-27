# Data Dictionary RCIP

_Dibangkitkan otomatis oleh `python -m seed.data_dictionary` dari skema database (seluruh migrasi alembic). Jangan disunting manual; jalankan ulang setelah migrasi baru._

Konvensi: semua ID UUID v4; waktu `timestamptz` (UTC); tanggal hukum `date`. Kolom berlabel **PK**/**FK** menunjukkan kunci; FK memakai `ON DELETE RESTRICT` sehingga rantai tidak dapat terputus.

| Tabel | Deskripsi |
|---|---|
| `compliance.applicability_criterion` | Kriteria terkendali yang menghasilkan saran keberlakuan dari atribut profil. |
| `compliance.applicability_decision` | Keputusan keberlakuan W7 (titik kendali #2) dengan sitasi & snapshot profil. |
| `compliance.assessment` | Kesimpulan efektivitas desain & operasional; sign-off (titik kendali #4). |
| `compliance.assessment_campaign` | Kampanye asesmen: periode, lingkup kontrol yang dibekukan, versi dasar, dan pengesahan; imutabel setelah SIGNED_OFF. |
| `compliance.compliance_report` | Laporan W14; ISSUED imutabel (trigger), penerbit ≠ pembangkit (titik kendali #6). |
| `compliance.control` | Kontrol mitigasi beserta pemiliknya. |
| `compliance.control_evidence_map` | Satu bukti untuk beberapa kontrol (n-m). |
| `compliance.control_self_assessment` | Self-assessment Pemilik Kontrol (desain & operasional: YES/PARTIAL/NO); masukan bagi Pejabat, bukan sign-off. |
| `compliance.evidence` | Bukti kontrol / bukti penutupan tindakan; ACCEPTED imutabel (trigger). |
| `compliance.evidence_request` | Permintaan bukti kepada pemilik kontrol beserta tenggat, eskalasi, dan alasan bila tidak tersedia. |
| `compliance.finding` | Temuan W12 dengan severity, pemilik, target, penutupan (titik kendali #5). |
| `compliance.legal_position` | Posisi hukum Peninjau Hukum (berversi) atas eskalasi perubahan, keberlakuan, atau kewajiban. |
| `compliance.legal_position_citation` | Pasal yang disitasi posisi hukum, menunjuk versi pasal tertentu (provision_version). |
| `compliance.obligation` | Kewajiban terstruktur; AI_DRAFT tidak pernah dihitung/dipetakan (ditegakkan DB). |
| `compliance.obligation_control_map` | Pemetaan banyak-ke-banyak kewajiban ↔ kontrol (trigger memblokir draf AI). |
| `compliance.obligation_occurrence` | Jadwal jatuh tempo per periode; tidak dibuat untuk kewajiban berbasis peristiwa. |
| `compliance.obligation_risk_map` | Satu risiko untuk beberapa kewajiban (n-m). |
| `compliance.organisation_profile` | Profil organisasi sintetis berversi; dasar keputusan keberlakuan. |
| `compliance.organisation_profile_version` | Usulan dan versi profil organisasi beserta keputusan Manajer. |
| `compliance.ownership_history` | Riwayat pemilik kewajiban/kontrol: penetapan, konfirmasi, penolakan, dan persetujuan. |
| `compliance.remediation_action` | Tindakan remediasi dengan tenggat asli + riwayat perpanjangan. |
| `compliance.risk` | Risiko ketidakpatuhan per kewajiban. |
| `compliance.uncontrolled_gap` | Keputusan tertulis bahwa sebuah kewajiban belum punya kontrol, tertaut ke temuannya. |
| `corpus.change` | Perubahan per ketentuan + status reviu W5 (titik kendali #1) dan permukaan dampak. |
| `corpus.change_set` | Perbandingan dua versi dokumen. |
| `corpus.curated_url` | URL resmi yang disetujui Manajer untuk diperiksa seminggu sekali. |
| `corpus.document` | Identitas peraturan (nomor kanonik unik) dan status keberlakuannya. |
| `corpus.document_version` | Versi imutabel sebuah dokumen setelah PUBLISHED (trigger). |
| `corpus.provision` | Identitas ketentuan (Pasal) lintas versi. |
| `corpus.provision_version` | Teks ketentuan pada versi tertentu; target semua sitasi; imutabel bila versinya terbit. |
| `corpus.regulatory_source` | Otoritas/portal asal dokumen (OJK, BI, JDIH). |
| `corpus.relationship` | Silsilah antardokumen (mengubah/mencabut/merujuk) dengan sitasi penetap. |
| `corpus.taxonomy_label` | Label taksonomi terkendali (tema, populasi) — saran aturan dikonfirmasi manusia. |
| `corpus.taxonomy_rule` | Aturan kata kunci → label taksonomi yang dikelola Administrator Sistem; dipakai untuk saran label. |
| `corpus.version_withdrawal` | Permintaan tarik versi terbit (alasan wajib) dan keputusan Manajer; disetujui → versi WITHDRAWN. |
| `platform.agent_run` | Putaran asisten AI dan ringkasan hasil tiap tahap. |
| `platform.ai_call_log` | Setiap panggilan AI: templat+versi, model, prompt, respons mentah, validasi skema, grounding. |
| `platform.app_user` | Akun pengguna dan perannya (8 persona + tambahan sintetis); multi-peran di kolom roles. Password PBKDF2. |
| `platform.approval` | Keputusan maker-checker pada 6 titik kendali; append-only; snapshot status objek. |
| `platform.audit_event` | Jejak audit append-only (trigger menolak UPDATE/DELETE). Setiap transisi status. |
| `platform.config` | Parameter runtime teraudit (FR-GOV-007) dengan batas min/maks. |
| `platform.copilot_promotion` | Tautan permanen dari jawaban copilot ke draf yang dibuat darinya. |
| `platform.copilot_review` | Permintaan tinjauan manusia atas jawaban copilot berkeyakinan rendah (FR-COP-005). |
| `platform.notification` | Notifikasi dalam aplikasi per pengguna. |
| `platform.outbox` | Event domain (transactional outbox) untuk pemrosesan asinkron oleh worker. |
| `platform.sod_block` | Persetujuan tanpa penyetuju yang sah dan pengalihannya oleh Administrator. |
| `platform.user_session` | Sesi login: token penyegar (hash), rotasi, dan pencabutan. |

## `compliance.applicability_criterion`

Kriteria terkendali yang menghasilkan saran keberlakuan dari atribut profil.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `document_id` | uuid | ya | FK → `corpus.document` |  |
| `name` | text | tidak |  |  |
| `field` | text | tidak |  |  |
| `operator` | text | tidak |  |  |
| `values` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `outcome` | text | tidak |  |  |
| `priority` | integer | tidak |  | Default: `100`. |
| `is_active` | boolean | tidak |  | Default: `true`. |
| `citation_provision_version_id` | uuid | ya | FK → `corpus.provision_version` |  |
| `created_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `applicability_criterion_operator_check`: `CHECK ((operator = ANY (ARRAY['IN'::text, 'NOT_IN'::text, 'CONTAINS_ANY'::text, 'EXISTS'::text])))`
- `applicability_criterion_outcome_check`: `CHECK ((outcome = ANY (ARRAY['APPLICABLE'::text, 'PARTIALLY_APPLICABLE'::text, 'NOT_APPLICABLE'::text, 'REQUIRES_FURTHER_REVIEW'::text])))`

## `compliance.applicability_decision`

Keputusan keberlakuan W7 (titik kendali #2) dengan sitasi & snapshot profil.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `target_version_id` | uuid | tidak | FK → `corpus.document_version` |  |
| `profile_id` | uuid | tidak | FK → `compliance.organisation_profile` |  |
| `decision_value` | text | tidak |  |  |
| `reason_text` | text | tidak |  |  |
| `relied_upon_attributes` | jsonb | tidak |  | Snapshot atribut profil yang dijadikan dasar keputusan. Default: `'{}'::jsonb`. |
| `maker_id` | uuid | tidak | FK → `platform.app_user` |  |
| `approver_id` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'IN_ASSESSMENT'::text`. |
| `cited_provision_version_ids` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `scope_provision_version_ids` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `legal_question` | text | ya |  | Pertanyaan hukum saat dieskalasi ke Peninjau Hukum. |
| `submitted_at` | timestamp with time zone | ya |  |  |
| `decided_at` | timestamp with time zone | ya |  |  |
| `return_reason` | text | ya |  |  |
| `review_owner_id` | uuid | ya | FK → `platform.app_user` |  |
| `review_target_date` | date | ya |  |  |
| `suggested_value` | text | ya |  |  |
| `superseded_by` | uuid | ya | FK → `compliance.applicability_decision` |  |
| `legal_position_id` | uuid | ya | FK → `compliance.legal_position` | Posisi hukum yang dipakai (FK ke compliance.legal_position). |
| `legal_position_version` | integer | ya |  | Versi posisi hukum yang dipakai saat keputusan dibuat. |
| `last_editor_id` | uuid | ya | FK → `platform.app_user` |  |

Aturan (CHECK):
- `ck_applicability_sod`: `CHECK (((approver_id IS NULL) OR (approver_id <> maker_id)))`
- `ck_applicability_state`: `CHECK ((state = ANY (ARRAY['IN_ASSESSMENT'::text, 'PENDING_LEGAL'::text, 'PENDING_APPROVAL'::text, 'APPROVED'::text, 'REJECTED_TO_MAKER'::text, 'REVIEW_REQUIRED'::text, 'SUPERSEDED'::text])))`
- `ck_applicability_value`: `CHECK ((decision_value = ANY (ARRAY['APPLICABLE'::text, 'PARTIALLY_APPLICABLE'::text, 'NOT_APPLICABLE'::text, 'REQUIRES_FURTHER_REVIEW'::text]))) NOT VALID`

Trigger:
- `trg_decision_immutable` (DELETE/UPDATE)

## `compliance.assessment`

Kesimpulan efektivitas desain & operasional; sign-off (titik kendali #4).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `control_id` | uuid | tidak | FK → `compliance.control` |  |
| `result` | text | tidak |  |  |
| `notes` | text | ya |  |  |
| `assessed_by` | uuid | ya | FK → `platform.app_user` |  |
| `assessed_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `design_result` | text | ya |  |  |
| `operating_result` | text | ya |  |  |
| `design_rationale` | text | ya |  |  |
| `operating_rationale` | text | ya |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'CONCLUDED'::text`. |
| `submitted_by` | uuid | ya | FK → `platform.app_user` |  |
| `submitted_at` | timestamp with time zone | ya |  |  |
| `signed_off_by` | uuid | ya | FK → `platform.app_user` |  |
| `signed_off_at` | timestamp with time zone | ya |  |  |
| `return_reason` | text | ya |  |  |
| `period_start` | date | ya |  |  |
| `period_end` | date | ya |  |  |
| `scope` | character varying | ya |  |  |
| `risk_rating` | character varying | ya |  |  |
| `next_review_date` | date | ya |  |  |
| `campaign_id` | uuid | ya | FK → `compliance.assessment_campaign` |  |

Aturan (CHECK):
- `ck_assessment_design_operating`: `CHECK ((NOT ((design_result = 'INEFFECTIVE'::text) AND (operating_result = 'EFFECTIVE'::text))))`
- `ck_assessment_signoff_sod`: `CHECK (((signed_off_by IS NULL) OR (signed_off_by <> assessed_by)))`
- `ck_assessment_state`: `CHECK ((state = ANY (ARRAY['CONCLUDED'::text, 'PENDING_SIGNOFF'::text, 'SIGNED_OFF'::text])))`

Trigger:
- `trg_assessment_immutable` (UPDATE/DELETE)

## `compliance.assessment_campaign`

Kampanye asesmen: periode, lingkup kontrol yang dibekukan, versi dasar, dan pengesahan; imutabel setelah SIGNED_OFF.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `name` | text | tidak |  |  |
| `period_start` | date | tidak |  |  |
| `period_end` | date | tidak |  |  |
| `assessment_type` | text | tidak |  |  |
| `scope_definition` | jsonb | tidak |  | Default: `'{}'::jsonb`. |
| `resolved_control_ids` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `basis_versions` | jsonb | tidak |  | Default: `'{}'::jsonb`. |
| `scope_changes` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PLANNED'::text`. |
| `cycle` | integer | tidak |  | Default: `1`. |
| `reopened_from` | uuid | ya | FK → `compliance.assessment_campaign` |  |
| `summary_snapshot` | jsonb | ya |  |  |
| `returned_reason` | text | ya |  |  |
| `created_by` | uuid | tidak | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `started_at` | timestamp with time zone | ya |  |  |
| `submitted_by` | uuid | ya | FK → `platform.app_user` |  |
| `submitted_at` | timestamp with time zone | ya |  |  |
| `signed_off_by` | uuid | ya | FK → `platform.app_user` |  |
| `signed_off_at` | timestamp with time zone | ya |  |  |

Aturan (CHECK):
- `assessment_campaign_assessment_type_check`: `CHECK ((assessment_type = ANY (ARRAY['DESIGN_ONLY'::text, 'OPERATING_EFFECTIVENESS'::text, 'BOTH'::text])))`
- `assessment_campaign_state_check`: `CHECK ((state = ANY (ARRAY['PLANNED'::text, 'IN_PROGRESS'::text, 'UNDER_REVIEW'::text, 'PENDING_SIGNOFF'::text, 'SIGNED_OFF'::text, 'CANCELLED'::text])))`
- `ck_campaign_period`: `CHECK ((period_end >= period_start))`
- `ck_campaign_sod`: `CHECK (((signed_off_by IS NULL) OR (signed_off_by <> submitted_by)))`

Trigger:
- `trg_campaign_immutable` (UPDATE/DELETE)

## `compliance.compliance_report`

Laporan W14; ISSUED imutabel (trigger), penerbit ≠ pembangkit (titik kendali #6).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `title` | text | tidak |  |  |
| `payload` | jsonb | tidak |  | Isi laporan yang dibekukan saat terbit (DRR-07). |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'DRAFT'::text`. |
| `created_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `generated_by` | uuid | ya | FK → `platform.app_user` |  |
| `submitted_at` | timestamp with time zone | ya |  |  |
| `issued_by` | uuid | ya | FK → `platform.app_user` |  |
| `issued_at` | timestamp with time zone | ya |  |  |
| `return_reason` | text | ya |  |  |
| `withdrawn_reason` | text | ya |  |  |
| `withdrawn_at` | timestamp with time zone | ya |  |  |
| `superseded_by` | uuid | ya | FK → `compliance.compliance_report` |  |
| `disclaimer_version` | text | ya |  |  |
| `scope_key` | text | tidak |  | Default: `'ALL'::text`. |

Aturan (CHECK):
- `ck_report_issue_sod`: `CHECK (((issued_by IS NULL) OR (generated_by IS NULL) OR (issued_by <> generated_by) OR (disclaimer_version = 'legacy'::text)))`
- `ck_report_state`: `CHECK ((state = ANY (ARRAY['DRAFT'::text, 'PENDING_APPROVAL'::text, 'ISSUED'::text, 'SUPERSEDED'::text, 'WITHDRAWN'::text])))`

Trigger:
- `trg_report_immutable` (DELETE/UPDATE)

## `compliance.control`

Kontrol mitigasi beserta pemiliknya.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `risk_id` | uuid | ya | FK → `compliance.risk` |  |
| `title` | text | tidak |  |  |
| `owner_id` | uuid | ya | FK → `platform.app_user` |  |
| `source_changed` | boolean | tidak |  | Default: `false`. |
| `origin` | text | tidak |  | Default: `'HUMAN'::text`. |
| `review_state` | text | tidak |  | Default: `'APPROVED'::text`. |
| `reviewed_by` | uuid | ya | FK → `platform.app_user` |  |
| `description` | text | ya |  |  |
| `control_type` | text | ya |  |  |
| `automation_level` | text | ya |  |  |
| `frequency` | text | ya |  |  |
| `responsible_function` | text | ya |  |  |
| `expected_evidence_type` | text | ya |  |  |
| `procedure_reference` | text | ya |  |  |
| `lifecycle_state` | text | tidak |  | Default: `'ACTIVE'::text`. |
| `retired_reason` | text | ya |  |  |

Aturan (CHECK):
- `control_automation_level_check`: `CHECK (((automation_level IS NULL) OR (automation_level = ANY (ARRAY['MANUAL'::text, 'SEMI_AUTOMATED'::text, 'AUTOMATED'::text]))))`
- `control_control_type_check`: `CHECK (((control_type IS NULL) OR (control_type = ANY (ARRAY['PREVENTIVE'::text, 'DETECTIVE'::text, 'CORRECTIVE'::text]))))`
- `control_frequency_check`: `CHECK (((frequency IS NULL) OR (frequency = ANY (ARRAY['EVENT_DRIVEN'::text, 'DAILY'::text, 'WEEKLY'::text, 'MONTHLY'::text, 'QUARTERLY'::text, 'SEMI_ANNUAL'::text, 'ANNUAL'::text, 'CONTINUOUS'::text]))))`
- `control_lifecycle_state_check`: `CHECK ((lifecycle_state = ANY (ARRAY['DRAFT'::text, 'ACTIVE'::text, 'RETIRED'::text])))`
- `control_review_state_check`: `CHECK ((review_state = ANY (ARRAY['PROPOSED'::text, 'APPROVED'::text])))`

## `compliance.control_evidence_map`

Satu bukti untuk beberapa kontrol (n-m).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `control_id` | uuid | tidak | PK |  |
| `evidence_id` | uuid | tidak | PK |  |

## `compliance.control_self_assessment`

Self-assessment Pemilik Kontrol (desain & operasional: YES/PARTIAL/NO); masukan bagi Pejabat, bukan sign-off.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `control_id` | uuid | tidak | FK → `compliance.control` |  |
| `design_answer` | text | tidak |  |  |
| `operating_answer` | text | tidak |  |  |
| `comment` | text | ya |  |  |
| `submitted_by` | uuid | tidak | FK → `platform.app_user` |  |
| `submitted_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `control_self_assessment_design_answer_check`: `CHECK ((design_answer = ANY (ARRAY['YES'::text, 'PARTIAL'::text, 'NO'::text])))`
- `control_self_assessment_operating_answer_check`: `CHECK ((operating_answer = ANY (ARRAY['YES'::text, 'PARTIAL'::text, 'NO'::text])))`

## `compliance.evidence`

Bukti kontrol / bukti penutupan tindakan; ACCEPTED imutabel (trigger).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `control_id` | uuid | ya | FK → `compliance.control` |  |
| `filename` | text | tidak |  |  |
| `object_key` | text | tidak |  |  |
| `sha256` | character varying | tidak |  | Checksum isi berkas/teks. |
| `uploaded_by` | uuid | ya | FK → `platform.app_user` |  |
| `uploaded_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `remediation_action_id` | uuid | ya | FK → `compliance.remediation_action` |  |
| `description` | text | ya |  |  |
| `size_bytes` | bigint | ya |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'SUBMITTED'::text`. |
| `reviewed_by` | uuid | ya | FK → `platform.app_user` |  |
| `reviewed_at` | timestamp with time zone | ya |  |  |
| `review_rationale` | text | ya |  |  |
| `ai_review` | jsonb | ya |  |  |
| `request_id` | uuid | ya | FK → `compliance.evidence_request` |  |
| `evidence_type` | text | ya |  |  |
| `period_start` | date | ya |  |  |
| `period_end` | date | ya |  |  |
| `source_system` | text | ya |  |  |
| `valid_until` | date | ya |  |  |
| `is_synthetic` | boolean | tidak |  | Default: `false`. |
| `supersedes_id` | uuid | ya | FK → `compliance.evidence` |  |

Aturan (CHECK):
- `ck_evidence_reviewer_differs`: `CHECK (((reviewed_by IS NULL) OR (uploaded_by IS NULL) OR (reviewed_by <> uploaded_by))) NOT VALID`
- `ck_evidence_state`: `CHECK ((state = ANY (ARRAY['SUBMITTED'::text, 'ACCEPTED'::text, 'REJECTED'::text, 'SUPERSEDED'::text, 'EXPIRED'::text])))`
- `ck_evidence_target`: `CHECK (((control_id IS NOT NULL) OR (remediation_action_id IS NOT NULL)))`

Trigger:
- `trg_evidence_immutable` (DELETE/UPDATE)

## `compliance.evidence_request`

Permintaan bukti kepada pemilik kontrol beserta tenggat, eskalasi, dan alasan bila tidak tersedia.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `control_id` | uuid | tidak | FK → `compliance.control` |  |
| `campaign_id` | uuid | ya | FK → `compliance.assessment_campaign` |  |
| `occurrence_id` | uuid | ya | FK → `compliance.obligation_occurrence` |  |
| `description` | text | tidak |  |  |
| `expected_type` | text | tidak |  |  |
| `period_start` | date | ya |  |  |
| `period_end` | date | ya |  |  |
| `owner_id` | uuid | tidak | FK → `platform.app_user` |  |
| `due_date` | date | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'REQUESTED'::text`. |
| `override_reason` | text | ya |  |  |
| `unavailable_reason` | text | ya |  |  |
| `finding_id` | uuid | ya | FK → `compliance.finding` |  |
| `escalated_at` | timestamp with time zone | ya |  |  |
| `created_by` | uuid | tidak | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `evidence_request_state_check`: `CHECK ((state = ANY (ARRAY['REQUESTED'::text, 'SUBMITTED'::text, 'FULFILLED'::text, 'UNAVAILABLE'::text, 'CANCELLED'::text])))`

## `compliance.finding`

Temuan W12 dengan severity, pemilik, target, penutupan (titik kendali #5).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `obligation_id` | uuid | ya | FK → `compliance.obligation` |  |
| `kind` | text | tidak |  |  |
| `description` | text | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'OPEN'::text`. |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `title` | text | ya |  |  |
| `severity` | text | tidak |  | Default: `'MEDIUM'::text`. |
| `source_type` | text | tidak |  | Default: `'MANUAL'::text`. |
| `control_id` | uuid | ya | FK → `compliance.control` |  |
| `assessment_id` | uuid | ya | FK → `compliance.assessment` |  |
| `owner_id` | uuid | ya | FK → `platform.app_user` |  |
| `raised_by` | uuid | ya | FK → `platform.app_user` |  |
| `target_closure_date` | date | ya |  |  |
| `closure_submitted_by` | uuid | ya | FK → `platform.app_user` |  |
| `closure_submitted_at` | timestamp with time zone | ya |  |  |
| `closed_by` | uuid | ya | FK → `platform.app_user` |  |
| `closed_at` | timestamp with time zone | ya |  |  |
| `closure_rationale` | text | ya |  |  |
| `risk_acceptance_rationale` | text | ya |  |  |
| `risk_accepted_by` | uuid | ya | FK → `platform.app_user` |  |
| `risk_review_date` | date | ya |  |  |
| `reopened_count` | integer | tidak |  | Default: `0`. |
| `updated_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `root_cause` | text | ya |  |  |
| `recommendation` | text | ya |  |  |
| `priority` | character varying | ya |  |  |
| `related_obligation_ids` | jsonb | tidak |  | Default: `'[]'::jsonb`. |

Aturan (CHECK):
- `ck_finding_closure_sod`: `CHECK (((closed_by IS NULL) OR (raised_by IS NULL) OR (closed_by <> raised_by)))`
- `ck_finding_linked`: `CHECK (((obligation_id IS NOT NULL) OR (control_id IS NOT NULL)))`
- `ck_finding_severity`: `CHECK ((severity = ANY (ARRAY['CRITICAL'::text, 'HIGH'::text, 'MEDIUM'::text, 'LOW'::text])))`
- `ck_finding_state`: `CHECK ((state = ANY (ARRAY['OPEN'::text, 'ACTION_PLANNED'::text, 'IN_REMEDIATION'::text, 'PENDING_CLOSURE_VALIDATION'::text, 'CLOSED'::text, 'RISK_ACCEPTED'::text, 'REVIEW_REQUIRED'::text])))`
- `finding_priority_check`: `CHECK (((priority IS NULL) OR ((priority)::text = ANY ((ARRAY['HIGH'::character varying, 'MEDIUM'::character varying, 'LOW'::character varying])::text[]))))`

## `compliance.legal_position`

Posisi hukum Peninjau Hukum (berversi) atas eskalasi perubahan, keberlakuan, atau kewajiban.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `subject_type` | text | tidak |  | Jenis objek yang dieskalasi: APPLICABILITY, OBLIGATION, atau CHANGE. |
| `subject_id` | uuid | tidak |  |  |
| `version` | integer | tidak |  |  |
| `question` | text | ya |  |  |
| `position_text` | text | tidak |  | Isi posisi hukum dari Peninjau Hukum. |
| `reviewer_id` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `legal_position_subject_type_check`: `CHECK ((subject_type = ANY (ARRAY['APPLICABILITY'::text, 'OBLIGATION'::text, 'CHANGE'::text])))`

## `compliance.legal_position_citation`

Pasal yang disitasi posisi hukum, menunjuk versi pasal tertentu (provision_version).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `legal_position_id` | uuid | tidak | PK | Posisi hukum yang dipakai (FK ke compliance.legal_position). |
| `provision_version_id` | uuid | tidak | PK |  |

## `compliance.obligation`

Kewajiban terstruktur; AI_DRAFT tidak pernah dihitung/dipetakan (ditegakkan DB).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `applicability_decision_id` | uuid | tidak | FK → `compliance.applicability_decision` |  |
| `primary_citation_id` | uuid | tidak | FK → `corpus.provision_version` | Sitasi wajib ke provision_version — inti ketertelusuran. |
| `original_text` | text | tidak |  |  |
| `plain_language_summary` | text | ya |  |  |
| `required_actions` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `frequency` | text | ya |  |  |
| `deadline_expression` | text | ya |  |  |
| `required_evidence` | text | ya |  |  |
| `confidence` | numeric | ya |  |  |
| `derived_from_ai` | boolean | tidak |  | True bila dibuat dari draf AI. Default: `true`. |
| `owner_id` | uuid | ya | FK → `platform.app_user` |  |
| `validator_id` | uuid | ya | FK → `platform.app_user` |  |
| `approver_id` | uuid | ya | FK → `platform.app_user` |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'AI_DRAFT'::text`. |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `supporting_phrases` | jsonb | tidak |  | Kutipan verbatim dari teks pasal yang mendasari draf AI (explainability). Default: `'[]'::jsonb`. |
| `ai_call_id` | uuid | ya | FK → `platform.ai_call_log` |  |
| `model_id` | text | ya |  |  |
| `low_confidence` | boolean | tidak |  | Keyakinan AI di bawah ai.confidence_floor; wajib konfirmasi tinjauan manual. Default: `false`. |
| `low_confidence_reviewed_by` | uuid | ya | FK → `platform.app_user` |  |
| `reopen_reason` | text | ya |  |  |
| `legal_question` | text | ya |  | Pertanyaan hukum saat dieskalasi ke Peninjau Hukum. |
| `legal_position_id` | uuid | ya | FK → `compliance.legal_position` | Posisi hukum yang dipakai (FK ke compliance.legal_position). |
| `legal_position_version` | integer | ya |  | Versi posisi hukum yang dipakai saat keputusan dibuat. |
| `regulated_entity` | text | ya |  |  |
| `prohibited_actions` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `condition_text` | text | ya |  |  |
| `reporting_recipient` | text | ya |  |  |
| `materiality` | text | ya |  |  |
| `supporting_citation_ids` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `citation_unit` | text | ya |  |  |
| `deadline_type` | text | ya |  |  |
| `deadline_date` | date | ya |  |  |
| `response_window` | text | ya |  |  |
| `trigger_condition` | text | ya |  |  |
| `effective_date` | date | ya |  |  |
| `sunset_date` | date | ya |  |  |
| `obligation_character` | text | ya |  |  |
| `sanction_reference` | text | ya |  |  |
| `notes` | text | ya |  |  |
| `flags` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `ai_original_snapshot` | jsonb | ya |  |  |
| `last_editor_id` | uuid | ya | FK → `platform.app_user` |  |
| `superseded_by` | uuid | ya | FK → `compliance.obligation` |  |
| `retired_reason` | text | ya |  |  |

Aturan (CHECK):
- `ck_active_needs_owner`: `CHECK (((state <> ALL (ARRAY['ACTIVE'::text, 'PENDING_APPROVAL'::text])) OR (owner_id IS NOT NULL)))`
- `ck_effective_needs_owner`: `CHECK (((state <> 'PENDING_EFFECTIVE'::text) OR (owner_id IS NOT NULL)))`
- `ck_event_driven`: `CHECK (((deadline_type IS DISTINCT FROM 'RELATIVE_TO_EVENT'::text) OR (state = ANY (ARRAY['AI_DRAFT'::text, 'IN_VALIDATION'::text, 'PENDING_LEGAL'::text])) OR ((trigger_condition IS NOT NULL) AND (deadline_date IS NULL))))`
- `ck_obligation_character`: `CHECK (((obligation_character IS NULL) OR (obligation_character = ANY (ARRAY['PELAPORAN'::text, 'NOTIFIKASI'::text, 'TATA_KELOLA'::text, 'KONTROL_OPERASIONAL'::text, 'LARANGAN'::text, 'PENYIMPANAN_REKAMAN'::text, 'PENGUNGKAPAN'::text, 'PERIZINAN'::text]))))`
- `ck_obligation_deadline_type`: `CHECK (((deadline_type IS NULL) OR (deadline_type = ANY (ARRAY['ABSOLUTE_DATE'::text, 'RELATIVE_TO_EVENT'::text, 'PERIODIC'::text, 'NONE'::text]))))`
- `ck_obligation_frequency`: `CHECK (((frequency IS NULL) OR (frequency = ANY (ARRAY['ONE_OFF'::text, 'EVENT_DRIVEN'::text, 'DAILY'::text, 'MONTHLY'::text, 'QUARTERLY'::text, 'SEMI_ANNUAL'::text, 'ANNUAL'::text, 'CONTINUOUS'::text])))) NOT VALID`
- `ck_obligation_materiality`: `CHECK (((materiality IS NULL) OR (materiality = ANY (ARRAY['HIGH'::text, 'MEDIUM'::text, 'LOW'::text])))) NOT VALID`
- `ck_obligation_sod`: `CHECK (((approver_id IS NULL) OR (approver_id <> validator_id)))`
- `ck_obligation_state`: `CHECK ((state = ANY (ARRAY['AI_DRAFT'::text, 'IN_VALIDATION'::text, 'PENDING_LEGAL'::text, 'PENDING_APPROVAL'::text, 'VALIDATED'::text, 'PENDING_EFFECTIVE'::text, 'ACTIVE'::text, 'REVIEW_REQUIRED'::text, 'SUPERSEDED'::text, 'RETIRED'::text]))) NOT VALID`
- `ck_retire_needs_reason`: `CHECK (((state <> 'RETIRED'::text) OR (retired_reason IS NOT NULL))) NOT VALID`

## `compliance.obligation_control_map`

Pemetaan banyak-ke-banyak kewajiban ↔ kontrol (trigger memblokir draf AI).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `obligation_id` | uuid | tidak | PK |  |
| `control_id` | uuid | tidak | PK |  |
| `coverage` | text | tidak |  | Default: `'FULL'::text`. |
| `rationale` | text | ya |  |  |
| `gap_description` | text | ya |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'CONFIRMED'::text`. |
| `confirmed_by` | uuid | ya | FK → `platform.app_user` |  |
| `confirmed_at` | timestamp with time zone | ya |  | Default: `now()`. |

Aturan (CHECK):
- `ck_partial_gap`: `CHECK (((coverage <> 'PARTIAL'::text) OR (COALESCE(btrim(gap_description), ''::text) <> ''::text)))`
- `obligation_control_map_coverage_check`: `CHECK ((coverage = ANY (ARRAY['FULL'::text, 'PARTIAL'::text])))`
- `obligation_control_map_state_check`: `CHECK ((state = ANY (ARRAY['CONFIRMED'::text, 'REVIEW_REQUIRED'::text, 'RETIRED'::text])))`

Trigger:
- `trg_block_ai_draft` (INSERT)

## `compliance.obligation_occurrence`

Jadwal jatuh tempo per periode; tidak dibuat untuk kewajiban berbasis peristiwa.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `obligation_id` | uuid | tidak | FK → `compliance.obligation` |  |
| `due_date` | date | tidak |  |  |
| `period_label` | text | tidak |  |  |
| `status` | text | tidak |  | Default: `'UPCOMING'::text`. |
| `evidence_id` | uuid | ya | FK → `compliance.evidence` |  |
| `note` | text | ya |  |  |
| `flags` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `decided_by` | uuid | ya | FK → `platform.app_user` |  |
| `decided_at` | timestamp with time zone | ya |  |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `obligation_occurrence_status_check`: `CHECK ((status = ANY (ARRAY['UPCOMING'::text, 'DUE'::text, 'OVERDUE'::text, 'MET'::text, 'NOT_MET'::text])))`

## `compliance.obligation_risk_map`

Satu risiko untuk beberapa kewajiban (n-m).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `obligation_id` | uuid | tidak | PK |  |
| `risk_id` | uuid | tidak | PK |  |

Trigger:
- `trg_block_ai_draft_risk` (INSERT)

## `compliance.organisation_profile`

Profil organisasi sintetis berversi; dasar keputusan keberlakuan.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `organisation_name` | text | tidak |  |  |
| `entity_type` | text | tidak |  |  |
| `licenses` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `business_lines` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `version` | integer | tidak |  | Default: `1`. |
| `attributes` | jsonb | tidak |  | Default: `'{}'::jsonb`. |
| `is_default` | boolean | tidak |  | Default: `false`. |

## `compliance.organisation_profile_version`

Usulan dan versi profil organisasi beserta keputusan Manajer.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `profile_id` | uuid | tidak | FK → `compliance.organisation_profile` |  |
| `version` | integer | tidak |  |  |
| `snapshot` | jsonb | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PENDING_APPROVAL'::text`. |
| `justification` | text | ya |  |  |
| `changed_fields` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `proposed_by` | uuid | ya | FK → `platform.app_user` |  |
| `proposed_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `decided_by` | uuid | ya | FK → `platform.app_user` |  |
| `decided_at` | timestamp with time zone | ya |  |  |
| `decision_reason` | text | ya |  |  |

Aturan (CHECK):
- `ck_profile_sod`: `CHECK (((decided_by IS NULL) OR (proposed_by IS NULL) OR (decided_by <> proposed_by)))`
- `organisation_profile_version_state_check`: `CHECK ((state = ANY (ARRAY['PENDING_APPROVAL'::text, 'APPROVED'::text, 'REJECTED'::text])))`

## `compliance.ownership_history`

Riwayat pemilik kewajiban/kontrol: penetapan, konfirmasi, penolakan, dan persetujuan.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `object_type` | text | tidak |  |  |
| `object_id` | uuid | tidak |  |  |
| `owner_id` | uuid | tidak | FK → `platform.app_user` |  |
| `assigned_by` | uuid | ya | FK → `platform.app_user` |  |
| `effective_from` | timestamp with time zone | tidak |  | Default: `now()`. |
| `effective_to` | timestamp with time zone | ya |  |  |
| `acknowledged_at` | timestamp with time zone | ya |  |  |
| `declined_at` | timestamp with time zone | ya |  |  |
| `decline_reason` | text | ya |  |  |
| `approved_by` | uuid | ya | FK → `platform.app_user` |  |
| `approved_at` | timestamp with time zone | ya |  |  |
| `reassignment_reason` | text | ya |  |  |
| `escalated_at` | timestamp with time zone | ya |  |  |

Aturan (CHECK):
- `ck_ownership_approver`: `CHECK (((approved_by IS NULL) OR (approved_by <> assigned_by)))`
- `ownership_history_object_type_check`: `CHECK ((object_type = ANY (ARRAY['obligation'::text, 'control'::text])))`

## `compliance.remediation_action`

Tindakan remediasi dengan tenggat asli + riwayat perpanjangan.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `finding_id` | uuid | tidak | FK → `compliance.finding` |  |
| `description` | text | tidak |  |  |
| `due_date` | date | tidak |  |  |
| `owner_id` | uuid | ya | FK → `platform.app_user` |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'OPEN'::text`. |
| `expected_outcome` | text | ya |  |  |
| `original_due_date` | date | tidak |  |  |
| `extension_history` | jsonb | tidak |  | Riwayat perpanjangan tenggat (tanggal asli dipertahankan). Default: `'[]'::jsonb`. |
| `created_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `started_at` | timestamp with time zone | ya |  |  |
| `completed_at` | timestamp with time zone | ya |  |  |
| `completion_note` | text | ya |  |  |
| `cancelled_reason` | text | ya |  |  |

Aturan (CHECK):
- `ck_action_state`: `CHECK ((state = ANY (ARRAY['OPEN'::text, 'IN_PROGRESS'::text, 'DONE'::text, 'CANCELLED'::text])))`

## `compliance.risk`

Risiko ketidakpatuhan per kewajiban.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `obligation_id` | uuid | tidak | FK → `compliance.obligation` |  |
| `title` | text | tidak |  |  |
| `severity` | text | tidak |  | Default: `'MEDIUM'::text`. |
| `origin` | text | tidak |  | Default: `'HUMAN'::text`. |
| `description` | text | ya |  |  |
| `category` | text | ya |  |  |
| `likelihood` | text | ya |  |  |
| `impact` | text | ya |  | Daftar objek hilir yang ditandai saat perubahan material dikonfirmasi. |
| `residual_rating` | text | ya |  |  |
| `owner_id` | uuid | ya | FK → `platform.app_user` |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'ACTIVE'::text`. |
| `retired_reason` | text | ya |  |  |

Aturan (CHECK):
- `risk_category_check`: `CHECK (((category IS NULL) OR (category = ANY (ARRAY['REGULATORY'::text, 'OPERATIONAL'::text, 'TECHNOLOGY'::text, 'FINANCIAL_CRIME'::text, 'CONDUCT'::text, 'DATA_PRIVACY'::text, 'REPORTING'::text]))))`
- `risk_impact_check`: `CHECK (((impact IS NULL) OR (impact = ANY (ARRAY['LOW'::text, 'MEDIUM'::text, 'HIGH'::text]))))`
- `risk_likelihood_check`: `CHECK (((likelihood IS NULL) OR (likelihood = ANY (ARRAY['LOW'::text, 'MEDIUM'::text, 'HIGH'::text]))))`
- `risk_residual_rating_check`: `CHECK (((residual_rating IS NULL) OR (residual_rating = ANY (ARRAY['LOW'::text, 'MEDIUM'::text, 'HIGH'::text, 'CRITICAL'::text]))))`
- `risk_state_check`: `CHECK ((state = ANY (ARRAY['ACTIVE'::text, 'RETIRED'::text])))`

## `compliance.uncontrolled_gap`

Keputusan tertulis bahwa sebuah kewajiban belum punya kontrol, tertaut ke temuannya.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `obligation_id` | uuid | tidak | PK |  |
| `rationale` | text | tidak |  |  |
| `owner_id` | uuid | tidak | FK → `platform.app_user` |  |
| `target_date` | date | tidak |  |  |
| `finding_id` | uuid | ya | FK → `compliance.finding` |  |
| `recorded_by` | uuid | tidak | FK → `platform.app_user` |  |
| `recorded_at` | timestamp with time zone | tidak |  | Default: `now()`. |

## `corpus.change`

Perubahan per ketentuan + status reviu W5 (titik kendali #1) dan permukaan dampak.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `change_set_id` | uuid | tidak | FK → `corpus.change_set` |  |
| `provision_id` | uuid | tidak | FK → `corpus.provision` |  |
| `base_pv_id` | uuid | ya | FK → `corpus.provision_version` |  |
| `new_pv_id` | uuid | ya | FK → `corpus.provision_version` |  |
| `change_type` | text | tidak |  |  |
| `similarity` | numeric | ya |  |  |
| `is_material` | boolean | tidak |  | Default: `false`. |
| `diff_html` | text | ya |  |  |
| `review_state` | text | tidak |  | Default: `'DETECTED'::text`. |
| `semantic_type` | text | ya |  |  |
| `analyst_material` | boolean | ya |  |  |
| `review_reason` | text | ya |  |  |
| `legal_question` | text | ya |  | Pertanyaan hukum saat dieskalasi ke Peninjau Hukum. |
| `validated_by` | uuid | ya | FK → `platform.app_user` |  |
| `validated_at` | timestamp with time zone | ya |  |  |
| `confirmed_by` | uuid | ya | FK → `platform.app_user` |  |
| `confirmed_at` | timestamp with time zone | ya |  |  |
| `return_reason` | text | ya |  |  |
| `impact` | jsonb | tidak |  | Daftar objek hilir yang ditandai saat perubahan material dikonfirmasi. Default: `'{}'::jsonb`. |
| `legal_position_id` | uuid | ya | FK → `compliance.legal_position` | Posisi hukum yang dipakai (FK ke compliance.legal_position). |
| `legal_position_version` | integer | ya |  | Versi posisi hukum yang dipakai saat keputusan dibuat. |
| `ai_summary` | text | ya |  |  |
| `ai_impact` | text | ya |  |  |
| `ai_material` | boolean | ya |  |  |
| `instruction` | jsonb | ya |  |  |
| `claimed_by` | uuid | ya | FK → `platform.app_user` |  |
| `claimed_at` | timestamp with time zone | ya |  |  |

Aturan (CHECK):
- `ck_change_confirm_sod`: `CHECK (((confirmed_by IS NULL) OR (validated_by IS NULL) OR (confirmed_by <> validated_by)))`
- `ck_change_review_state`: `CHECK ((review_state = ANY (ARRAY['DETECTED'::text, 'IN_REVIEW'::text, 'VALIDATED'::text, 'REJECTED'::text, 'ESCALATED'::text, 'MATERIAL_CONFIRMED'::text])))`

## `corpus.change_set`

Perbandingan dua versi dokumen.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `base_version_id` | uuid | tidak | FK → `corpus.document_version` |  |
| `new_version_id` | uuid | tidak | FK → `corpus.document_version` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `created_by` | uuid | ya | FK → `platform.app_user` |  |
| `trigger_type` | text | tidak |  | Default: `'MANUAL'::text`. |
| `is_cross_document` | boolean | tidak |  | Default: `false`. |
| `flags` | jsonb | tidak |  | Default: `'[]'::jsonb`. |

## `corpus.curated_url`

URL resmi yang disetujui Manajer untuk diperiksa seminggu sekali.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `document_id` | uuid | tidak | FK → `corpus.document` |  |
| `url` | text | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PENDING_APPROVAL'::text`. |
| `proposed_by` | uuid | tidak | FK → `platform.app_user` |  |
| `proposed_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `approved_by` | uuid | ya | FK → `platform.app_user` |  |
| `approved_at` | timestamp with time zone | ya |  |  |
| `last_checked_at` | timestamp with time zone | ya |  |  |
| `last_result` | text | ya |  |  |
| `last_sha256` | text | ya |  |  |

Aturan (CHECK):
- `ck_curated_sod`: `CHECK (((approved_by IS NULL) OR (approved_by <> proposed_by)))`
- `curated_url_state_check`: `CHECK ((state = ANY (ARRAY['PENDING_APPROVAL'::text, 'ACTIVE'::text, 'REJECTED'::text, 'DISABLED'::text])))`

## `corpus.document`

Identitas peraturan (nomor kanonik unik) dan status keberlakuannya.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `source_id` | uuid | tidak | FK → `corpus.regulatory_source` |  |
| `canonical_number` | text | tidak |  |  |
| `instrument_type` | text | tidak |  |  |
| `issuer` | text | tidak |  |  |
| `title_id` | text | tidak |  |  |
| `status` | text | tidak |  | Default: `'DRAFT'::text`. |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `year` | integer | ya |  |  |
| `enacted_date` | date | ya |  |  |
| `promulgated_date` | date | ya |  |  |
| `gazette_ref` | text | ya |  |  |
| `status_basis` | text | ya |  |  |
| `status_justification` | text | ya |  |  |
| `transitional_note` | text | ya |  |  |
| `status_changed_by` | uuid | ya | FK → `platform.app_user` |  |
| `status_changed_at` | timestamp with time zone | ya |  |  |
| `is_synthetic` | boolean | tidak |  | Default: `false`. |
| `unverified_source` | boolean | tidak |  | Default: `false`. |

Aturan (CHECK):
- `ck_document_instrument`: `CHECK ((instrument_type = ANY (ARRAY['UU'::text, 'PERPPU'::text, 'PP'::text, 'PERPRES'::text, 'KEPPRES'::text, 'PMK'::text, 'PERMEN'::text, 'POJK'::text, 'SEOJK'::text, 'PADK'::text, 'PDK'::text, 'PBI'::text, 'PADG'::text, 'SEBI'::text, 'PO'::text, 'PPATK'::text, 'PERDA'::text, 'PUTUSAN'::text, 'OTHER'::text])))`
- `ck_document_status`: `CHECK ((status = ANY (ARRAY['DRAFT'::text, 'IN_FORCE'::text, 'NOT_YET_IN_FORCE'::text, 'AMENDED'::text, 'PARTIALLY_REVOKED'::text, 'REVOKED'::text, 'SUPERSEDED'::text, 'SUPERSEDED_WITH_TRANSITION'::text, 'UNKNOWN'::text])))`
- `ck_document_year`: `CHECK (((year IS NULL) OR ((year >= 1945) AND (year <= 2100))))`
- `ck_status_basis`: `CHECK (((status_basis IS NULL) OR (status_basis = ANY (ARRAY['RELATIONSHIP'::text, 'DATE'::text, 'MANUAL_OVERRIDE'::text]))))`
- `ck_transition_note`: `CHECK (((status <> 'SUPERSEDED_WITH_TRANSITION'::text) OR (COALESCE(TRIM(BOTH FROM transitional_note), ''::text) <> ''::text)))`

## `corpus.document_version`

Versi imutabel sebuah dokumen setelah PUBLISHED (trigger).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `document_id` | uuid | tidak | FK → `corpus.document` |  |
| `version_number` | integer | tidak |  |  |
| `sha256` | character varying | tidak |  | Checksum isi berkas/teks. |
| `origin_url` | text | tidak |  |  |
| `canonical_text_ref` | text | tidak |  |  |
| `effective_date` | date | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PARSING'::text`. |
| `is_partial` | boolean | tidak |  | Default: `false`. |
| `extraction_method` | text | tidak |  | Default: `'TEXT_LAYER'::text`. |
| `ocr_pages` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `file_name` | text | ya |  |  |
| `mime_type` | text | ya |  |  |
| `size_bytes` | bigint | ya |  |  |
| `uploaded_by` | uuid | ya | FK → `platform.app_user` |  |
| `retrieved_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `ck_dv_extraction_method`: `CHECK ((extraction_method = ANY (ARRAY['TEXT_LAYER'::text, 'OCR'::text, 'PLAIN_TEXT'::text])))`

Trigger:
- `trg_dv_frozen` (DELETE/UPDATE)
- `trg_dv_unconfirmed_ocr` (UPDATE)

## `corpus.provision`

Identitas ketentuan (Pasal) lintas versi.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `document_id` | uuid | tidak | FK → `corpus.document` |  |
| `provision_key` | text | tidak |  |  |
| `provision_type` | text | tidak |  |  |
| `number_label` | text | tidak |  |  |
| `hierarchical_path` | text | tidak |  |  |
| `namespace` | text | tidak |  | Default: `'SUBSTANTIVE'::text`. |

Aturan (CHECK):
- `provision_namespace_check`: `CHECK ((namespace = ANY (ARRAY['SUBSTANTIVE'::text, 'AMENDING'::text])))`

## `corpus.provision_version`

Teks ketentuan pada versi tertentu; target semua sitasi; imutabel bila versinya terbit.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `provision_id` | uuid | tidak | FK → `corpus.provision` |  |
| `document_version_id` | uuid | tidak | FK → `corpus.document_version` |  |
| `sequence` | integer | tidak |  |  |
| `text` | text | tidak |  |  |
| `segmentation_confidence` | numeric | tidak |  | Default: `0.85`. |
| `corrected_by_human` | boolean | tidak |  | Default: `false`. |
| `text_search` | tsvector | ya |  | Vektor pencarian full-text bahasa Indonesia (kolom terhitung). |
| `low_confidence_text` | boolean | tidak |  | Default: `false`. |

Trigger:
- `trg_pv_frozen` (DELETE/UPDATE)

## `corpus.regulatory_source`

Otoritas/portal asal dokumen (OJK, BI, JDIH).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `name` | text | tidak |  |  |
| `category` | text | tidak |  |  |
| `issuer_name` | text | tidak |  |  |
| `base_url` | text | tidak |  |  |
| `permitted_use_statement` | text | ya |  |  |
| `status` | text | tidak |  | Default: `'DRAFT'::text`. |
| `url_allow_list` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `citation_requirement_text` | text | ya |  |  |
| `created_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `submitted_by` | uuid | ya | FK → `platform.app_user` |  |
| `approved_by` | uuid | ya | FK → `platform.app_user` |  |
| `approved_at` | timestamp with time zone | ya |  |  |
| `return_reason` | text | ya |  |  |
| `consecutive_failures` | integer | tidak |  | Default: `0`. |

Aturan (CHECK):
- `ck_source_active_has_use`: `CHECK (((status <> 'ACTIVE'::text) OR (COALESCE(btrim(permitted_use_statement), ''::text) <> ''::text)))`
- `ck_source_approval_sod`: `CHECK (((approved_by IS NULL) OR (submitted_by IS NULL) OR (approved_by <> submitted_by)))`
- `ck_source_status`: `CHECK ((status = ANY (ARRAY['DRAFT'::text, 'PENDING_USE_REVIEW'::text, 'ACTIVE'::text, 'SUSPENDED'::text, 'RETIRED'::text])))`

## `corpus.relationship`

Silsilah antardokumen (mengubah/mencabut/merujuk) dengan sitasi penetap.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `source_document_id` | uuid | tidak | FK → `corpus.document` |  |
| `target_document_id` | uuid | tidak | FK → `corpus.document` |  |
| `relation_type` | text | tidak |  |  |
| `citing_provision_version_id` | uuid | ya | FK → `corpus.provision_version` |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PROPOSED'::text`. |
| `note` | text | ya |  |  |
| `proposed_by` | uuid | ya | FK → `platform.app_user` |  |
| `confirmed_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `legal_note` | text | ya |  | Catatan hukum Peninjau Hukum pada usulan relasi. |
| `legal_reviewer_id` | uuid | ya | FK → `platform.app_user` |  |
| `reject_reason` | text | ya |  | Alasan penolakan relasi oleh Manajer Kepatuhan. |
| `rejected_by` | uuid | ya | FK → `platform.app_user` |  |
| `affected_provisions` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `retract_reason` | text | ya |  |  |
| `retract_requested_by` | uuid | ya | FK → `platform.app_user` |  |
| `retracted_by` | uuid | ya | FK → `platform.app_user` |  |

Aturan (CHECK):
- `ck_partial_needs_scope`: `CHECK (((state <> 'CONFIRMED'::text) OR (relation_type <> 'PARTIALLY_REVOKES'::text) OR (jsonb_array_length(affected_provisions) > 0))) NOT VALID`
- `ck_relationship_not_self`: `CHECK ((source_document_id <> target_document_id))`
- `ck_relationship_state`: `CHECK ((state = ANY (ARRAY['PROPOSED'::text, 'REVISION_REQUESTED'::text, 'CONFIRMED'::text, 'REJECTED'::text, 'RETRACTION_REQUESTED'::text, 'RETRACTED'::text])))`
- `ck_relationship_type`: `CHECK ((relation_type = ANY (ARRAY['AMENDS'::text, 'REVOKES'::text, 'PARTIALLY_REVOKES'::text, 'SUPERSEDES'::text, 'REFERS_TO'::text, 'IMPLEMENTS'::text, 'REISSUE_OF'::text, 'CORRECTION_OF'::text])))`

## `corpus.taxonomy_label`

Label taksonomi terkendali (tema, populasi) — saran aturan dikonfirmasi manusia.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `document_id` | uuid | tidak | FK → `corpus.document` |  |
| `dimension` | text | tidak |  |  |
| `value` | text | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'SUGGESTED'::text`. |
| `source` | text | tidak |  | Default: `'RULE'::text`. |
| `reason` | text | ya |  |  |
| `decided_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `taxonomy_label_dimension_check`: `CHECK ((dimension = ANY (ARRAY['THEME'::text, 'POPULATION'::text, 'OBLIGATION_CHARACTER'::text, 'MATERIALITY'::text])))`
- `taxonomy_label_state_check`: `CHECK ((state = ANY (ARRAY['SUGGESTED'::text, 'CONFIRMED'::text, 'REMOVED'::text])))`

## `corpus.taxonomy_rule`

Aturan kata kunci → label taksonomi yang dikelola Administrator Sistem; dipakai untuk saran label.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `dimension` | text | tidak |  |  |
| `keyword` | text | tidak |  |  |
| `value` | text | tidak |  |  |
| `is_active` | boolean | tidak |  | Default: `true`. |
| `created_by` | uuid | ya | FK → `platform.app_user` |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `updated_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `taxonomy_rule_dimension_check`: `CHECK ((dimension = ANY (ARRAY['THEME'::text, 'POPULATION'::text])))`

## `corpus.version_withdrawal`

Permintaan tarik versi terbit (alasan wajib) dan keputusan Manajer; disetujui → versi WITHDRAWN.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `document_version_id` | uuid | tidak | FK → `corpus.document_version` |  |
| `reason` | text | tidak |  |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PENDING'::text`. |
| `requested_by` | uuid | tidak | FK → `platform.app_user` |  |
| `requested_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `decided_by` | uuid | ya | FK → `platform.app_user` |  |
| `decided_at` | timestamp with time zone | ya |  |  |
| `decision_reason` | text | ya |  |  |
| `impact` | jsonb | tidak |  | Daftar objek hilir yang ditandai saat perubahan material dikonfirmasi. Default: `'{}'::jsonb`. |

Aturan (CHECK):
- `ck_withdrawal_checker_differs`: `CHECK (((decided_by IS NULL) OR (decided_by <> requested_by)))`
- `version_withdrawal_state_check`: `CHECK ((state = ANY (ARRAY['PENDING'::text, 'APPROVED'::text, 'REJECTED'::text])))`

## `platform.agent_run`

Putaran asisten AI dan ringkasan hasil tiap tahap.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `trigger` | text | tidak |  |  |
| `status` | text | tidak |  |  |
| `started_by` | uuid | ya | FK → `platform.app_user` |  |
| `started_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `finished_at` | timestamp with time zone | ya |  |  |
| `result` | jsonb | tidak |  | Default: `'{}'::jsonb`. |

## `platform.ai_call_log`

Setiap panggilan AI: templat+versi, model, prompt, respons mentah, validasi skema, grounding.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `template_name` | text | tidak |  |  |
| `template_version` | text | tidak |  |  |
| `model_id` | text | tidak |  |  |
| `prompt_rendered` | text | tidak |  |  |
| `raw_response` | text | ya |  |  |
| `schema_valid` | boolean | tidak |  |  |
| `grounding_passed` | boolean | tidak |  |  |
| `confidence` | numeric | ya |  |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `user_id` | uuid | ya | FK → `platform.app_user` |  |
| `presented_state` | text | ya |  |  |

Trigger:
- `trg_ai_log_append_only` (UPDATE/DELETE)

## `platform.app_user`

Akun pengguna dan perannya (8 persona + tambahan sintetis); multi-peran di kolom roles. Password PBKDF2.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `username` | text | tidak |  |  |
| `email` | text | tidak |  |  |
| `hashed_password` | text | tidak |  |  |
| `role` | text | tidak |  |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `is_active` | boolean | tidak |  | Default: `true`. |
| `roles` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `failed_logins` | integer | tidak |  | Default: `0`. |
| `locked_until` | timestamp with time zone | ya |  |  |

## `platform.approval`

Keputusan maker-checker pada 6 titik kendali; append-only; snapshot status objek.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `object_type` | text | tidak |  |  |
| `object_id` | uuid | tidak |  |  |
| `control_point` | smallint | tidak |  |  |
| `maker_id` | uuid | tidak | FK → `platform.app_user` |  |
| `last_editor_id` | uuid | tidak | FK → `platform.app_user` |  |
| `checker_id` | uuid | tidak | FK → `platform.app_user` |  |
| `outcome` | text | tidak |  |  |
| `reason` | text | ya |  |  |
| `object_state_snapshot` | jsonb | tidak |  | Salinan status objek saat keputusan diambil. |
| `decided_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `ck_reject_reason`: `CHECK (((outcome <> 'REJECTED'::text) OR (COALESCE(btrim(reason), ''::text) <> ''::text))) NOT VALID`
- `ck_sod_editor`: `CHECK ((checker_id <> last_editor_id))`
- `ck_sod_maker`: `CHECK ((checker_id <> maker_id))`

Trigger:
- `trg_approval_append_only` (UPDATE/DELETE)

## `platform.audit_event`

Jejak audit append-only (trigger menolak UPDATE/DELETE). Setiap transisi status.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | bigint | tidak | PK |  |
| `actor_type` | text | tidak |  |  |
| `actor_id` | uuid | ya | FK → `platform.app_user` |  |
| `action` | text | tidak |  |  |
| `object_type` | text | tidak |  |  |
| `object_id` | uuid | ya |  |  |
| `before_state` | jsonb | ya |  |  |
| `after_state` | jsonb | ya |  |  |
| `correlation_id` | uuid | tidak |  | ID korelasi permintaan (X-Correlation-Id). |
| `occurred_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `reason` | text | ya |  |  |
| `object_version` | integer | ya |  |  |
| `ip` | inet | ya |  |  |
| `session_id` | uuid | ya |  |  |
| `user_agent` | text | ya |  |  |
| `triggering_event_id` | uuid | ya |  |  |

Aturan (CHECK):
- `ck_system_needs_trigger`: `CHECK (((actor_type <> 'SYSTEM'::text) OR (triggering_event_id IS NOT NULL))) NOT VALID`

Trigger:
- `trg_audit_append_only` (DELETE/UPDATE)

## `platform.config`

Parameter runtime teraudit (FR-GOV-007) dengan batas min/maks.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `key` | text | tidak | PK |  |
| `value` | numeric | tidak |  |  |
| `default_value` | numeric | tidak |  |  |
| `min_value` | numeric | tidak |  |  |
| `max_value` | numeric | tidak |  |  |
| `description` | text | tidak |  |  |
| `updated_by` | uuid | ya | FK → `platform.app_user` |  |
| `updated_at` | timestamp with time zone | tidak |  | Default: `now()`. |

Aturan (CHECK):
- `ck_config_bounds`: `CHECK (((value >= min_value) AND (value <= max_value)))`

## `platform.copilot_promotion`

Tautan permanen dari jawaban copilot ke draf yang dibuat darinya.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `interaction_id` | uuid | tidak | FK → `platform.ai_call_log` |  |
| `target_type` | text | tidak |  |  |
| `target_id` | uuid | tidak |  |  |
| `missing_fields` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `promoted_by` | uuid | tidak | FK → `platform.app_user` |  |
| `promoted_at` | timestamp with time zone | tidak |  | Default: `now()`. |

## `platform.copilot_review`

Permintaan tinjauan manusia atas jawaban copilot berkeyakinan rendah (FR-COP-005).

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `interaction_id` | uuid | tidak | FK → `platform.ai_call_log` |  |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'PENDING'::text`. |
| `requested_by` | uuid | tidak | FK → `platform.app_user` |  |
| `requested_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `request_note` | text | ya |  |  |
| `reviewer_id` | uuid | ya | FK → `platform.app_user` |  |
| `verdict` | text | ya |  |  |
| `corrected_text` | text | ya |  |  |
| `reviewed_at` | timestamp with time zone | ya |  |  |

Aturan (CHECK):
- `ck_copilot_corrected_text`: `CHECK (((verdict IS DISTINCT FROM 'CORRECTED'::text) OR (COALESCE(btrim(corrected_text), ''::text) <> ''::text)))`
- `ck_copilot_review_sod`: `CHECK (((reviewer_id IS NULL) OR (reviewer_id <> requested_by)))`
- `copilot_review_state_check`: `CHECK ((state = ANY (ARRAY['PENDING'::text, 'COMPLETED'::text])))`
- `copilot_review_verdict_check`: `CHECK ((verdict = ANY (ARRAY['CONFIRMED'::text, 'CORRECTED'::text, 'REJECTED'::text])))`

## `platform.notification`

Notifikasi dalam aplikasi per pengguna.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `user_id` | uuid | tidak | FK → `platform.app_user` |  |
| `kind` | text | tidak |  |  |
| `title` | text | tidak |  |  |
| `body` | text | ya |  |  |
| `link` | text | ya |  |  |
| `object_type` | text | ya |  |  |
| `object_id` | uuid | ya |  |  |
| `dedupe_key` | text | ya |  |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `read_at` | timestamp with time zone | ya |  |  |

## `platform.outbox`

Event domain (transactional outbox) untuk pemrosesan asinkron oleh worker.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `event_type` | text | tidak |  |  |
| `payload` | jsonb | tidak |  | Isi laporan yang dibekukan saat terbit (DRR-07). |
| `correlation_id` | uuid | tidak |  | ID korelasi permintaan (X-Correlation-Id). |
| `occurred_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `delivered_at` | timestamp with time zone | ya |  |  |
| `attempts` | integer | tidak |  | Default: `0`. |
| `actor` | jsonb | ya |  |  |

## `platform.sod_block`

Persetujuan tanpa penyetuju yang sah dan pengalihannya oleh Administrator.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `object_type` | text | tidak |  |  |
| `object_id` | uuid | tidak |  |  |
| `capability` | text | tidak |  |  |
| `maker_ids` | jsonb | tidak |  | Default: `'[]'::jsonb`. |
| `state` | text | tidak |  | Status siklus hidup (kosakata tertutup, lihat CHECK). Default: `'BLOCKED_SOD'::text`. |
| `assigned_checker_id` | uuid | ya | FK → `platform.app_user` |  |
| `resolved_by` | uuid | ya | FK → `platform.app_user` |  |
| `justification` | text | ya |  |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `resolved_at` | timestamp with time zone | ya |  |  |

Aturan (CHECK):
- `sod_block_state_check`: `CHECK ((state = ANY (ARRAY['BLOCKED_SOD'::text, 'REASSIGNED'::text, 'RESOLVED'::text])))`

## `platform.user_session`

Sesi login: token penyegar (hash), rotasi, dan pencabutan.

| Kolom | Tipe | Null | Kunci | Keterangan |
|---|---|---|---|---|
| `id` | uuid | tidak | PK |  |
| `user_id` | uuid | tidak | FK → `platform.app_user` |  |
| `refresh_hash` | text | tidak |  |  |
| `created_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `last_used_at` | timestamp with time zone | tidak |  | Default: `now()`. |
| `expires_at` | timestamp with time zone | tidak |  |  |
| `revoked_at` | timestamp with time zone | ya |  |  |
| `revoke_reason` | text | ya |  |  |
| `ip` | inet | ya |  |  |
| `user_agent` | text | ya |  |  |
