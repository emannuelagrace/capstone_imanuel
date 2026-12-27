import { useState } from "react";
import type { ReactNode } from "react";
import { api } from "../api";
import { CitationPicker } from "../CitationPicker";
import type { Cite as Cited } from "../CitationPicker";
import { KewajibanForm, obChanges, obForm, useVocab } from "../KewajibanForm";
import type { Obligation, User } from "../types";
import type { Ctx } from "../ui";
import { AiBadge, Check, Cite, Empty, Facts, Flow, Form, LegalNotes, Next, Note, PageHead, Panel, ReasonBox, Select, Status, Submit, Table, Tabs, Text, Waiting, can, fmtDate, fmtTime, inDays, stateLabel, useAction, useLoad, vocab } from "../ui";

const STEPS: [string, string][] = [["AI_DRAFT", "Draft"], ["IN_VALIDATION", "Validation"], ["PENDING_APPROVAL", "Manager approval"], ["ACTIVE", "Active"]];
type Tab = "todo" | "active" | "retired" | "all";
const IN_TAB: Record<Tab, (o: Obligation) => boolean> = { todo: o => !["ACTIVE", "RETIRED", "SUPERSEDED"].includes(o.state), active: o => o.state === "ACTIVE", retired: o => ["RETIRED", "SUPERSEDED"].includes(o.state), all: () => true };
const owners = (users: User[] | null) => (users || []).filter(u => !["SYSTEM_ADMINISTRATOR", "INTERNAL_AUDITOR", "EXECUTIVE"].includes(u.role)).map(u => [u.id, u.username] as [string, string]);

export function Kewajiban({ ctx, selected }: { ctx: Ctx; selected?: string }) {
  const [obs, reload, err] = useLoad<Obligation[]>(() => api("/compliance/obligations"), [], ctx.notify);
  const [tab, setTab] = useState<Tab>("todo"), [q, setQ] = useState(""), [owner, setOwner] = useState(""), [mat, setMat] = useState("");
  if (!obs) return <><PageHead title="Obligations" /><Panel flush><Waiting what="obligations" err={err} retry={reload} /></Panel></>;
  if (selected) { const o = obs.find(x => x.id === selected); return o ? <Detail o={o} ctx={ctx} reload={reload} /> : <><PageHead title="Obligation not found" trail={[["Obligations", "kewajiban"]]} /><Panel><Empty>It may have been removed. Go back to the list of obligations.</Empty></Panel></>; }
  const now = tab === "todo" && !obs.some(IN_TAB.todo) ? "active" : tab, term = q.trim().toLowerCase();
  const rows = obs.filter(o => IN_TAB[now](o) && (!owner || o.owner === owner) && (!mat || o.materiality === mat) && (!term || `${o.summary} ${o.citation.canonical_number} ${o.citation.number_label} ${stateLabel(o.state)}`.toLowerCase().includes(term)));
  return <><PageHead title="Obligations" intro="What the organisation must or must not do under each regulation. An AI draft counts only after a person validates it and a Manager approves it." />
    <section className="panel flush"><Tabs<Tab> value={now} onChange={setTab} items={(["todo", "active", "retired", "all"] as Tab[]).map(k => [k, { todo: "Needs action", active: "Active", retired: "Retired", all: "All" }[k], obs.filter(IN_TAB[k]).length])} />
      <div className="filters"><Text label="Search" value={q} onChange={setQ} placeholder="Word or provision, for example: laporan" /><Select label="Owner" empty="All owners" value={owner} onChange={setOwner} options={[...new Set(obs.map(o => o.owner).filter(Boolean) as string[])].sort().map(x => [x, x])} /><Select label="Materiality" empty="All levels" value={mat} onChange={setMat} options={["HIGH", "MEDIUM", "LOW"]} /></div>
      <Table head={["Obligation", "Status", "Materiality", "Owner"]} rows={rows.map(o => ({ id: o.id, main: o.summary || "No summary yet", sub: `${o.citation.canonical_number} ${o.citation.number_label}`, open: () => ctx.go(`kewajiban/${o.id}`), cells: [<Status s={o.state} />, o.materiality ? vocab(o.materiality) : "Not set", o.owner || "Not set"] }))}
        empty={obs.length ? <><b>No obligation matches</b>Change the words, or <button className="link" onClick={() => { setQ(""); setOwner(""); setMat(""); }}>clear the filters</button>.</> : "There are no obligations yet. Extract them from a published provision in Corpus management."} /></section></>;
}

function Detail({ o, ctx, reload }: { o: Obligation; ctx: Ctx; reload: () => void }) {
  const [users] = useLoad<User[]>(() => api("/users"), [], ctx.notify), [trace] = useLoad<any>(() => api(`/compliance/trace/obligations/${o.id}`), [o.id, o.state], ctx.notify);
  const { run, busy } = useAction(ctx.notify, reload), role = ctx.me.role, legal = role === "LEGAL_REVIEWER", officer = can(role, "obligation_validate") && !legal, manager = can(role, "obligation_approve");
  const [answer, setAnswer] = useState(""), [cites, setCites] = useState<Cited[]>([]), draft = ["AI_DRAFT", "IN_VALIDATION"].includes(o.state), url = `/compliance/obligations/${o.id}`;
  return <><PageHead title={o.summary || "Obligation without a summary"} trail={[["Obligations", "kewajiban"]]} intro={<><Cite c={o.citation} onOpen={ctx.openCite} /> · <Status s={o.state} /></>} />
    {STEPS.some(s => s[0] === o.state) && <Flow steps={STEPS} now={o.state} />}
    {o.derived_from_ai && <AiBadge text={draft ? `Confidence ${o.confidence != null ? Math.round(o.confidence * 100) + "%" : "not recorded"}. Compare every field with the provision before you submit it.` : "A person has validated it. The origin stays on record."} />}
    {o.state === "PENDING_EFFECTIVE" && <Note tone="ok">Approved. It becomes active when the regulation takes effect on {fmtDate(o.effective_date)}.</Note>}
    {o.reopen_reason && o.state !== "ACTIVE" && <Note tone="warn">Reopened: {o.reopen_reason}</Note>}
    {o.state === "ACTIVE" && !!o.missing_fields?.length && <Note tone="warn">This older record is missing {o.missing_fields.length} fields. Complete them at the next review.</Note>}
    <LegalNotes x={o} />
    {manager && o.state === "PENDING_APPROVAL" && <Next title="Decide on this obligation" text="Someone else must approve it if you validated or edited it yourself."><div className="acts"><button className="btn primary" disabled={busy} onClick={() => run(() => api(`${url}/decision`, { body: { outcome: "APPROVED" } }), "Obligation approved.")}>Approve</button>
      <ReasonBox label="What must be improved?" button="Return" note="The Compliance Officer receives your reason and can submit it again." busy={busy} onSubmit={reason => run(() => api(`${url}/decision`, { body: { outcome: "REJECTED", reason } }), "Obligation returned to the Compliance Officer.")} /></div></Next>}
    {legal && o.state === "PENDING_LEGAL" && <Next title="Give your legal position" text="The obligation goes back to the Compliance Officer afterwards."><Form onSubmit={() => cites.length ? run(() => api(`${url}/legal-answer`, { body: { answer, citation_provision_version_ids: cites.map(x => x.id) } }), "Legal position recorded.") : ctx.notify("error", "Cite at least one provision.")}><Text label="Legal position" required rows={4} value={answer} onChange={setAnswer} /><CitationPicker value={cites} onChange={setCites} /><div><Submit busy={busy}>Send position</Submit></div></Form></Next>}
    {officer && o.state === "REVIEW_REQUIRED" && <Reopen o={o} ctx={ctx} onDone={reload} />}
    <div className="split"><div className="stack">{officer && draft ? <Validate key={o.id} o={o} owners={owners(users)} ctx={ctx} onDone={reload} /> : <Record o={o} />}{officer && ["ACTIVE", "PENDING_EFFECTIVE"].includes(o.state) && <Manage o={o} owners={owners(users)} ctx={ctx} onDone={reload} />}</div>
      <aside className="stack"><Panel title="Provision text" sub="Original Indonesian text"><p className="law" lang="id">{highlight(o.original_text || trace?.citation.text || "", o.supporting_phrases || [])}</p>{!!o.supporting_phrases?.length && <p className="small muted">The marked words are the basis of the AI draft.</p>}<div><a href={`#/peraturan/${trace?.citation.document.id || ""}`}>Open the regulation</a></div></Panel>
        {o.ai && <Panel><details><summary>How AI produced this draft</summary><Facts rows={[["Model", o.ai.model_id], ["Template", o.ai.template], ["Structure check", o.ai.schema_valid ? "Passed" : "Failed"], ["Quotes found in the provision", o.ai.grounding_passed ? "Yes" : "No"]]} /></details></Panel>}</aside></div>
    {trace && <Panel title="From source to report" sub="Every record that this obligation comes from or leads to."><TraceChain t={trace} ctx={ctx} /></Panel>}</>;
}

function Record({ o }: { o: Obligation }) {
  const [x, setX] = useState<{ owners: any[]; occ: any[] } | null>(null);
  const load = () => { if (!x) Promise.all([api<any[]>(`/compliance/ownership?object_type=obligation&object_id=${o.id}`), api<any[]>(`/compliance/obligations/${o.id}/occurrences`)]).then(([a, b]) => setX({ owners: a, occ: b })).catch(() => setX({ owners: [], occ: [] })); };
  return <Panel title="Obligation record"><Facts rows={[["Owner", o.owner || "Not set"], ["Regulated entity", o.regulated_entity], ["Required actions", o.required_actions?.join("; ")], ["Prohibited actions", o.prohibited_actions?.join("; ")], ["Condition", o.condition_text && vocab(o.condition_text)], ["Frequency", o.frequency && vocab(o.frequency)], ["Deadline", o.deadline], ["Deadline type", o.deadline_type && vocab(o.deadline_type)], ["Triggering event", o.trigger_condition], ["Response window", o.response_window], ["Recipient", o.reporting_recipient], ["Required evidence", o.required_evidence], ["Materiality", o.materiality && vocab(o.materiality)], ["Character", o.obligation_character && vocab(o.obligation_character)], ["In effect from", o.effective_date && fmtDate(o.effective_date)], ["Ends on", o.sunset_date && fmtDate(o.sunset_date)], ["Sanction", o.sanction_reference], ["Notes", o.notes], ["Validated by", o.validator], ["Approved by", o.approver]]} />
    <details onToggle={e => (e.target as HTMLDetailsElement).open && load()}><summary>Schedule and ownership history</summary>{x ? <div className="stack"><div className="tight"><h3>Schedule</h3>{x.occ.length ? <ul className="list">{x.occ.slice(0, 12).map(c => <li key={c.id}><span className="between"><span>{fmtDate(c.due_date)} ({c.period})</span><Status s={c.status} /></span></li>)}</ul> : <p className="muted">There is no calendar schedule for this obligation.</p>}</div>
      <div className="tight"><h3>Owners</h3>{x.owners.length ? <ul className="list">{x.owners.map(h => <li key={h.id}><b>{h.owner}</b><span className="muted">{fmtDate(h.effective_from)} to {h.effective_to ? fmtDate(h.effective_to) : "now"}. {h.declined_at ? `Declined: ${h.decline_reason}` : h.acknowledged_at ? "Confirmed by the owner." : "Not confirmed yet."}{h.reason && ` ${h.reason}`}</span></li>)}</ul> : <p className="muted">No owner has been recorded.</p>}</div></div> : <p className="muted">Loading…</p>}</details></Panel>;
}

/** Validation of a draft: the whole schema can be completed or corrected before it goes to the Manager. */
function Validate({ o, owners, ctx, onDone }: { o: Obligation; owners: [string, string][]; ctx: Ctx; onDone: () => void }) {
  const v = useVocab(ctx.notify), [f, setF] = useState(obForm(o)), [owner, setOwner] = useState(o.owner_id || ""), [ack, setAck] = useState(false), { run, busy } = useAction(ctx.notify, onDone), url = `/compliance/obligations/${o.id}`, changes = obChanges(o, f);
  const save = () => { const before = obForm(o), old = Object.fromEntries(Object.keys(changes).map(k => [k, ["required_actions", "prohibited_actions"].includes(k) ? before[k].split("\n").filter(Boolean) : before[k] || null]));
    run(() => api(url, { method: "PATCH", body: changes }), "Draft saved.", () => { setF(before); run(() => api(url, { method: "PATCH", body: old }), "The earlier draft was restored."); }); };
  return <Panel title="Validate the draft" sub="Correct the fields, then submit the obligation for approval.">{!v ? <Waiting what="form" /> : <Form onSubmit={() => run(() => api(`${url}/validate`, { body: { ...changes, owner_id: owner, low_confidence_reviewed: ack } }), "Obligation validated and submitted to the Compliance Manager.")}>
    <KewajibanForm f={f} setF={setF} v={v} /><Select label="Owner" required value={owner} options={owners} onChange={setOwner} hint="The person accountable for meeting this obligation" />
    {o.low_confidence && <Check on={ack} onChange={setAck} required msg="Confirm this after comparing the draft with the provision.">I compared this low-confidence draft with the provision text myself.</Check>}
    <div className="acts"><Submit busy={busy}>Submit for approval</Submit><button type="button" className="btn" disabled={busy || !Object.keys(changes).length} onClick={save}>Save draft</button>
      <ReasonBox label="Question for the Legal Reviewer" button="Ask for a legal position" note="The draft waits until the Legal Reviewer answers." busy={busy} onSubmit={question => run(() => api(`${url}/escalate`, { body: { question } }), "Question sent to the Legal Reviewer.")} /></div></Form>}</Panel>;
}

function Manage({ o, owners, ctx, onDone }: { o: Obligation; owners: [string, string][]; ctx: Ctx; onDone: () => void }) {
  const [owner, setOwner] = useState(""), [why, setWhy] = useState(""), [gap, setGap] = useState({ rationale: "", owner_id: o.owner_id || "", target_date: inDays(30) }), { run, busy } = useAction(ctx.notify, onDone), url = `/compliance/obligations/${o.id}`;
  return <Panel title="Manage this obligation">
    {o.state === "ACTIVE" && <details><summary>Record that there is no control</summary><Form onSubmit={() => run(async () => { const r = await api(`${url}/uncontrolled-gap`, { body: gap }); ctx.go(`temuan/${r.finding_id || r.id}`); }, "Gap recorded as a finding.")}><p className="muted">This creates a finding. Its severity follows the materiality of the obligation.</p><Text label="Explanation" required rows={2} value={gap.rationale} onChange={x => setGap({ ...gap, rationale: x })} /><div className="cols2"><Select label="Owner" required value={gap.owner_id} options={owners} onChange={x => setGap({ ...gap, owner_id: x })} /><Text label="Target date" required type="date" min={inDays(1)} value={gap.target_date} onChange={x => setGap({ ...gap, target_date: x })} /></div><div><Submit busy={busy}>Record gap</Submit></div></Form></details>}
    <details><summary>Transfer ownership</summary><Form onSubmit={() => run(() => api(`${url}/owner`, { body: { owner_id: owner, reason: why } }), "New owner set. Their confirmation is pending.")}><Select label="New owner" required value={owner} options={owners.filter(([id]) => id !== o.owner_id)} onChange={setOwner} /><Text label="Reason" required value={why} onChange={setWhy} /><div><Submit busy={busy}>Transfer</Submit></div></Form></details>
    <div><ReasonBox label="Reason, for example: the regulation was revoked" button="Retire obligation" note="It will no longer be counted or monitored. Its history is kept, but this cannot be undone." danger busy={busy} onSubmit={reason => run(() => api(`${url}/retire`, { body: { reason } }), "Obligation retired.")} /></div></Panel>;
}

function Reopen({ o, ctx, onDone }: { o: Obligation; ctx: Ctx; onDone: () => void }) {
  const [reason, setReason] = useState(""), { run, busy } = useAction(ctx.notify, onDone);
  const [target] = useLoad<{ id: string; label: string } | null>(async () => {
    const d = (await api<any[]>("/corpus/documents")).find(x => x.canonical_number === o.citation.canonical_number), v = d?.versions.filter((x: any) => x.state === "PUBLISHED").slice(-1)[0];
    const p = v && (await api<any[]>(`/corpus/versions/${v.id}/provisions`)).find(x => x.number_label === o.citation.number_label);
    return p && p.provision_version_id !== o.citation.provision_version_id ? { id: p.provision_version_id, label: `${o.citation.number_label}, version ${v.version_number}` } : null;
  }, [o.id], ctx.notify);
  return <Next title="Review this obligation again" text="The source provision has changed materially. The current record stays valid until a new one is approved."><Form onSubmit={() => run(() => api(`/compliance/obligations/${o.id}/reopen`, { body: { reason, new_provision_version_id: target?.id } }), "Obligation reopened for validation.")}>{target && <p>The citation will move to <button type="button" className="link" onClick={() => ctx.openCite(target.id)}>{target.label}</button>.</p>}<Text label="Reason" required value={reason} onChange={setReason} placeholder="For example: the deadline changed from 24 to 12 hours" /><div><Submit busy={busy}>Reopen for validation</Submit></div></Form></Next>;
}

/** The full chain of FRD FR-AOM-009. */
export function TraceChain({ t, ctx }: { t: any; ctx: Ctx }) {
  const c = t.citation, li = (k: string, body: ReactNode) => <li><span className="small">{k}</span>{body}</li>;
  return <ol className="chain">
    {li("Source", <>{c.source?.name || c.document.issuer}{c.source?.retrieved_at && `, retrieved ${fmtDate(c.source.retrieved_at)}`}</>)}
    {li("Regulation", <><a href={`#/peraturan/${c.document.id}`}>{c.document.canonical_number}</a>, version {c.document_version.version_number}, in effect from {fmtDate(c.document_version.effective_date)}. <Status s={c.document.status} /></>)}
    {li("Provision", <Cite c={{ ...c, canonical_number: c.document.canonical_number }} onOpen={ctx.openCite} />)}
    {li("Obligation", <><Status s={t.obligation.state} /> Owner: {t.obligation.owner || "not set"}. Validated by {t.obligation.validator || "nobody yet"}.</>)}
    {li("Approval", t.approvals.length ? t.approvals.map((a: any, i: number) => <div key={i}>{stateLabel(a.outcome)} by {a.checker}, {fmtTime(a.decided_at)}</div>) : "Not approved yet")}
    {li("Controls", t.controls.length ? t.controls.map((k: any) => <div key={k.id}><a href={`#/kontrol/${k.id}`}>{k.title}</a>. Evidence accepted: {k.evidence.accepted} of {k.evidence.total}. {k.latest_assessment ? <>Operating: {stateLabel(k.latest_assessment.operating_result || "NOT_ASSESSED").toLowerCase()}, {stateLabel(k.latest_assessment.state).toLowerCase()}.</> : "Not assessed yet."}</div>) : "No control is mapped")}
    {li("Findings", t.findings.length ? t.findings.map((f: any) => <div key={f.id}><a href={`#/temuan/${f.id}`}>{f.title}</a>. {stateLabel(f.state)}, {f.actions.length} actions.</div>) : "No finding")}
  </ol>;
}
function highlight(text: string, phrases: string[]) {
  const norm = (x: string) => x.replace(/\s+/g, " ").trim(); let parts: (string | JSX.Element)[] = [norm(text)];
  phrases.forEach((ph, k) => { const p = norm(ph); parts = parts.flatMap(s => typeof s !== "string" || !p ? [s] : s.split(p).flatMap((piece, i, a) => i < a.length - 1 ? [piece, <mark key={`${k}-${i}`}>{p}</mark>] : [piece])); });
  return parts;
}
