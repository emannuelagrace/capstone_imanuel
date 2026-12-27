# ERD RCIP

_Dibangkitkan otomatis dari foreign key database (`python -m seed.data_dictionary`)._

Rantai inti: sumber → dokumen → versi → ketentuan → perubahan → keberlakuan → kewajiban → risiko/kontrol → asesmen → bukti → temuan → remediasi → persetujuan → laporan → audit.

```mermaid
erDiagram
    compliance__applicability_criterion {
        uuid id PK
        uuid document_id FK
        text name
        text field
        text operator
        jsonb values
        text outcome
        integer priority
        boolean is_active
        uuid citation_provision_version_id FK
        uuid created_by FK
        timestamp_with_time_zone created_at
    }
    compliance__applicability_decision {
        uuid id PK
        uuid target_version_id FK
        uuid profile_id FK
        text decision_value
        text reason_text
        jsonb relied_upon_attributes
        uuid maker_id FK
        uuid approver_id FK
        timestamp_with_time_zone created_at
        text state
        jsonb cited_provision_version_ids
        jsonb scope_provision_version_ids
    }
    compliance__assessment {
        uuid id PK
        uuid control_id FK
        text result
        text notes
        uuid assessed_by FK
        timestamp_with_time_zone assessed_at
        text design_result
        text operating_result
        text design_rationale
        text operating_rationale
        text state
        uuid submitted_by FK
    }
    compliance__assessment_campaign {
        uuid id PK
        text name
        date period_start
        date period_end
        text assessment_type
        jsonb scope_definition
        jsonb resolved_control_ids
        jsonb basis_versions
        jsonb scope_changes
        text state
        integer cycle
        uuid reopened_from FK
    }
    compliance__compliance_report {
        uuid id PK
        text title
        jsonb payload
        text state
        uuid created_by FK
        timestamp_with_time_zone created_at
        uuid generated_by FK
        timestamp_with_time_zone submitted_at
        uuid issued_by FK
        timestamp_with_time_zone issued_at
        text return_reason
        text withdrawn_reason
    }
    compliance__control {
        uuid id PK
        uuid risk_id FK
        text title
        uuid owner_id FK
        boolean source_changed
        text origin
        text review_state
        uuid reviewed_by FK
        text description
        text control_type
        text automation_level
        text frequency
    }
    compliance__control_evidence_map {
        uuid control_id PK
        uuid evidence_id PK
    }
    compliance__control_self_assessment {
        uuid id PK
        uuid control_id FK
        text design_answer
        text operating_answer
        text comment
        uuid submitted_by FK
        timestamp_with_time_zone submitted_at
    }
    compliance__evidence {
        uuid id PK
        uuid control_id FK
        text filename
        text object_key
        character_varying sha256
        uuid uploaded_by FK
        timestamp_with_time_zone uploaded_at
        uuid remediation_action_id FK
        text description
        bigint size_bytes
        text state
        uuid reviewed_by FK
    }
    compliance__evidence_request {
        uuid id PK
        uuid control_id FK
        uuid campaign_id FK
        uuid occurrence_id FK
        text description
        text expected_type
        date period_start
        date period_end
        uuid owner_id FK
        date due_date
        text state
        text override_reason
    }
    compliance__finding {
        uuid id PK
        uuid obligation_id FK
        text kind
        text description
        text state
        timestamp_with_time_zone created_at
        text title
        text severity
        text source_type
        uuid control_id FK
        uuid assessment_id FK
        uuid owner_id FK
    }
    compliance__legal_position {
        uuid id PK
        text subject_type
        uuid subject_id
        integer version
        text question
        text position_text
        uuid reviewer_id FK
        timestamp_with_time_zone created_at
    }
    compliance__legal_position_citation {
        uuid legal_position_id PK
        uuid provision_version_id PK
    }
    compliance__obligation {
        uuid id PK
        uuid applicability_decision_id FK
        uuid primary_citation_id FK
        text original_text
        text plain_language_summary
        jsonb required_actions
        text frequency
        text deadline_expression
        text required_evidence
        numeric confidence
        boolean derived_from_ai
        uuid owner_id FK
    }
    compliance__obligation_control_map {
        uuid obligation_id PK
        uuid control_id PK
        text coverage
        text rationale
        text gap_description
        text state
        uuid confirmed_by FK
        timestamp_with_time_zone confirmed_at
    }
    compliance__obligation_occurrence {
        uuid id PK
        uuid obligation_id FK
        date due_date
        text period_label
        text status
        uuid evidence_id FK
        text note
        jsonb flags
        uuid decided_by FK
        timestamp_with_time_zone decided_at
        timestamp_with_time_zone created_at
    }
    compliance__obligation_risk_map {
        uuid obligation_id PK
        uuid risk_id PK
    }
    compliance__organisation_profile {
        uuid id PK
        text organisation_name
        text entity_type
        jsonb licenses
        jsonb business_lines
        integer version
        jsonb attributes
        boolean is_default
    }
    compliance__organisation_profile_version {
        uuid id PK
        uuid profile_id FK
        integer version
        jsonb snapshot
        text state
        text justification
        jsonb changed_fields
        uuid proposed_by FK
        timestamp_with_time_zone proposed_at
        uuid decided_by FK
        timestamp_with_time_zone decided_at
        text decision_reason
    }
    compliance__ownership_history {
        uuid id PK
        text object_type
        uuid object_id
        uuid owner_id FK
        uuid assigned_by FK
        timestamp_with_time_zone effective_from
        timestamp_with_time_zone effective_to
        timestamp_with_time_zone acknowledged_at
        timestamp_with_time_zone declined_at
        text decline_reason
        uuid approved_by FK
        timestamp_with_time_zone approved_at
    }
    compliance__remediation_action {
        uuid id PK
        uuid finding_id FK
        text description
        date due_date
        uuid owner_id FK
        text state
        text expected_outcome
        date original_due_date
        jsonb extension_history
        uuid created_by FK
        timestamp_with_time_zone created_at
        timestamp_with_time_zone started_at
    }
    compliance__risk {
        uuid id PK
        uuid obligation_id FK
        text title
        text severity
        text origin
        text description
        text category
        text likelihood
        text impact
        text residual_rating
        uuid owner_id FK
        text state
    }
    compliance__uncontrolled_gap {
        uuid obligation_id PK
        text rationale
        uuid owner_id FK
        date target_date
        uuid finding_id FK
        uuid recorded_by FK
        timestamp_with_time_zone recorded_at
    }
    corpus__change {
        uuid id PK
        uuid change_set_id FK
        uuid provision_id FK
        uuid base_pv_id FK
        uuid new_pv_id FK
        text change_type
        numeric similarity
        boolean is_material
        text diff_html
        text review_state
        text semantic_type
        boolean analyst_material
    }
    corpus__change_set {
        uuid id PK
        uuid base_version_id FK
        uuid new_version_id FK
        timestamp_with_time_zone created_at
        uuid created_by FK
        text trigger_type
        boolean is_cross_document
        jsonb flags
    }
    corpus__curated_url {
        uuid id PK
        uuid document_id FK
        text url
        text state
        uuid proposed_by FK
        timestamp_with_time_zone proposed_at
        uuid approved_by FK
        timestamp_with_time_zone approved_at
        timestamp_with_time_zone last_checked_at
        text last_result
        text last_sha256
    }
    corpus__document {
        uuid id PK
        uuid source_id FK
        text canonical_number
        text instrument_type
        text issuer
        text title_id
        text status
        timestamp_with_time_zone created_at
        integer year
        date enacted_date
        date promulgated_date
        text gazette_ref
    }
    corpus__document_version {
        uuid id PK
        uuid document_id FK
        integer version_number
        character_varying sha256
        text origin_url
        text canonical_text_ref
        date effective_date
        text state
        boolean is_partial
        text extraction_method
        jsonb ocr_pages
        text file_name
    }
    corpus__provision {
        uuid id PK
        uuid document_id FK
        text provision_key
        text provision_type
        text number_label
        text hierarchical_path
        text namespace
    }
    corpus__provision_version {
        uuid id PK
        uuid provision_id FK
        uuid document_version_id FK
        integer sequence
        text text
        numeric segmentation_confidence
        boolean corrected_by_human
        tsvector text_search
        boolean low_confidence_text
    }
    corpus__regulatory_source {
        uuid id PK
        text name
        text category
        text issuer_name
        text base_url
        text permitted_use_statement
        text status
        jsonb url_allow_list
        text citation_requirement_text
        uuid created_by FK
        timestamp_with_time_zone created_at
        uuid submitted_by FK
    }
    corpus__relationship {
        uuid id PK
        uuid source_document_id FK
        uuid target_document_id FK
        text relation_type
        uuid citing_provision_version_id FK
        text state
        text note
        uuid proposed_by FK
        uuid confirmed_by FK
        timestamp_with_time_zone created_at
        text legal_note
        uuid legal_reviewer_id FK
    }
    corpus__taxonomy_label {
        uuid id PK
        uuid document_id FK
        text dimension
        text value
        text state
        text source
        text reason
        uuid decided_by FK
        timestamp_with_time_zone created_at
    }
    corpus__taxonomy_rule {
        uuid id PK
        text dimension
        text keyword
        text value
        boolean is_active
        uuid created_by FK
        timestamp_with_time_zone created_at
        timestamp_with_time_zone updated_at
    }
    corpus__version_withdrawal {
        uuid id PK
        uuid document_version_id FK
        text reason
        text state
        uuid requested_by FK
        timestamp_with_time_zone requested_at
        uuid decided_by FK
        timestamp_with_time_zone decided_at
        text decision_reason
        jsonb impact
    }
    platform__agent_run {
        uuid id PK
        text trigger
        text status
        uuid started_by FK
        timestamp_with_time_zone started_at
        timestamp_with_time_zone finished_at
        jsonb result
    }
    platform__ai_call_log {
        uuid id PK
        text template_name
        text template_version
        text model_id
        text prompt_rendered
        text raw_response
        boolean schema_valid
        boolean grounding_passed
        numeric confidence
        timestamp_with_time_zone created_at
        uuid user_id FK
        text presented_state
    }
    platform__app_user {
        uuid id PK
        text username
        text email
        text hashed_password
        text role
        timestamp_with_time_zone created_at
        boolean is_active
        jsonb roles
        integer failed_logins
        timestamp_with_time_zone locked_until
    }
    platform__approval {
        uuid id PK
        text object_type
        uuid object_id
        smallint control_point
        uuid maker_id FK
        uuid last_editor_id FK
        uuid checker_id FK
        text outcome
        text reason
        jsonb object_state_snapshot
        timestamp_with_time_zone decided_at
    }
    platform__audit_event {
        bigint id PK
        text actor_type
        uuid actor_id FK
        text action
        text object_type
        uuid object_id
        jsonb before_state
        jsonb after_state
        uuid correlation_id
        timestamp_with_time_zone occurred_at
        text reason
        integer object_version
    }
    platform__config {
        text key PK
        numeric value
        numeric default_value
        numeric min_value
        numeric max_value
        text description
        uuid updated_by FK
        timestamp_with_time_zone updated_at
    }
    platform__copilot_promotion {
        uuid id PK
        uuid interaction_id FK
        text target_type
        uuid target_id
        jsonb missing_fields
        uuid promoted_by FK
        timestamp_with_time_zone promoted_at
    }
    platform__copilot_review {
        uuid id PK
        uuid interaction_id FK
        text state
        uuid requested_by FK
        timestamp_with_time_zone requested_at
        text request_note
        uuid reviewer_id FK
        text verdict
        text corrected_text
        timestamp_with_time_zone reviewed_at
    }
    platform__notification {
        uuid id PK
        uuid user_id FK
        text kind
        text title
        text body
        text link
        text object_type
        uuid object_id
        text dedupe_key
        timestamp_with_time_zone created_at
        timestamp_with_time_zone read_at
    }
    platform__outbox {
        uuid id PK
        text event_type
        jsonb payload
        uuid correlation_id
        timestamp_with_time_zone occurred_at
        timestamp_with_time_zone delivered_at
        integer attempts
        jsonb actor
    }
    platform__sod_block {
        uuid id PK
        text object_type
        uuid object_id
        text capability
        jsonb maker_ids
        text state
        uuid assigned_checker_id FK
        uuid resolved_by FK
        text justification
        timestamp_with_time_zone created_at
        timestamp_with_time_zone resolved_at
    }
    platform__user_session {
        uuid id PK
        uuid user_id FK
        text refresh_hash
        timestamp_with_time_zone created_at
        timestamp_with_time_zone last_used_at
        timestamp_with_time_zone expires_at
        timestamp_with_time_zone revoked_at
        text revoke_reason
        inet ip
        text user_agent
    }
    corpus__provision_version ||--o{ compliance__applicability_criterion : "citation_provision_version_id"
    corpus__document ||--o{ compliance__applicability_criterion : "document_id"
    compliance__legal_position ||--o{ compliance__applicability_decision : "legal_position_id"
    compliance__organisation_profile ||--o{ compliance__applicability_decision : "profile_id"
    compliance__applicability_decision ||--o{ compliance__applicability_decision : "superseded_by"
    corpus__document_version ||--o{ compliance__applicability_decision : "target_version_id"
    compliance__assessment_campaign ||--o{ compliance__assessment : "campaign_id"
    compliance__control ||--o{ compliance__assessment : "control_id"
    compliance__assessment_campaign ||--o{ compliance__assessment_campaign : "reopened_from"
    compliance__compliance_report ||--o{ compliance__compliance_report : "superseded_by"
    compliance__risk ||--o{ compliance__control : "risk_id"
    compliance__control ||--o{ compliance__control_evidence_map : "control_id"
    compliance__evidence ||--o{ compliance__control_evidence_map : "evidence_id"
    compliance__control ||--o{ compliance__control_self_assessment : "control_id"
    compliance__control ||--o{ compliance__evidence : "control_id"
    compliance__remediation_action ||--o{ compliance__evidence : "remediation_action_id"
    compliance__evidence_request ||--o{ compliance__evidence : "request_id"
    compliance__evidence ||--o{ compliance__evidence : "supersedes_id"
    compliance__assessment_campaign ||--o{ compliance__evidence_request : "campaign_id"
    compliance__control ||--o{ compliance__evidence_request : "control_id"
    compliance__finding ||--o{ compliance__evidence_request : "finding_id"
    compliance__obligation_occurrence ||--o{ compliance__evidence_request : "occurrence_id"
    compliance__assessment ||--o{ compliance__finding : "assessment_id"
    compliance__control ||--o{ compliance__finding : "control_id"
    compliance__obligation ||--o{ compliance__finding : "obligation_id"
    compliance__legal_position ||--o{ compliance__legal_position_citation : "legal_position_id"
    corpus__provision_version ||--o{ compliance__legal_position_citation : "provision_version_id"
    platform__ai_call_log ||--o{ compliance__obligation : "ai_call_id"
    compliance__applicability_decision ||--o{ compliance__obligation : "applicability_decision_id"
    compliance__legal_position ||--o{ compliance__obligation : "legal_position_id"
    corpus__provision_version ||--o{ compliance__obligation : "primary_citation_id"
    compliance__obligation ||--o{ compliance__obligation : "superseded_by"
    compliance__control ||--o{ compliance__obligation_control_map : "control_id"
    compliance__obligation ||--o{ compliance__obligation_control_map : "obligation_id"
    compliance__evidence ||--o{ compliance__obligation_occurrence : "evidence_id"
    compliance__obligation ||--o{ compliance__obligation_occurrence : "obligation_id"
    compliance__obligation ||--o{ compliance__obligation_risk_map : "obligation_id"
    compliance__risk ||--o{ compliance__obligation_risk_map : "risk_id"
    compliance__organisation_profile ||--o{ compliance__organisation_profile_version : "profile_id"
    compliance__finding ||--o{ compliance__remediation_action : "finding_id"
    compliance__obligation ||--o{ compliance__risk : "obligation_id"
    compliance__finding ||--o{ compliance__uncontrolled_gap : "finding_id"
    compliance__obligation ||--o{ compliance__uncontrolled_gap : "obligation_id"
    corpus__provision_version ||--o{ corpus__change : "base_pv_id"
    corpus__change_set ||--o{ corpus__change : "change_set_id"
    compliance__legal_position ||--o{ corpus__change : "legal_position_id"
    corpus__provision_version ||--o{ corpus__change : "new_pv_id"
    corpus__provision ||--o{ corpus__change : "provision_id"
    corpus__document_version ||--o{ corpus__change_set : "base_version_id"
    corpus__document_version ||--o{ corpus__change_set : "new_version_id"
    corpus__document ||--o{ corpus__curated_url : "document_id"
    corpus__regulatory_source ||--o{ corpus__document : "source_id"
    corpus__document ||--o{ corpus__document_version : "document_id"
    corpus__document ||--o{ corpus__provision : "document_id"
    corpus__document_version ||--o{ corpus__provision_version : "document_version_id"
    corpus__provision ||--o{ corpus__provision_version : "provision_id"
    corpus__provision_version ||--o{ corpus__relationship : "citing_provision_version_id"
    corpus__document ||--o{ corpus__relationship : "source_document_id"
    corpus__document ||--o{ corpus__relationship : "target_document_id"
    corpus__document ||--o{ corpus__taxonomy_label : "document_id"
    corpus__document_version ||--o{ corpus__version_withdrawal : "document_version_id"
    platform__ai_call_log ||--o{ platform__copilot_promotion : "interaction_id"
    platform__ai_call_log ||--o{ platform__copilot_review : "interaction_id"
```

Catatan: kolom aktor (`*_by`, `owner_id`, `maker_id`, …) semuanya FK ke `platform.app_user` dan tidak digambar agar diagram terbaca. Hanya 12 kolom pertama tiap tabel yang ditampilkan; daftar lengkap ada di [data_dictionary.md](data_dictionary.md).
