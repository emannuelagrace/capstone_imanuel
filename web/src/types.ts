export type Role = "REGULATORY_ANALYST" | "COMPLIANCE_OFFICER" | "BUSINESS_CONTROL_OWNER" | "LEGAL_REVIEWER"
  | "COMPLIANCE_MANAGER" | "INTERNAL_AUDITOR" | "EXECUTIVE" | "SYSTEM_ADMINISTRATOR";
export type Me = { username: string; role: Role; roles?: Role[]; user_id: string };
export type User = { id: string; username: string; role: Role; roles?: Role[] };
export type Citation = { provision_version_id: string; canonical_number: string; number_label: string };
export type Doc = { id: string; canonical_number: string; title_id: string; status: string; instrument_type: string; issuer?: string;
    year?: number | null; enacted_date?: string | null; promulgated_date?: string | null; gazette_ref?: string | null;
  labels?: { dimension: string; value: string; state: string }[];
  created_at?: string;
  is_synthetic?: boolean; unverified_source?: boolean;  // teks buatan demo · RKR-06 sumber belum terverifikasi
  // sumber asal dokumen (registri sumber, FR-RKM-001)
  source?: { id: string; name: string; status: string } | null;
  // extraction_method: "TEXT_LAYER" | "OCR" | "PLAIN_TEXT" (cara teks versi ini diperoleh)
  // provenans versi: URL asal, nama & ukuran berkas, has_file = berkas asli tersimpan (bisa dibuka)
  versions: { id: string; version_number: number; state: string; effective_date: string; extraction_method?: string;
    origin_url?: string | null; file_name?: string | null; size_bytes?: number | null; has_file?: boolean;
    // BR-RKM-002-1 tanggal pengambilan; permintaan tarik versi yang menunggu Manajer (FRD PUBLISHED → WITHDRAWN)
    retrieved_at?: string | null; withdrawal?: Withdrawal | null }[];
  // FR-RKM-008 (a): nomor tidak sesuai pola jenis instrumen → ditandai, tidak ditolak
  number_anomaly?: boolean;
  // FR-RKM-010: dasar status dokumen (RELATIONSHIP | DATE | MANUAL_OVERRIDE) & catatan transisi
  status_basis?: string | null;
  status_justification?: string | null;
  transitional_note?: string | null;
  status_changed_at?: string | null };
export type Withdrawal = { id: string; version_id: string; state: string; reason: string; requested_by_id: string;
  requested_by?: string | null; requested_at?: string | null; decision_reason?: string | null };
// satu sumber regulasi pada registri (GET /corpus/sources)
  export type Source = { id: string; name: string; category: string; issuer_name: string; base_url: string; url_allow_list: string[];
  status: string; permitted_use_statement?: string | null; citation_requirement_text?: string | null; created_by?: string | null;
  submitted_by?: string | null; approved_by?: string | null; approved_at?: string | null; return_reason?: string | null; documents: number };
// satu interaksi copilot (log FR-COP-004) beserta tinjauannya (FR-COP-005)
export type CopilotReview = { id: string; state: "PENDING" | "COMPLETED"; requested_by?: string | null; requested_at?: string | null;
  request_note?: string | null; reviewer?: string | null; verdict?: "CONFIRMED" | "CORRECTED" | "REJECTED" | null;
  corrected_text?: string | null; reviewed_at?: string | null };
export type Interaction = { id: string; question: string; user?: string | null; state?: string; confidence: number; low_confidence: boolean;
  retrieved: any[]; template: string; model_id?: string | null; created_at?: string; review?: CopilotReview | null };
export type Obligation = { id: string; state: string; summary: string; deadline: string | null; derived_from_ai: boolean;
  confidence?: number | null; owner_id?: string | null; owner?: string | null; validator?: string | null; approver?: string | null;
  frequency?: string | null; original_text?: string; created_at?: string; citation: Citation;
  supporting_phrases?: string[]; model_id?: string | null; low_confidence?: boolean; reopen_reason?: string | null;
  legal_question?: string | null; legal_answer?: string | null; legal_reviewer?: string | null; legal_position_version?: number | null;
  regulated_entity?: string | null; prohibited_actions?: string[]; condition_text?: string | null; deadline_type?: string | null;
  deadline_date?: string | null; response_window?: string | null; trigger_condition?: string | null; reporting_recipient?: string | null;
  required_evidence?: string | null; materiality?: string | null; obligation_character?: string | null; effective_date?: string | null;
  sunset_date?: string | null; sanction_reference?: string | null; notes?: string | null; flags?: string[]; missing_fields?: string[];
  required_actions?: string[]; ai?: { template: string; model_id: string; schema_valid: boolean; grounding_passed: boolean; confidence: number | null } | null };
export type Risk = { id: string; obligation_id: string; title: string; severity: string; obligation_summary?: string;
  description?: string | null; category?: string | null; likelihood?: string | null; impact?: string | null; residual_rating?: string | null;
  owner_id?: string | null; owner?: string | null; state?: string; retired_reason?: string | null };
export type Mapping = { obligation_id: string; coverage: "FULL" | "PARTIAL"; rationale?: string | null; gap_description?: string | null; state: string };
export type Control = { id: string; risk_id?: string | null; risk_title?: string | null; title: string; owner_id?: string | null;
  owner?: string | null; obligation_id?: string | null; obligation_ids: string[]; evidence_count: number; evidence_accepted: number;
  description?: string | null; control_type?: string | null; automation_level?: string | null; frequency?: string | null;
  responsible_function?: string | null; expected_evidence_type?: string | null; procedure_reference?: string | null;
  lifecycle_state?: string; retired_reason?: string | null; mappings?: Mapping[];
  evidence_pending: number; source_changed?: boolean; latest_assessment?: string | null; latest_assessment_state?: string | null; latest_assessment_id?: string | null };
export type Evidence = { id: string; filename: string; description?: string | null; sha256: string; size_bytes?: number | null; ai_review?: import("./AiReview").AiReviewData | null;
  evidence_type?: string | null; period_start?: string | null; period_end?: string | null; source_system?: string | null; valid_until?: string | null;
  state: string; uploaded_by?: string; uploaded_at?: string; reviewed_by?: string | null; review_rationale?: string |  null };
export type Assessment = { period_start?: string; period_end?: string; scope?: string; risk_rating?: string; next_review_date?: string; id: string; control_id: string; control?: string | null; state: string; result: string;
  design_result: string; operating_result: string; design_rationale: string; operating_rationale: string;
  assessed_by?: string; assessed_by_id?: string; assessed_at?: string; submitted_by?: string | null; signed_off_by?: string | null;
  signed_off_at?: string | null; return_reason?: string | null };
export type Action = { id: string; description: string; expected_outcome?: string | null; owner_id?: string | null; owner?: string | null;
  state: string; due_date: string; original_due_date: string; extension_history: { from: string; to: string; reason: string; at: string }[];
  overdue: boolean; completed_at?: string | null; completion_note?: string | null; cancelled_reason?: string | null; evidence: Evidence[] };
export type Finding = { id: string; title: string; description: string; kind: string; source_type: string; severity: string; state: string;
  owner_id?: string | null; owner?: string | null; raised_by?: string | null; raised_by_id?: string | null; created_at: string; age_days: number;
  target_closure_date?: string | null; overdue: boolean; overdue_actions: number;
  obligation?: { id: string; summary: string; state: string; citation: Citation } | null; control?: { id: string; title: string } | null;
  assessment_id?: string | null; closure: { submitted_by?: string | null; submitted_at?: string | null; closed_by?: string | null; closed_at?: string | null; rationale?: string | null };
  risk_acceptance?: { rationale: string; accepted_by?: string | null; review_date?: string | null } | null; reopened_count: number;
  root_cause?: string | null; recommendation?: string | null; priority?: string | null;
  actions: Action[]; action_count?: number; approvals?: any[]; timeline?: any[] };
  export type Facet = { value: string | number; count: number };
export type Facets = { instrument_type: Facet[]; status: Facet[]; issuer: Facet[]; year: Facet[];
  label: { dimension: string; value: string; count: number }[] };
export type CatalogItem = { id: string; canonical_number: string; number_display: string; title_id: string; instrument_type: string;
  issuer: string; status: string; year: number | null; enacted_date: string | null; promulgated_date: string | null;
  gazette_ref: string | null; labels: { dimension: string; value: string; state: string }[];
  version_count: number; published_count: number; latest_effective_date: string | null };
export type CatalogPage = { total: number; limit: number; offset: number; items: CatalogItem[] };
export type Relation = { id: string; relation_type: string; direction: "out" | "in"; label: string; state: string; note: string | null;
  other: { id: string; canonical_number: string; title_id: string; status: string } };
export type DocDetail = Omit<CatalogItem, "version_count" | "published_count" | "latest_effective_date"> & {
  source: { id: string; name: string; status: string } | null;
  versions: { id: string; version_number: number; state: string; effective_date: string; extraction_method?: string; provision_count: number;
    origin_url: string | null; file_name: string | null; size_bytes: number | null; has_file: boolean }[];
  relations: Relation[]; cited_by: Relation[] };
export type AsOf = { as_of: string; version: { id: string; version_number: number; effective_date: string } | null;
  later_version: string | null; earliest_effective_date: string | null;
  provisions: { provision_version_id: string; number_label: string; path: string; text: string }[] };