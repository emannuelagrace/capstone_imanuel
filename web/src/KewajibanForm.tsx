import { api } from "./api";
import type { Obligation } from "./types";
import type { Notify } from "./ui";
import { Check, Select, Text, useLoad } from "./ui";

export type ObForm = Record<string, string>;
type Vocab = Record<"frequency" | "deadline_type" | "materiality" | "obligation_character" | "recipient_required_for", string[]>;
const LISTS = ["required_actions", "prohibited_actions"];
const KEYS = ["plain_language_summary", "regulated_entity", "required_actions", "prohibited_actions", "condition_text", "frequency", "deadline_type", "deadline_expression",
  "deadline_date", "response_window", "trigger_condition", "reporting_recipient", "required_evidence", "sunset_date", "materiality", "obligation_character", "sanction_reference", "notes"];

export const useVocab = (notify: Notify) => useLoad<Vocab>(() => api("/compliance/obligations/vocabulary"), [], notify)[0];
export function obForm(o: Obligation): ObForm {
  const src: any = { ...o, plain_language_summary: o.summary, deadline_expression: o.deadline };
  return Object.fromEntries(KEYS.map(k => [k, LISTS.includes(k) ? (src[k] || []).join("\n") : src[k] ?? ""]));
}
/** Only changed fields are sent; emptied fields become null (or an empty list). */
export function obChanges(o: Obligation, f: ObForm): Record<string, unknown> {
  const before = obForm(o);
  return Object.fromEntries(KEYS.filter(k => f[k] !== before[k]).map(k => [k, LISTS.includes(k) ? f[k].split("\n").map(x => x.trim()).filter(Boolean) : f[k].trim() || null]));
}

/** The obligation schema of FRD section 11.3. Required fields are checked here and again by the server. */
export function KewajibanForm({ f, setF, v }: { f: ObForm; setF: (f: ObForm) => void; v: Vocab | null }) {
  if (!v) return null;
  const set = (k: string) => (x: string) => setF({ ...f, [k]: x }), always = f.condition_text === "ALWAYS", event = f.deadline_type === "RELATIVE_TO_EVENT", noAction = !f.required_actions?.trim() && !f.prohibited_actions?.trim();
  return <>
    <Text label="Summary in plain language" required rows={2} value={f.plain_language_summary} onChange={set("plain_language_summary")} />
    <div className="cols2">
      <Text label="Regulated entity" required value={f.regulated_entity} onChange={set("regulated_entity")} placeholder="For example: commercial bank" /><Select label="Obligation character" required value={f.obligation_character} options={v.obligation_character} onChange={set("obligation_character")} />
      <Text label="Required actions" rows={3} required={noAction} msg="List a required action or a prohibited action." value={f.required_actions} onChange={set("required_actions")} hint="One action per line" /><Text label="Prohibited actions" rows={3} value={f.prohibited_actions} onChange={set("prohibited_actions")} hint="One action per line" /></div>
    <Check on={always} onChange={on => setF({ ...f, condition_text: on ? "ALWAYS" : "" })}>Applies at all times, without a condition</Check>
    {!always && <Text label="Condition" required value={f.condition_text} onChange={set("condition_text")} placeholder="When does the obligation apply?" />}
    <div className="cols2">
      <Select label="Frequency" required value={f.frequency} options={v.frequency} onChange={set("frequency")} /><Select label="Deadline type" required value={f.deadline_type} options={v.deadline_type} onChange={set("deadline_type")} />
      {f.deadline_type !== "NONE" && <Text label="Deadline wording" required={!!f.deadline_type} value={f.deadline_expression} onChange={set("deadline_expression")} hint="Exactly as written in the provision" />}
      {f.deadline_type === "ABSOLUTE_DATE" && <Text label="Deadline date" type="date" value={f.deadline_date} onChange={set("deadline_date")} />}
      {event && <><Text label="Triggering event" required value={f.trigger_condition} onChange={set("trigger_condition")} placeholder="For example: an IT incident is known" /><Text label="Response window" value={f.response_window} onChange={set("response_window")} placeholder="For example: 24 hours" /></>}
      <Text label="Recipient" required={v.recipient_required_for.includes(f.obligation_character)} value={f.reporting_recipient} onChange={set("reporting_recipient")} placeholder="For example: Otoritas Jasa Keuangan" />
      <Select label="Materiality" required value={f.materiality} options={v.materiality} onChange={set("materiality")} hint="Set by a person, never by AI" /><Text label="Required evidence" required value={f.required_evidence} onChange={set("required_evidence")} placeholder="For example: submission receipt" /></div>
    <details><summary>Optional details</summary><div className="cols2"><Text label="End date" type="date" value={f.sunset_date} onChange={set("sunset_date")} /><Text label="Sanction reference" value={f.sanction_reference} onChange={set("sanction_reference")} placeholder="For example: Pasal 40" /><Text label="Notes" value={f.notes} onChange={set("notes")} /></div></details>
  </>;
}
