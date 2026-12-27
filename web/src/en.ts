// English wording for values that the server returns as codes (FRD NFR-27: the interface is in English).
// Provision texts, regulation titles, and text written by users are shown exactly as stored.

/** Messages by error_code. A code that is not listed falls back to the server's own message. */
const ERRORS: Record<string, string> = {
  // sign-in and access
  BAD_CREDENTIALS: "The username or password is incorrect.", ACCOUNT_LOCKED: "This account is locked after repeated failed sign-ins. Try again in {n} minutes.",
  UNAUTHENTICATED: "Please sign in to continue.", SESSION_EXPIRED: "Your session has ended. Please sign in again.", SESSION_REVOKED: "Your session was ended. Please sign in again.",
  FORBIDDEN: "Your role is not allowed to do this.", OUT_OF_SCOPE: "This record belongs to someone else, so you cannot change it.",
  SOD_VIOLATION: "Segregation of duties: you prepared or last edited this record, so someone else must decide on it.",
  BLOCKED_SOD: "Nobody is currently eligible to approve this. The System Administrator has been notified.", NOT_ASSIGNED_CHECKER: "This approval has been reassigned to another approver.",
  CHECKER_NOT_ELIGIBLE: "This user is not authorised to approve it, or helped to prepare it.", SOD_ROLE_CONFLICT: "System Administrator cannot be combined with a compliance decision role.",
  SELF_LOCKOUT: "You cannot change your own roles or deactivate your own account.", LAST_ADMIN: "At least one active System Administrator must remain.",
  ROLE_REQUIRED: "Choose at least one role.", BAD_ROLE: "Choose a valid role.", WEAK_PASSWORD: "Use a password of at least 8 characters.",
  // general
  NOT_FOUND: "This record was not found. It may have been removed.", INVALID_STATE: "This step is not possible in the current status. Reload the page and try again.",
  INVALID_TRANSITION: "This change of status is not allowed.", INVALID_STATUS_TRANSITION: "This relation is not possible with the target document's current status.",
  BAD_OUTCOME: "Choose a valid decision.", BAD_ID: "The reference is not valid.", REASON_REQUIRED: "Give a reason.", RATIONALE_REQUIRED: "Write the rationale.",
  JUSTIFICATION_REQUIRED: "Write a justification.", NO_CHANGE: "Nothing was changed.", REQUIRED: "Fill in the username and email.", DUPLICATE: "A record with the same number or name already exists.",
  INTERNAL_ERROR: "Something went wrong on the server. Try again; if it keeps happening, contact the System Administrator.", CONFIG_OUT_OF_BOUNDS: "The value is outside the permitted range.",
  UNOWNED_CONTROL: "Some controls in scope have no owner. Assign the owners first.", OWNER_INACTIVE: "Choose an owner with an active account.", OWNER_REQUIRED: "Choose an owner.",
  // regulations
  DUPLICATE_SUSPECTED: "The same file is already stored in another version. That version is now shown and the upload was cancelled.", ORIGIN_URL_REQUIRED: "Enter the origin URL, also for manual uploads.",
  ORIGIN_URL_LOCKED: "The origin URL is already recorded and cannot be changed.", RETRIEVED_AT_REQUIRED: "Enter the date the file was retrieved.", RETRIEVED_AT_FUTURE: "The retrieval date cannot be in the future.",
  INVALID_PDF: "The file is not a valid PDF.", PDF_PASSWORD_PROTECTED: "The PDF is password-protected. Upload an unprotected copy.", EMPTY_FILE: "The file is empty.", FILE_TOO_LARGE: "The file is larger than the permitted size.",
  UNSUPPORTED_FILE: "Upload a PDF or TXT file.", INVALID_TEXT_FILE: "TXT files must use UTF-8 encoding.", OCR_UNAVAILABLE: "Text recognition (OCR) is not available on the server.",
  NO_PROVISIONS_FOUND: "No Pasal was detected in this document. Check that the correct file was chosen.", EMPTY_TEXT: "The provision text cannot be empty.", FILE_NOT_STORED: "The original file of this version is not stored.",
  VERSION_IMMUTABLE: "Published versions cannot be changed.", VERSION_FROZEN: "Only draft versions can be changed.", VERSION_NOT_PUBLISHED: "Only published versions can be used for this.", VERSION_WITHDRAWN: "This version has been withdrawn.",
  WITHDRAWAL_PENDING: "A withdrawal request for this version is already waiting for the Compliance Manager.", PUBLICATION_METADATA_REQUIRED: "Enter the enactment and promulgation dates in the document details before publishing.",
  LOW_CONFIDENCE_UNCONFIRMED: "Some provisions read by OCR are not confirmed yet. Confirm or correct them before publishing.", LOW_CONFIDENCE_TEXT_BLOCKED: "The text of this provision was read by OCR and an analyst has not confirmed it yet.",
  NOTHING_TO_CONFIRM: "This provision is not waiting for text confirmation.", STILL_REFERENCED: "It is still referenced by other records, so it cannot be deleted.", DOCUMENT_HAS_PUBLISHED_VERSION: "A document that has been published cannot be deleted. Request a withdrawal instead.",
  NUMBER_FROZEN: "The number cannot be changed because the document has been published.", NUMBER_NEEDS_ISSUER: "Several institutions use this number. Add the name of the institution.", BAD_YEAR: "Enter a year between 1945 and 2100.",
  STATUS_UNCHANGED: "The document already has this status.", INVALID_STATUS: "This status cannot be set manually.", TRANSITION_NOTE_REQUIRED: "Add a note about the transition.", NO_PUBLISHED_VERSION: "A status can only be set for a document with a published version.",
  SOURCE_NOT_ACTIVE: "Documents can only be added from an active source.", DUPLICATE_SOURCE: "This source name is already used.", PERMITTED_USE_REQUIRED: "Fill in the permitted-use statement before activating the source.",
  INVALID_URL: "Enter a full address that starts with http:// or https://.", URL_NOT_ALLOWED: "This address is not on the source's permitted list.", DUPLICATE_URL: "This URL is already monitored.", CURATED_LIMIT: "The limit of monitored URLs has been reached. Stop monitoring one first.",
  FETCH_FAILED: "The file could not be retrieved from that address. Check the URL or upload the file yourself.", FETCH_RATE_LIMITED: "Too many requests to this site in the last hour. Try again later.", ROBOTS_DISALLOWED: "The site does not permit automatic retrieval of this page. Upload the file yourself.",
  SELF_RELATION: "A document cannot be related to itself.", RELATION_CYCLE: "This would create a circular relation.", BAD_RELATION_TYPE: "Choose a valid relation type.", SCOPE_REQUIRED: "List the provisions that are revoked.",
  AFFECTED_NOT_IN_TARGET: "The affected provisions must belong to the target document.", CITATION_NOT_IN_SOURCE: "The establishing provision must belong to the source document.", REVISION_PENDING: "The analyst is revising this relation. Wait until it is resubmitted.",
  DIFFERENT_DOCUMENTS: "Choose two versions of the same document.", ALREADY_CLAIMED: "Someone else is already working on this change.", ALREADY_ACKNOWLEDGED: "The impact of this change has already been acknowledged.",
  LABEL_NOT_IN_TAXONOMY: "Choose a label from the controlled taxonomy.", RULE_EXISTS: "A rule with this keyword already exists.", RULE_DIMENSION_INVALID: "Choose a valid dimension.",
  // applicability and obligations
  NO_PROFILE: "Create an organisation profile first.", PROFILE_CHANGE_PENDING: "A profile change is already waiting for the Compliance Manager.", VALUES_REQUIRED: "Enter at least one value to compare.",
  APPLICABILITY_NOT_APPROVED: "There is no approved applicability decision for this version yet. Create one on the Applicability page.", NOT_APPLICABLE: "This regulation was decided as not applicable.",
  OUT_OF_APPLICABILITY_SCOPE: "This provision is outside the approved applicability scope.", REVIEW_OWNER_REQUIRED: "Choose who will do the further review and by when.",
  CITATION_REQUIRED: "Cite at least one provision.", CITATION_INVALID: "The citation is not valid.", CITATION_UNRESOLVED: "The citation does not lead to a stored provision.", CITATION_MISMATCH: "The new citation must be the same Pasal in another version.",
  CITATION_UNIT_UNRESOLVED: "The cited paragraph was not found in the provision.", AI_UNAVAILABLE: "The AI service is not available. Use “Write manually” instead.", AI_SCHEMA_VIOLATION: "The AI answer was incomplete and was rejected. Try again or write it manually.",
  AI_GROUNDING_FAILED: "The AI draft was rejected because it quoted text that is not in the provision.", OBLIGATION_INCOMPLETE: "Some required fields are still empty.", OBLIGATION_NOT_VALIDATED: "The obligation must be validated and approved first.",
  LOW_CONFIDENCE_REVIEW_REQUIRED: "Confirm that you compared this low-confidence draft with the provision text.", BAD_SUCCESSOR: "The successor must be another approved obligation.",
  HAS_CONTROL: "This obligation already has a control. Record partial coverage instead.", GAP_EXISTS: "A gap is already recorded for this obligation.",
  EVIDENCE_UNRELATED: "The evidence must come from a control that is mapped to this obligation.", OCCURRENCE_UNRELATED: "The control is not mapped to this obligation.",
  // controls, evidence, assessments
  DUPLICATE_RISK: "A similar risk already exists for this obligation. Submit again if it is really different.", RISK_IN_USE: "This risk is linked to an obligation. Retire it instead.", MAPPING_EXISTS: "The control is already mapped to this obligation.",
  GAP_DESCRIPTION_REQUIRED: "Describe what is not covered.", EXPECTED_TYPE_REQUIRED: "Enter the expected evidence type.", CONTROL_WITHOUT_OWNER: "The control has no owner. Assign one first.",
  SYNTHETIC_ACK_REQUIRED: "Confirm that the file contains synthetic data only.", SCAN_FAILED: "This file type is not permitted or the file failed the safety check.", SCANNER_UNAVAILABLE: "The malware scanner is not available, so uploads are refused. Try again later.",
  STORAGE_UNAVAILABLE: "The file could not be stored. Try again later.", OBJECT_NOT_STORED: "The evidence file was not found in storage.", EVIDENCE_IMMUTABLE: "Accepted evidence cannot be changed.", ALREADY_EXPIRED: "The validity date has already passed.",
  BAD_SUPERSEDES: "Only accepted evidence of the same control can be replaced.", REQUEST_MISMATCH: "This evidence request belongs to another control.", DUPLICATE_REQUEST: "A request for this control and period is already open.",
  OVERRIDE_REASON_REQUIRED: "The due date is after the end of the campaign, or a similar request is open. Give the reason.", EVIDENCE_REQUIRED: "Choose accepted evidence.",
  CONCLUSION_REQUIRED: "Conclude both design and operating effectiveness.", INCONSISTENT_CONCLUSION: "Operating effectiveness cannot be effective when the design is ineffective.", INVALID_PERIOD: "The end of the period is before its start.",
  EMPTY_SCOPE: "The scope contains no controls. Widen the selection.", CONTROLS_NOT_CONCLUDED: "Some controls in scope are not concluded yet.", CAMPAIGN_IMMUTABLE: "The scope can no longer be changed.", NOT_IN_CAMPAIGN: "No running campaign includes this control.", ALREADY_IN_SCOPE: "This control is already in scope.",
  // findings and reports
  LINK_REQUIRED: "Link the finding to an obligation or a control.", DUE_DATE_IN_PAST: "The due date cannot be in the past.", DUE_DATE_EXCEEDS_WINDOW: "The due date is after the remediation window of {n} days for this severity.",
  ACTIONS_NOT_COMPLETE: "Complete all actions first.", CLOSURE_EVIDENCE_REQUIRED: "The action needs at least one closure evidence that the Compliance Officer has accepted.", INVALID_EXTENSION: "The new date must be after the current due date.",
  LATE_JUSTIFICATION_REQUIRED: "The closure is after the target date. Explain the delay.", NEW_DUE_DATE_REQUIRED: "Set a new due date when you return the closure.", REVIEW_DATE_REQUIRED: "The review date must be in the future.",
  REPORT_TRACEABILITY_CHECK_FAILED: "The report was not generated because some figures cannot be traced to a source.", LEGACY_REPORT: "This older report does not contain a traceable obligation inventory.", DISCLAIMER_INCOMPLETE: "The corpus values in the disclaimer are not available yet.",
  // copilot and agent
  INSUFFICIENT_BASIS: "The approved corpus has no basis for this.", REVIEW_EXISTS: "This answer has already been sent for review.", REVIEW_REQUIRED: "A person must review this low-confidence answer first.", NOT_PROMOTABLE: "Only answers with citations can be turned into a draft.",
  CITATION_NOT_IN_ANSWER: "Choose one of the provisions cited in the answer.", MISSING_FIELDS: "Choose the owner and the obligation.", AGENT_BUSY: "The AI assistant is already running.", AGENT_DISABLED: "The AI assistant is switched off by the administrator.",
};
export const errorText = (code: string, server: string): string => {
  const t = ERRORS[code];
  return t ? t.replace("{n}", server.match(/\d+/)?.[0] || "a few") : server;
};

/** Notification headings by kind; the subject after the colon is kept from the server. */
const NOTICES: Record<string, string> = {
  APPROVAL_REQUESTED: "Waiting for your approval", OWNER_ASSIGNED: "You were assigned as owner", OWNER_REASSIGNED: "Ownership was transferred", OWNER_DECLINED: "An owner declined the assignment",
  CAMPAIGN_STARTED: "Assessment campaign started", CAMPAIGN_RETURNED: "Assessment campaign returned", EVIDENCE_EXPIRED: "Evidence has expired", ACTION_OVERDUE: "Remediation action is overdue", FINDING_RAISED: "New finding for you",
  OBLIGATION_REVIEW_REQUIRED: "Your obligation must be reviewed again", CHANGE_MATERIAL: "Material change in a source regulation", OBLIGATION_ACTIVATED: "Your obligation is now active", IMPACT_ACKNOWLEDGED: "The impact of a change was acknowledged",
  OBLIGATION_DUE: "Obligation is due soon", OBLIGATION_OVERDUE: "Obligation is overdue", EVIDENCE_SUBMITTED: "Evidence received for your request", EVIDENCE_ACCEPTED: "Your evidence was accepted", EVIDENCE_REJECTED: "Your evidence was rejected",
  EVIDENCE_REQUESTED: "Evidence is requested from you", EVIDENCE_UNAVAILABLE: "Evidence is not available", EVIDENCE_REQUEST_OVERDUE: "Evidence request is overdue",
  VERSION_PUBLISHED: "New version published", VERSION_WITHDRAWN: "Version withdrawn", DOCUMENT_STATUS_CHANGED: "Document status changed", TEXT_CONFIRMED: "OCR text confirmed", CURATED_UPDATE: "New file at a monitored address", SOURCE_SUSPENDED: "Source suspended automatically",
  APPLICABILITY_APPROVED: "Applicability approved", ACTION_ESCALATED: "Overdue action escalated to you", EVIDENCE_REQUEST_ESCALATED: "Overdue evidence request escalated to you", OWNER_APPROVAL: "Owner assignment to approve", OWNER_ACK_OVERDUE: "An owner has not confirmed the assignment", BLOCKED_SOD: "Approval must be reassigned",
};
export const noticeText = (kind: string, title: string): string => {
  const head = NOTICES[kind]; if (!head) return title;
  const subject = title.includes(": ") ? title.slice(title.indexOf(": ") + 2) : title.match(/'([^']+)'/)?.[1] || "";
  return subject ? `${head}: ${subject}` : head;
};

/** Human control points that wait after AI or people prepared something (GET /agent/inbox). */
export const GATES: Record<string, [string, string]> = {
  publish_version: ["Regulation versions to publish", "Publish"], confirm_label: ["AI-suggested labels to confirm", "Review"], validate_change: ["Regulatory changes to assess", "Assess"],
  approve_applicability: ["Applicability decisions to approve", "Review"], applicability_review: ["Applicability drafts to complete", "Continue"], validate_obligation: ["AI-drafted obligations to validate", "Validate"],
  approve_obligation: ["Obligations to approve", "Review"], approve_control: ["AI-proposed controls without an owner", "Assign"], review_evidence: ["Evidence to review", "Review"], submit_assessment: ["Concluded assessments to submit", "Submit"],
  signoff_assessment: ["Assessments to sign off", "Review"], close_finding: ["Finding closures to validate", "Validate"], report_draft: ["Report drafts to submit or issue", "Open"],
};

/** Audit-trail completeness checks (GET /compliance/auditor/completeness). */
export const CHECKS: Record<string, string> = {
  APPROVAL_SOD: "No approval has the same person as maker and checker", APPROVAL_NO_AUDIT: "Every approval has an audit event", OBLIGATION_ACTIVE_NO_APPROVAL: "Every active obligation was approved by a Manager",
  OBLIGATION_LOW_CONFIDENCE_UNREVIEWED: "Every low-confidence obligation was reviewed by a person", OBLIGATION_CITES_WITHDRAWN: "No active obligation cites a withdrawn version", OBLIGATION_NO_OWNER: "Every active obligation has an owner",
  OBLIGATION_OWNER_INACTIVE: "No obligation is owned by a deactivated account", CONTROL_NO_OWNER: "Every control has an owner", ASSESSMENT_SIGNOFF_NO_APPROVAL: "Every signed-off assessment has an approval record",
  ASSESSMENT_SELF_SIGNOFF: "No assessment was signed off by its assessor", EVIDENCE_ACCEPTED_NO_REVIEW: "All accepted evidence has a reviewer and rationale", EVIDENCE_SELF_REVIEW: "No evidence was reviewed by its uploader",
  EVIDENCE_NO_AUDIT: "All evidence has a submission event in the audit trail", REPORT_NO_APPROVAL: "Every issued report was approved", REPORT_SELF_ISSUE: "No report was issued by the person who generated it",
  FINDING_CLOSED_NO_APPROVAL: "Every closed or accepted finding was approved", FINDING_SELF_CLOSURE: "No finding was closed by the person who proposed closure", AUDIT_SEQUENCE_GAPS: "The audit trail has no gaps in its numbering", TRACEABILITY: "Every obligation cites a published version",
};

/** Fixed disclaimer, FRD section 13.6. The corpus values are taken from the server's own text. */
export function disclaimer(server?: string | null): string {
  const m = (server || "").match(/berisi (\d+) dokumen(?: publik)? dari (.+?), yang diambil pada ([\d-]+)/);
  if (!m) return server || "";
  const src = m[2].replace("BANK_INDONESIA", "Bank Indonesia").replace("PERATURAN_JDIH", "JDIH");
  return `This output is a generated draft and not legal advice. The platform structures publicly available regulatory text into compliance records. It does not give legal advice, does not replace legal or compliance professionals, and does not make compliance decisions autonomously. It does not submit anything to any regulator. Content marked as generated was drafted by an AI model from the cited provisions and requires human validation. Impact indications are indications only, not legal conclusions. This output is based on a curated corpus of ${m[1]} documents from ${src}, retrieved on ${m[3]}. It does not represent complete coverage of Indonesian regulation, and the currency, completeness, and legal interpretation of any cited provision are not guaranteed. All decisions recorded here were made by the named individuals. Refer to the original Indonesian regulatory text and qualified legal counsel before acting.`;
}
/** Corpus statements inside a report snapshot. */
export const corpusText = (t: string): string => t
  .replace(/Korpus terkurasi (\d+) dokumen; bukan cakupan regulasi Indonesia yang lengkap\./, "Curated corpus of $1 documents; not complete coverage of Indonesian regulation.")
  .replace(/(\d+) dari (\d+) dokumen bersifat SINTETIS untuk demonstrasi, bukan teks resmi/, "$1 of $2 documents are SYNTHETIC for demonstration, not official text")
  .replace(/Korpus baru berisi (\d+) dokumen; target minimum 30 dokumen resmi/, "The corpus holds only $1 documents; the minimum target is 30 official documents")
  .replace(/(\d+) dokumen berasal dari sumber yang belum terverifikasi/, "$1 documents come from a source that is not verified yet");
/** Why the rule engine suggests a value, from its reason codes. */
export function suggestionText(codes: string[], reason: string): string {
  const c = codes.map(x => x.split(":")[0]);
  if (c.includes("DOC_REVOKED")) return "The document has been revoked.";
  if (c.includes("DOC_SUPERSEDED")) return "The document has been superseded.";
  if (c.includes("ENTITY_MATCH")) return "The organisation's entity type is part of the regulated population.";
  if (c.includes("ENTITY_MISMATCH")) return "The organisation's entity type is not part of the regulated population.";
  if (c.includes("NO_POPULATION_MATCH")) return "The regulated population cannot be determined from the labels or the title.";
  return reason;
}
