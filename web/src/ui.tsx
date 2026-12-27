import { useCallback, useEffect, useRef, useState } from "react";
import type { FormEvent, ReactNode } from "react";
import type { Me, Role } from "./types";
import { canDo } from "./permissions";

export type Notify = (kind: "ok" | "error", text: string, undo?: () => void) => void;
export type Ctx = { me: Me; notify: Notify; go: (route: string) => void; openCite: (pvId: string) => void };

// ---------------------------------------------------------------- loading and actions
// Actions that take longer than half a second show "Working…", so nobody presses a button twice.
let pending = 0;
const pendingListeners = new Set<(n: number) => void>();
const changePending = (d: number) => { pending = Math.max(0, pending + d); pendingListeners.forEach(l => l(pending)); };
export function BusyIndicator() {
  const [n, setN] = useState(pending), [show, setShow] = useState(false);
  useEffect(() => { pendingListeners.add(setN); return () => { pendingListeners.delete(setN); }; }, []);
  useEffect(() => { if (!n) { setShow(false); return; } const t = setTimeout(() => setShow(true), 500); return () => clearTimeout(t); }, [n > 0]);
  return show ? <div className="toast"><span className="spin" aria-hidden="true" /><p>Working… please wait</p></div> : null;
}
/** Runs an API action: reports success or failure, then reloads the data. */
export function useAction(notify: Notify, after?: () => void) {
  const [busy, setBusy] = useState(false);
  const run = useCallback(async (fn: () => Promise<unknown>, okText?: string, undo?: () => void) => {
    setBusy(true); changePending(1);
    try { await fn(); if (okText) notify("ok", okText, undo); after?.(); return true; }
    catch (e) { notify("error", (e as Error).message); return false; }
    finally { setBusy(false); changePending(-1); }
  }, [notify, after]);
  return { run, busy };
}
/** Loads data; the third value is the error, so a page can offer "Try again" instead of loading forever. */
export function useLoad<T>(fn: () => Promise<T>, deps: unknown[], notify: Notify): [T | null, () => void, string] {
  const [data, setData] = useState<T | null>(null), [tick, setTick] = useState(0), [err, setErr] = useState("");
  useEffect(() => {
    let live = true; setErr("");
    fn().then(d => live && setData(d)).catch(e => { if (live) { setErr((e as Error).message); notify("error", (e as Error).message); } });
    return () => { live = false; };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick]);
  return [data, () => setTick(t => t + 1), err];
}
/** Placeholder with the shape of a list while data loads, or the reason why it could not be loaded. */
export function Waiting({ what = "data", err, retry }: { what?: string; err?: string; retry?: () => void }) {
  if (err) return <div className="empty" role="alert"><b>The {what} could not be loaded</b><p>{err}</p>{retry && <button className="btn" style={{ marginTop: 12 }} onClick={retry}>Try again</button>}</div>;
  return <div role="status" aria-label={`Loading ${what}`} className="tight" style={{ padding: 24 }}><span className="muted">Loading {what}…</span>
    {[78, 62, 86, 54, 70].map(w => <span key={w} className="tight" style={{ padding: "10px 0" }}><i className="bone" style={{ width: `${w}%` }} /><i className="bone" style={{ width: "32%", height: 12 }} /></span>)}</div>;
}

// ---------------------------------------------------------------- icons
const ICONS: Record<string, string> = { home: "M3 11l9-8 9 8M5 9.5V21h14V9.5", book: "M4 4h7a2 2 0 012 2v15a2 2 0 00-2-2H4zM20 4h-5a2 2 0 00-2 2", swap: "M4 7h13M13 3l4 4-4 4M20 17H7M11 13l-4 4 4 4", chat: "M4 5h16v11H9l-5 4z",
  scale: "M12 4v16M6 20h12M5 7h14M5 7l-3 7h6zM19 7l-3 7h6z", check: "M4 12l5 5L20 6", shield: "M12 3l8 3v6c0 5-3.5 8-8 9-4.5-1-8-4-8-9V6z", clock: "M12 7v5l3 2M12 3a9 9 0 100 18 9 9 0 000-18z", file: "M6 3h8l4 4v14H6zM14 3v4h4",
  clip: "M9 4h6v3H9zM7 5H5v16h14V5h-2M9 13l2 2 4-4", flag: "M5 21V4h12l-2 4 2 4H5", chart: "M4 20h16M7 16v-5M12 16V6M17 16v-8", log: "M5 5h14M5 10h14M5 15h9M5 20h6", bell: "M6 16V11a6 6 0 1112 0v5l2 2H4zM10 21h4",
  search: "M11 4a7 7 0 100 14 7 7 0 000-14zM16.5 16.5L21 21", x: "M6 6l12 12M18 6L6 18", menu: "M4 7h16M4 12h16M4 17h16", globe: "M12 3a9 9 0 100 18 9 9 0 000-18zM3 12h18M12 3c3 3 3 15 0 18M12 3c-3 3-3 15 0 18", spark: "M12 3l2 6 6 2-6 2-2 6-2-6-6-2 6-2z",
  gear: "M12 9a3 3 0 100 6 3 3 0 000-6zM12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M18.4 5.6l-2.1 2.1M7.7 16.3l-2.1 2.1", eye: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM12 9a3 3 0 100 6 3 3 0 000-6z", eyeoff: "M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12zM3 3l18 18" };
export const Icon = ({ n, size = 20 }: { n: string; size?: number }) => <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true" style={{ flex: "none" }}><path d={ICONS[n]} /></svg>;

// ---------------------------------------------------------------- dialogs
/** Modal window: keeps the keyboard inside, closes with Esc, and returns focus to where it was. */
export function Dialog({ title, children, onClose, wide }: { title: string; children: ReactNode; onClose: () => void; wide?: boolean }) {
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    const from = document.activeElement as HTMLElement | null, scroll = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    (box.current?.querySelector<HTMLElement>("textarea, input, select") || box.current)?.focus();
    return () => { document.body.style.overflow = scroll; from?.focus?.(); };
  }, []);
  const keys = (e: React.KeyboardEvent) => {
    if (e.key === "Escape") { e.stopPropagation(); onClose(); return; }
    if (e.key !== "Tab" || !box.current) return;
    const f = Array.from(box.current.querySelectorAll<HTMLElement>("button, input, select, textarea, a[href], summary")).filter(x => !(x as HTMLButtonElement).disabled);
    const a = f[0], z = f[f.length - 1];
    if (e.shiftKey && (document.activeElement === a || document.activeElement === box.current)) { e.preventDefault(); z?.focus(); }
    else if (!e.shiftKey && document.activeElement === z) { e.preventDefault(); a?.focus(); }
  };
  return <div className="veil" onMouseDown={e => { if (e.target === e.currentTarget) onClose(); }}>
    <div className={`dialog ${wide ? "wide" : ""}`} ref={box} role="dialog" aria-modal="true" aria-label={title} tabIndex={-1} onKeyDown={keys}>
      <header><h2>{title}</h2><button type="button" className="icon-btn" aria-label="Close" onClick={onClose}><Icon n="x" /></button></header>{children}</div></div>;
}
type Ask = { title: string; body?: ReactNode; button: string; danger?: boolean; reason?: string };
let openAsk: ((a: Ask & { done: (r: string | null) => void }) => void) | null = null;
/** Confirmation before an important step. Resolves to the reason (or "yes"), or null when cancelled. */
export const ask = (a: Ask): Promise<string | null> => new Promise(done => openAsk ? openAsk({ ...a, done }) : done(null));
export function AskHost() {
  const [a, setA] = useState<(Ask & { done: (r: string | null) => void }) | null>(null), [why, setWhy] = useState("");
  useEffect(() => { openAsk = x => { setWhy(""); setA(x); }; return () => { openAsk = null; }; }, []);
  if (!a) return null;
  const end = (r: string | null) => { setA(null); a.done(r); };
  return <Dialog title={a.title} onClose={() => end(null)}><Form onSubmit={() => end(a.reason ? why.trim() : "yes")}>
    {a.body && <p>{a.body}</p>}
    {a.reason && <label className="field">{a.reason}<textarea required value={why} onChange={e => setWhy(e.target.value)} data-msg="Write a short explanation. It is kept in the audit trail." /></label>}
    <div className="acts"><button type="button" className="btn" onClick={() => end(null)}>Cancel</button><button className={`btn ${a.danger ? "danger" : "primary"}`}>{a.button}</button></div></Form></Dialog>;
}
/** A button for steps that need a reason: it opens the confirmation and passes the reason on. */
export function ReasonBox({ label, button, danger, busy, onSubmit, children, note }: { label: string; button: string; danger?: boolean; busy: boolean; onSubmit: (reason: string) => void; children?: ReactNode; note?: string }) {
  return <>{children}<button type="button" className={`btn ${danger ? "danger-text" : ""}`} disabled={busy} onClick={async () => { const r = await ask({ title: `${button}?`, body: note, button, danger, reason: label }); if (r) onSubmit(r); }}>{button}</button></>;
}

// ---------------------------------------------------------------- forms
/** Form with a message under each field that still needs attention (from required, min, max, type and data-msg). */
export function Form({ onSubmit, children, className = "form" }: { onSubmit: () => void; children: ReactNode; className?: string }) {
  type El = HTMLInputElement;
  const clear = (el: El) => { el.removeAttribute("aria-invalid"); el.parentElement?.querySelector(":scope > .err")?.remove(); };
  const check = (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault(); e.stopPropagation();
    let first: El | null = null;
    for (const el of Array.from(e.currentTarget.elements) as unknown as El[]) {
      if (!["INPUT", "SELECT", "TEXTAREA"].includes(el.tagName)) continue;
      clear(el);
      const blank = el.required && (el.type === "checkbox" ? !el.checked : !el.value.trim());
      if (el.disabled || (!blank && el.checkValidity())) continue;
      const m = document.createElement("span"); m.className = "err"; m.setAttribute("role", "alert");
      m.textContent = blank ? el.dataset.msg || (el.tagName === "SELECT" ? "Choose an option." : el.type === "date" ? "Choose a date." : el.type === "file" ? "Choose a file." : el.type === "checkbox" ? "Tick this box to continue." : "Fill in this field.") : el.validationMessage;
      el.setAttribute("aria-invalid", "true"); el.after(m); first ??= el;
    }
    if (first) first.focus(); else onSubmit();
  };
  return <form className={className} noValidate onSubmit={check} onInput={e => clear(e.target as El)}>{children}</form>;
}
export const Submit = ({ busy, children, danger }: { busy?: boolean; children: ReactNode; danger?: boolean }) =>
  <button className={`btn ${danger ? "danger" : "primary"}`} disabled={busy}>{busy && <span className="spin" aria-hidden="true" />}{children}</button>;
export function Select({ label, value, options, onChange, empty = "Choose", hint, required }: { label: string; value?: string | null; options: (string | [string, string])[]; onChange: (v: string) => void; empty?: string | null; hint?: string; required?: boolean }) {
  return <label className="field">{label}<select required={required} value={value || ""} onChange={e => onChange(e.target.value)}>{empty !== null && <option value="">{empty}</option>}
    {options.map(o => { const [k, l] = Array.isArray(o) ? o : [o, vocab(o)]; return <option key={k} value={k}>{l}</option>; })}</select>{hint && <span className="hint">{hint}</span>}</label>;
}
export function Text({ label, value, onChange, required, hint, type = "text", rows, placeholder, msg, min, max, disabled }: { label: string; value?: string | null; onChange: (v: string) => void; required?: boolean; hint?: string; type?: string; rows?: number; placeholder?: string; msg?: string; min?: string; max?: string; disabled?: boolean }) {
  const p = { required, value: value || "", placeholder, disabled, "data-msg": msg, onChange: (e: { target: { value: string } }) => onChange(e.target.value) };
  return <label className="field">{label}{rows ? <textarea rows={rows} {...p} /> : <input type={type} min={min} max={max} {...p} />}{hint && <span className="hint">{hint}</span>}</label>;
}
export const Check = ({ on, onChange, children, required, msg }: { on: boolean; onChange: (v: boolean) => void; children: ReactNode; required?: boolean; msg?: string }) =>
  <label className="check"><input type="checkbox" required={required} data-msg={msg} checked={on} onChange={e => onChange(e.target.checked)} /><span>{children}</span></label>;

// ---------------------------------------------------------------- wording of closed vocabularies
export const ROLE_LABEL: Record<Role, string> = {
  REGULATORY_ANALYST: "Regulatory Analyst", COMPLIANCE_OFFICER: "Compliance Officer", BUSINESS_CONTROL_OWNER: "Business/Control Owner", LEGAL_REVIEWER: "Legal Reviewer",
  COMPLIANCE_MANAGER: "Compliance Manager", INTERNAL_AUDITOR: "Internal Auditor", EXECUTIVE: "Executive", SYSTEM_ADMINISTRATOR: "System Administrator",
};
const STATE_LABEL: Record<string, [string, string]> = {
  AI_DRAFT: ["AI draft", "violet"], IN_VALIDATION: ["In validation", "amber"], PENDING_LEGAL: ["Waiting for Legal Reviewer", "amber"], PENDING_APPROVAL: ["Waiting for approval", "blue"], VALIDATED: ["Assessed as material", "blue"],
  ACTIVE: ["Active", "green"], PENDING_USE_REVIEW: ["Permitted-use review", "blue"], SUSPENDED: ["Suspended", "red"], REVIEW_REQUIRED: ["Review required", "red"], SUPERSEDED: ["Superseded", ""], RETIRED: ["Retired", ""], IN_ASSESSMENT: ["Draft", "amber"], REJECTED_TO_MAKER: ["Returned", "red"],
  OPEN: ["Open", "red"], ACTION_PLANNED: ["Action planned", "amber"], IN_REMEDIATION: ["In remediation", "blue"], PENDING_CLOSURE_VALIDATION: ["Waiting for closure validation", "blue"], CLOSED: ["Closed", "green"], RISK_ACCEPTED: ["Risk accepted", "amber"],
  IN_PROGRESS: ["In progress", "blue"], DONE: ["Done", "green"], RUNNING: ["Running", "blue"], CANCELLED: ["Cancelled", ""], SUBMITTED: ["Waiting for review", "amber"], ACCEPTED: ["Accepted", "green"], REJECTED: ["Rejected", "red"], EXPIRED: ["Expired", ""],
  CONCLUDED: ["Ready to submit", "amber"], PENDING_SIGNOFF: ["Waiting for sign-off", "blue"], SIGNED_OFF: ["Signed off", "green"], DRAFT: ["Draft", "amber"], ISSUED: ["Issued", "green"], WITHDRAWN: ["Withdrawn", "red"],
  PUBLISHED: ["Published", "green"], AMENDED: ["Amended", "amber"], REVOKED: ["Revoked", "red"], PARTIALLY_REVOKED: ["Partially revoked", "amber"], SEGMENTED_DRAFT: ["Draft", "amber"], UNDER_CORRECTION: ["Under correction", "amber"], IN_FORCE: ["In force", "green"], NOT_YET_IN_FORCE: ["Not yet in force", "blue"],
  SUPERSEDED_WITH_TRANSITION: ["Superseded, in transition", "amber"], UNKNOWN: ["Status unknown", "red"], PENDING_EFFECTIVE: ["Waiting for effective date", "blue"], PLANNED: ["Planned", ""], EVIDENCE_COLLECTION: ["Collecting evidence", "blue"], UNDER_REVIEW: ["Under review", "blue"],
  CONFIRMED: ["Confirmed", "green"], PROPOSED: ["Proposed", "amber"], SUGGESTED: ["Suggested", "amber"], REMOVED: ["Removed", ""], APPROVED: ["Approved", "green"], REQUESTED: ["Requested", "amber"], FULFILLED: ["Fulfilled", "green"], UNAVAILABLE: ["Not available", "red"],
  UPCOMING: ["Upcoming", "blue"], DUE: ["Due soon", "amber"], OVERDUE: ["Overdue", "red"], MET: ["Met", "green"], NOT_MET: ["Not met", "red"], REVISION_REQUESTED: ["Revision requested", "amber"], RETRACTION_REQUESTED: ["Retraction waiting for Manager", "amber"], RETRACTED: ["Retracted", ""],
  REASSIGNED: ["Reassigned", "green"], BLOCKED_SOD: ["Blocked by segregation of duties", "red"], DISABLED: ["Not monitored", ""], EFFECTIVE: ["Effective", "green"], PARTIALLY_EFFECTIVE: ["Partially effective", "amber"], INEFFECTIVE: ["Ineffective", "red"], NOT_ASSESSED: ["Not assessed", ""], NOT_TESTED: ["Not tested", ""], NOT_APPLICABLE: ["Not applicable", ""],
  APPLICABLE: ["Applicable", "green"], PARTIALLY_APPLICABLE: ["Partially applicable", "amber"], REQUIRES_FURTHER_REVIEW: ["Requires further review", "amber"], DETECTED: ["Detected", "amber"], IN_REVIEW: ["In review", "amber"], ESCALATED: ["Waiting for legal position", "amber"], MATERIAL_CONFIRMED: ["Material, confirmed", "red"],
  PASS: ["Passed", "green"], WARN: ["Warning", "amber"], FAIL: ["Failed", "red"], MATCH: ["Matches", "green"], MISMATCH: ["Does not match", "red"], MISSING: ["File missing", "red"], NO_CONTROL: ["No control", "red"], COMPLETED: ["Completed", "green"], PENDING: ["Pending", "amber"],
};
export const stateLabel = (s: string) => STATE_LABEL[s]?.[0] || vocab(s);
/** Status is always a coloured dot plus words, never colour alone (FRD NFR-26). */
export function Status({ s, text }: { s?: string | null; text?: string }) { return s ? <span className={`st ${STATE_LABEL[s]?.[1] || ""}`}>{text || stateLabel(s)}</span> : <span className="muted">—</span>; }
export const SEVERITIES = ["CRITICAL", "HIGH", "MEDIUM", "LOW"];
export const Sev = ({ s }: { s: string }) => <span className={`st ${{ CRITICAL: "red", HIGH: "red", MEDIUM: "amber" }[s] || ""}`}>{vocab(s)}</span>;
const VOCAB: Record<string, string> = {
  ONE_OFF: "One-off", EVENT_DRIVEN: "Event-driven", DAILY: "Daily", WEEKLY: "Weekly", MONTHLY: "Monthly", QUARTERLY: "Quarterly", SEMI_ANNUAL: "Semi-annual", ANNUAL: "Annual", CONTINUOUS: "Continuous", PER_TRANSACTION: "Per transaction",
  ABSOLUTE_DATE: "Fixed date", RELATIVE_TO_EVENT: "Relative to an event", PERIODIC: "Periodic", NONE: "No deadline", HIGH: "High", MEDIUM: "Medium", LOW: "Low", CRITICAL: "Critical",
  PELAPORAN: "Reporting", NOTIFIKASI: "Notification", TATA_KELOLA: "Governance", KONTROL_OPERASIONAL: "Operational control", LARANGAN: "Prohibition", PENYIMPANAN_REKAMAN: "Record keeping", PENGUNGKAPAN: "Disclosure", PERIZINAN: "Licensing",
  REGULATORY: "Regulatory", OPERATIONAL: "Operational", TECHNOLOGY: "Technology", FINANCIAL_CRIME: "Financial crime", CONDUCT: "Conduct", DATA_PRIVACY: "Data privacy", REPORTING: "Regulatory reporting", PREVENTIVE: "Preventive", DETECTIVE: "Detective", CORRECTIVE: "Corrective",
  MANUAL: "Manual", SEMI_AUTOMATED: "Semi-automated", AUTOMATED: "Automated", FULL: "Full", PARTIAL: "Partial", DESIGN_ONLY: "Design only", OPERATING_EFFECTIVENESS: "Operating effectiveness only", BOTH: "Design and operating effectiveness",
  OTHER: "Other", THEME: "Theme", POPULATION: "Regulated population", ALWAYS: "Always applies",
};
/** Known codes get their wording; unknown codes become readable words. */
export const vocab = (v?: string | null) => !v ? "—" : VOCAB[v] || (["POJK", "SEOJK", "PBI", "PADG", "PADK", "PDK", "UU", "PP", "PJP", "BPR", "BPRS", "KYC"].includes(v) ? v : /^[A-Z][A-Z0-9_]+$/.test(v) ? v[0] + v.slice(1).toLowerCase().replace(/_/g, " ") : v);

// ---------------------------------------------------------------- page building blocks
export function PageHead({ title, intro, trail = [], children }: { title: string; intro?: ReactNode; trail?: [string, string][]; children?: ReactNode }) {
  useEffect(() => { document.title = `${title} · RCIP`; }, [title]);
  return <div><nav aria-label="Breadcrumb" className="no-print"><ol className="trail"><li><a href="#/">Home</a></li>{trail.map(([l, r]) => <li key={r}><a href={`#/${r}`}>{l}</a></li>)}<li aria-current="page">{title}</li></ol></nav>
    <div className="head"><div><h1>{title}</h1>{intro && <p>{intro}</p>}</div>{children && <div className="acts">{children}</div>}</div></div>;
}
export function Panel({ title, sub, side, children, flush, id }: { title?: ReactNode; sub?: ReactNode; side?: ReactNode; children?: ReactNode; flush?: boolean; id?: string }) {
  return <section id={id} className={`panel ${flush ? "flush" : ""}`}>{(title || side) && <header><div>{title && <h2>{title}</h2>}{sub && <p>{sub}</p>}</div>{side}</header>}{children}</section>;
}
export function Tabs<K extends string>({ items, value, onChange }: { items: [K, string, number?][]; value: K; onChange: (k: K) => void }) {
  return <div className="tabs">{items.map(([k, l, n]) => <button key={k} type="button" aria-pressed={k === value} onClick={() => onChange(k)}>{l}{n != null && ` (${n})`}</button>)}</div>;
}
export function Empty({ title, children }: { title?: string; children?: ReactNode }) { return <div className="empty">{title && <b>{title}</b>}{children}</div>; }
export function usePages<T>(rows: T[], size: number): [T[], ReactNode] {
  const [p, setP] = useState(0), last = Math.max(0, Math.ceil(rows.length / size) - 1), at = Math.min(p, last);
  useEffect(() => setP(0), [rows.length]);
  return [rows.slice(at * size, at * size + size), rows.length > size ? <div className="pager"><span>{at * size + 1}–{Math.min(rows.length, (at + 1) * size)} of {rows.length}</span>
    <span className="row"><button type="button" className="btn" disabled={!at} onClick={() => setP(at - 1)}>Previous</button><button type="button" className="btn" disabled={at === last} onClick={() => setP(at + 1)}>Next</button></span></div> : null];
}
export type Row = { id: string | number; main: ReactNode; sub?: ReactNode; open?: () => void; cells: ReactNode[] };
/** One table for every list: opened by keyboard or mouse, split into pages, and stacked on small screens. */
export function Table({ head, rows, size = 10, empty }: { head: string[]; rows: Row[]; size?: number; empty: ReactNode }) {
  const [page, pager] = usePages(rows, size);
  if (!rows.length) return <Empty>{empty}</Empty>;
  return <><table className="table"><thead><tr>{head.map(h => <th key={h} scope="col">{h}</th>)}</tr></thead><tbody>{page.map(r => <tr key={r.id}>
    <td>{r.open ? <button type="button" className="open" onClick={r.open}>{r.main}</button> : <b>{r.main}</b>}{r.sub && <div className="sub">{r.sub}</div>}</td>
    {r.cells.map((c, i) => <td key={i} data-l={head[i + 1]}><div>{c}</div></td>)}</tr>)}</tbody></table>{pager}</>;
}
export function Paged<T>({ items, size = 8, children, empty, className = "list" }: { items: T[]; size?: number; children: (x: T, i: number) => ReactNode; empty: ReactNode; className?: string }) {
  const [page, pager] = usePages(items, size);
  return items.length ? <div><ul className={className}>{page.map(children)}</ul>{pager}</div> : <Empty>{empty}</Empty>;
}
export const Facts = ({ rows }: { rows: [string, ReactNode][] }) => <dl className="facts">{rows.filter(([, v]) => v !== null && v !== undefined && v !== "" && v !== false).map(([k, v]) => <Fact key={k} k={k} v={v} />)}</dl>;
const Fact = ({ k, v }: { k: string; v: ReactNode }) => <><dt>{k}</dt><dd>{v}</dd></>;
export const Nums = ({ rows }: { rows: [ReactNode, ReactNode][] }) => <dl className="nums">{rows.map(([k, v], i) => <div key={i}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>;
export function Flow({ steps, now }: { steps: [string, string][]; now: string }) {
  const at = steps.findIndex(s => s[0] === now);
  return <ol className="steps" aria-label="Progress">{steps.map(([k, l], i) => <li key={k} className={i < at ? "done" : i === at ? "now" : ""} aria-current={i === at ? "step" : undefined}><b>{i + 1}</b>{l}</li>)}</ol>;
}
/** "What happens next": the one place on a page where the user acts. */
export const Next = ({ title, text, children }: { title: string; text?: ReactNode; children?: ReactNode }) => <section className="next"><div><h2>{title}</h2>{text && <p>{text}</p>}</div>{children}</section>;
export const Note = ({ tone = "", children }: { tone?: "" | "ok" | "warn" | "error"; children: ReactNode }) => <div className={`note ${tone}`} role={tone === "error" ? "alert" : undefined}>{children}</div>;
export const Kpi = ({ label, value, note, to }: { label: string; value: ReactNode; note?: ReactNode; to?: string }) => { const b = <><span>{label}</span><b>{value}</b><span>{note}</span></>; return to ? <a className="kpi" href={`#/${to}`}>{b}</a> : <div className="kpi">{b}</div>; };

export function Cite({ c, onOpen }: { c?: { canonical_number?: string | null; number_label?: string | null; provision_version_id: string } | null; onOpen: (id: string) => void }) {
  return c ? <button type="button" className="cite" onClick={() => onOpen(c.provision_version_id)}>{c.canonical_number} {c.number_label}</button> : null;
}
/** Label required on every AI output; it cannot be hidden (FRD CGR-16). */
export const AiBadge = ({ text }: { text?: string }) => <div className="ai"><b>Draft generated by AI.</b> {text || "It needs validation by a person."}</div>;
export function DocBadges({ d }: { d?: { is_synthetic?: boolean; unverified_source?: boolean } | null }) {
  return d?.is_synthetic || d?.unverified_source ? <span className="row">{d.is_synthetic && <span className="tag">Synthetic text for demonstration</span>}{d.unverified_source && <span className="st red">Source not verified</span>}</span> : null;
}
/** Legal question and position, wherever they are attached to a record. */
export const LegalNotes = ({ x }: { x: { legal_question?: string | null; legal_answer?: string | null; legal_reviewer?: string | null; legal_position_version?: number | null } }) => x.legal_question ? <div className="note"><b>Question for the Legal Reviewer</b><p className="pre">{x.legal_question}</p>
  {x.legal_answer && <><b>Legal position{x.legal_position_version ? ` v${x.legal_position_version}` : ""}{x.legal_reviewer ? ` by ${x.legal_reviewer}` : ""}</b><p className="pre">{x.legal_answer}</p></>}</div> : null;

export const fmtDate = (s?: string | null) => s ? new Date(s.length === 10 ? s + "T00:00:00" : s).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : "—";
export const fmtTime = (s?: string | null) => s ? new Date(s).toLocaleString("en-GB", { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit" }) : "—";
export const inDays = (n: number) => new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
export const daysLate = (s?: string | null) => s ? Math.floor((Date.parse(inDays(0)) - Date.parse(s.slice(0, 10))) / 86400000) : 0;
export const plural = (n: number, one: string, many = one + "s") => `${n} ${n === 1 ? one : many}`;
/** Due date in words: "Overdue by 6 days" or "Due 3 January 2027". */
export const Due = ({ date, open = true }: { date?: string | null; open?: boolean }) => !date ? <>—</> : open && daysLate(date) > 0 ? <span className="st red">Overdue by {plural(daysLate(date), "day")}</span> : <>{fmtDate(date)}</>;
export const isWebUrl = (u?: string | null) => !!u && /^https?:\/\//i.test(u.trim());

/** Interface permissions mirror the server's RBAC matrix (permissions.ts is generated). The server stays the source of truth. */
const ACTION: Record<string, [string, string]> = {
  corpus_write: ["ingestion", "X"], obligation_extract: ["obligation", "C"], obligation_validate: ["obligation", "U"],
  obligation_approve: ["obligation", "A"], risk_control_write: ["control_library", "C"], evidence_upload: ["evidence_upload", "C"],
  evidence_review: ["evidence_request", "U"], assess: ["assessment_conclusion", "C"], signoff: ["assessment_conclusion", "A"],
  finding_create: ["finding", "C"], gap_scan: ["finding", "C"], action_create: ["remediation", "C"],
  closure_validate: ["finding_closure", "A"], closure_propose: ["finding_closure", "C"], report_generate: ["report_draft", "C"],
  report_issue: ["report_issue", "A"], audit_read: ["audit_trail", "R"], evidence_download: ["evidence_access", "R"],
  applicability_create: ["applicability", "C"], profile_update: ["org_profile", "U"], profile_approve: ["org_profile", "A"],
  user_admin_read: ["user_admin", "R"], user_admin_write: ["user_admin", "C"], config_read: ["system_config", "R"],
  source_write: ["source_registry", "C"], source_approve: ["source_registry", "A"],
  copilot_review: ["copilot_promote", "C"], copilot_promote: ["copilot_promote", "C"],
  campaign_write: ["assessment_campaign", "C"], campaign_signoff: ["assessment_campaign", "A"], evidence_request: ["evidence_request", "C"],
};
export const can = (role: Role, action: string): boolean => {
  const [cap, letter] = ACTION[action] || ["", ""];
  return !!cap && canDo(role, cap, letter);
};
/** Page -> capabilities that must be readable for the page and its menu item to appear. */
const PAGE_READ: Record<string, [string, string][]> = {
  beranda: [["dashboard", "R"]], cari: [["corpus_search", "R"]], copilot: [["copilot_query", "X"]],
  regulasi: [["source_registry", "R"], ["document_version", "R"]], perubahan: [["change_review", "R"]],
    katalog: [["corpus_search", "R"]], peraturan: [["corpus_search", "R"]],
  keberlakuan: [["applicability", "R"]], kewajiban: [["obligation", "R"]], kontrol: [["control_library", "R"]],
  kampanye: [["assessment_campaign", "R"]], "permintaan-bukti": [["evidence_request", "R"]], tenggat: [["obligation", "R"]],
  asesmen: [["assessment_conclusion", "R"]], temuan: [["finding", "R"]], laporan: [["report_published", "R"]],
  audit: [["audit_trail", "R"]], admin: [["system_config", "R"], ["user_admin", "R"]],
  sumber: [["source_registry", "R"]],
  "kontrol-saya": [["control_library", "R"]],
  "antrian-hukum": [["change_review", "R"]],
  auditor: [["audit_trail", "R"]],
};
export const canReadCopilotLog = (role: Role) => canDo(role, "copilot_promote", "R") || canDo(role, "audit_trail", "R");
/** Pages for one role only. */
const ONLY_ROLE: Record<string, Role[]> = { "kontrol-saya": ["BUSINESS_CONTROL_OWNER"], "antrian-hukum": ["LEGAL_REVIEWER"] };
/** Roles with a dedicated set of screens. */
const ROLE_ROUTES: Partial<Record<Role, string[]>> = {
  EXECUTIVE: ["beranda", "laporan", "tenggat", "kampanye", "cari", "peraturan", "copilot"],
  BUSINESS_CONTROL_OWNER: ["kontrol-saya", "temuan", "tenggat", "permintaan-bukti", "kampanye", "laporan", "kewajiban", "kontrol", "cari", "peraturan", "copilot"],
  INTERNAL_AUDITOR: ["kewajiban", "kontrol", "keberlakuan", "asesmen", "kampanye", "permintaan-bukti", "tenggat", "regulasi", "katalog", "peraturan", "perubahan", "sumber", "temuan", "laporan", "audit", "auditor", "cari"],
};
export const homeRoute = (role: Role): string =>
  role === "BUSINESS_CONTROL_OWNER" ? "kontrol-saya" : role === "LEGAL_REVIEWER" ? "antrian-hukum" :
  role === "INTERNAL_AUDITOR" ? "auditor" : "beranda";
export const canSeePage = (role: Role, page: string): boolean => {
  if (ONLY_ROLE[page] && !ONLY_ROLE[page].includes(role)) return false;
  const allowed = ROLE_ROUTES[role];
  if (allowed && !allowed.includes(page)) return false;
  return (PAGE_READ[page] || [["dashboard", "R"]]).some(([c, l]) => canDo(role, c, l));
};
export const rolesOf = (m: { role: Role; roles?: Role[] }): Role[] => (m.roles?.length ? m.roles : [m.role]);
export const canSeePageAny = (roles: Role[], page: string): boolean => roles.some(r => canSeePage(r, page));

// ---------------------------------------------------------------- provision text
// Markers at the START of a line: "(1)" ayat · "1." / "1)" angka · "a." / "a)" huruf
const MARK_RE = /^(\(\d{1,3}\)|\d{1,3}[.)]|[a-z][.)])(?=\s|$)/;
// Page numbers left by the PDF, e.g. "- 3 -", are dropped
const PAGE_RE = /^-\s*\d+\s*-$/;
// "...pada ayat" followed by "(1)" is a reference, not a new paragraph; checked per marker type
const REF_END: Record<string, RegExp> = { ayat: /\bayat$/i, huruf: /\bhuruf$/i, angka: /\b(angka|pasal|butir|nomor)$/i };
// Headings in the elucidation, e.g. "Ayat (1)"
const PENJ_RE = /^(Ayat \(\d{1,3}\)|Huruf [a-z]|Angka \d{1,3})(\s|$)/;
type Line = { mark: string; text: string; depth: number };

/** Splits raw text into numbered items. Markers count only at the start of a line, so references inside a sentence stay intact. */
export function splitPasal(raw: string): Line[] {
  const lines: Line[] = [];
  const kinds: string[] = [];
  let cur: Line | null = null, blank = false;
  for (const rawLine of (raw || "").split(/\r?\n/)) {
    const t = rawLine.replace(/\s+/g, " ").trim();
    if (!t) { blank = true; continue; }
    if (PAGE_RE.test(t)) continue;
    const m = t.match(MARK_RE);
    const kind = !m ? "" : m[1].startsWith("(") ? "ayat" : /^\d/.test(m[1]) ? "angka" : "huruf";
    if (m && !(cur && REF_END[kind].test(cur.text))) {
      const mark = m[1];
      if (!kinds.includes(kind)) kinds.push(kind);
      cur = { mark, text: t.slice(mark.length).trim(), depth: kinds.indexOf(kind) };
      lines.push(cur);
    } else if (!cur || PENJ_RE.test(t) || (blank && /[.:;]$/.test(cur.text))) {
      cur = { mark: "", text: t, depth: 0 };
      lines.push(cur);
    } else {
      cur.text += (cur.text ? " " : "") + t;
    }
    blank = false;
  }
  return lines;
}

/** Text for the correction box: lines broken by the PDF are joined again per item. */
export function teksRapi(raw: string): string {
  return splitPasal(raw).map((l, i) =>
    l.mark ? "  ".repeat(l.depth) + `${l.mark} ${l.text}`.trim() : (i ? "\n" : "") + l.text).join("\n");
}

/** Provision text, one line per ayat/angka/huruf. The stored text is not changed. */
export function PasalText({ text, compact }: { text: string; compact?: boolean }) {
  return <div className={`law ${compact ? "compact" : ""}`} lang="id">{splitPasal(text).map((l, i) => <div key={i} className={l.mark ? "item" : "para"} style={{ marginLeft: `${l.depth * 1.6}em` }}>{l.mark && <span>{l.mark}</span>}<span>{l.text}</span></div>)}</div>;
}
/** Instrument types (SEOJK = OJK circular letter, SEBI = Bank Indonesia circular letter). */
export const INSTRUMENT_TYPES = ["UU", "PERPPU", "PP", "PERPRES", "KEPPRES", "PMK", "PERMEN", "POJK", "SEOJK", "PADK", "PDK",
  "PBI", "PADG", "SEBI", "PO", "PPATK", "PERDA", "PUTUSAN", "OTHER"];

/** Search snippet: the server wraps matches in [[...]]. */
export function Highlight({ text }: { text: string }) {
  return <>{text.split(/(\[\[[\s\S]*?\]\])/g).map((p, i) =>
    p.startsWith("[[") && p.endsWith("]]") ? <mark key={i}>{p.slice(2, -2)}</mark> : <span key={i}>{p}</span>)}</>;
}
