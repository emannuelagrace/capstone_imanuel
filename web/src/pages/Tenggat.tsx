import { useEffect, useState } from "react";
import { api } from "../api";
import type { Evidence } from "../types";
import type { Ctx } from "../ui";
import { Dialog, Due, Facts, Form, Note, PageHead, Panel, ReasonBox, Select, Status, Submit, Table, Tabs, Text, Waiting, fmtDate, useAction, useLoad } from "../ui";

const KIND: Record<string, string> = { obligation: "Obligation", control: "Control", risk: "Risk" };
type Tab = "plan" | "event" | "fix";

/** Scheduled deadlines, event-driven obligations, and deadlines that cannot be dated (FRD FR-DBR-004). */
export function Tenggat({ ctx }: { ctx: Ctx }) {
  const [days, setDays] = useState("30"), [status, setStatus] = useState(""), [owner, setOwner] = useState(""), [q, setQ] = useState(""), [tab, setTab] = useState<Tab>("plan"), [open, setOpen] = useState<any>(null);
  const [d, reload, err] = useLoad<any>(() => api(`/compliance/occurrences?days=${days}${status ? `&status=${status}` : ""}`), [days, status], ctx.notify);
  const list: any[] = d ? { plan: d.occurrences, event: d.event_driven, fix: d.unparsed }[tab] : [], rows = list.filter(o => (!owner || o.owner === owner) && (!q.trim() || `${o.summary} ${o.citation.canonical_number} ${o.citation.number_label}`.toLowerCase().includes(q.trim().toLowerCase()))).sort((a, b) => (a.due_date || "").localeCompare(b.due_date || ""));
  const base = (o: any) => ({ id: o.id || o.obligation_id, main: o.summary, sub: `${o.citation.canonical_number} ${o.citation.number_label}`, open: () => tab === "plan" ? setOpen(o) : ctx.go(`kewajiban/${o.obligation_id}`) });
  return <><PageHead title="Deadlines and owners" intro="Dates are calculated from the wording of each provision. When a date cannot be calculated with certainty, it is listed separately and never guessed." /><Ownership ctx={ctx} />
    <section className="panel flush">{!d ? <Waiting what="deadlines" err={err} retry={reload} /> : <><Tabs<Tab> value={tab} onChange={setTab} items={[["plan", "Scheduled", d.occurrences.length], ["event", "After an event", d.event_driven.length], ["fix", "Date not certain", d.unparsed.length]]} />
      <div className="filters"><Text label="Search" value={q} onChange={setQ} placeholder="Word or provision" /><Select label="Owner" empty="All owners" value={owner} onChange={setOwner} options={[...new Set([...d.occurrences, ...d.event_driven, ...d.unparsed].map((o: any) => o.owner).filter(Boolean) as string[])].sort().map(x => [x, x])} />
        {tab === "plan" && <><Select label="Status" empty="Open deadlines" value={status} onChange={setStatus} options={[["OVERDUE", "Overdue"], ["DUE", "Due soon"], ["UPCOMING", "Upcoming"], ["MET", "Met"], ["NOT_MET", "Not met"]]} /><Select label="Period" empty={null} value={days} onChange={setDays} options={[["30", "Next 30 days"], ["90", "Next 90 days"], ["365", "Next year"]]} /></>}</div>
      {tab === "plan" ? <Table head={["Obligation", "Deadline", "Status", "Owner"]} empty="No deadline falls in this period." rows={rows.map(o => ({ ...base(o), cells: [<Due date={o.due_date} open={!["MET", "NOT_MET"].includes(o.status)} />, <Status s={o.status} />, o.owner || "Not set"] }))} />
        : tab === "event" ? <Table head={["Obligation", "Starts when", "Response window", "Owner"]} empty="No obligation depends on an event." rows={rows.map(o => ({ ...base(o), cells: [o.trigger_condition || "Not filled in", o.response_window || o.deadline_expression || "Not filled in", o.owner || "Not set"] }))} />
          : <Table head={["Obligation", "Deadline wording", "Owner"]} empty="Every deadline could be calculated." rows={rows.map(o => ({ ...base(o), cells: [o.deadline_expression || "No wording", o.owner || "Not set"] }))} />}</>}</section>
    {open && <Occurrence o={open} ctx={ctx} onClose={() => setOpen(null)} onDone={() => { setOpen(null); reload(); }} />}</>;
}

function Occurrence({ o, ctx, onClose, onDone }: { o: any; ctx: Ctx; onClose: () => void; onDone: () => void }) {
  const [ev, setEv] = useState(""), [items, setItems] = useState<(Evidence & { control: string })[] | null>(null), { run, busy } = useAction(ctx.notify, onDone), act = ctx.me.role === "COMPLIANCE_OFFICER" && ["UPCOMING", "DUE", "OVERDUE"].includes(o.status);
  // only accepted evidence from controls that are mapped to this obligation can prove it
  useEffect(() => { if (!act) return; (async () => { try { const mine = (await api<any[]>("/compliance/controls")).filter(c => c.obligation_ids.includes(o.obligation_id)), full = await Promise.all(mine.map(c => api<any>(`/compliance/controls/${c.id}`))); setItems(full.flatMap((c, i) => c.evidence.filter((e: Evidence) => e.state === "ACCEPTED").map((e: Evidence) => ({ ...e, control: mine[i].title })))); } catch { setItems([]); } })(); }, [o.id]);
  const decide = (status: string, extra: object, ok: string) => run(() => api(`/compliance/occurrences/${o.id}/decision`, { body: { status, ...extra } }), ok);
  return <Dialog wide title={o.summary} onClose={onClose}><Facts rows={[["Provision", <button className="cite" onClick={() => ctx.openCite(o.citation.provision_version_id)}>{o.citation.canonical_number} {o.citation.number_label}</button>], ["Deadline", <Due date={o.due_date} open={!["MET", "NOT_MET"].includes(o.status)} />], ["Period", o.period], ["Status", <Status s={o.status} />], ["Owner", o.owner || "Not set"], ["Note", o.note]]} />{(o.flags || []).includes("LIBUR_NASIONAL_BELUM_DIHITUNG") && <Note tone="warn">Working days were counted without national holidays, so check the date.</Note>}
    {act ? <Form onSubmit={() => decide("MET", { evidence_id: ev }, "Recorded as met, with its evidence.")}>{items === null ? <p className="muted">Loading accepted evidence…</p> : <Select label="Evidence that proves it" required value={ev} onChange={setEv} empty={items.length ? "Choose" : "No accepted evidence yet"} options={items.map(e => [e.id, `${e.filename} (${e.control})`])} />}<div className="acts"><button type="button" className="btn" onClick={() => ctx.go(`kewajiban/${o.obligation_id}`)}>Open the obligation</button><ReasonBox label="Reason" button="Not met" note="This cannot be undone and is recorded in the audit trail." danger busy={busy} onSubmit={note => decide("NOT_MET", { note }, "Recorded as not met.")} /><Submit busy={busy}>Met</Submit></div></Form>
      : <div className="acts"><button className="btn" onClick={() => ctx.go(`kewajiban/${o.obligation_id}`)}>Open the obligation</button></div>}</Dialog>;
}

/** The owner confirms an assignment, the Manager approves it, and a refusal goes back to the Officer (FRD FR-AOM-006). */
function Ownership({ ctx }: { ctx: Ctx }) {
  const [p, reload] = useLoad<any>(() => api("/compliance/ownership/pending"), [], ctx.notify), { run, busy } = useAction(ctx.notify, reload), me = ctx.me.user_id, manager = ctx.me.role === "COMPLIANCE_MANAGER";
  if (!p || !(p.to_acknowledge.length || p.to_approve.length || p.declined.length)) return null;
  const rows = [...p.to_acknowledge.map((x: any) => ({ x, st: "Waiting for your confirmation", act: <span className="acts"><button className="btn" disabled={busy} onClick={() => run(() => api(`/compliance/ownership/${x.id}/acknowledge`, { body: { outcome: "ACKNOWLEDGED" } }), "Ownership confirmed.")}>Confirm</button><ReasonBox label="Why are you not the right owner?" button="Decline" busy={busy} onSubmit={reason => run(() => api(`/compliance/ownership/${x.id}/acknowledge`, { body: { outcome: "DECLINED", reason } }), "The Compliance Officer was informed.")} /></span> })),
    ...p.to_approve.map((x: any) => ({ x, st: "Waiting for Manager approval", act: !manager ? "" : x.assigned_by_id === me ? "You assigned this owner" : <button className="btn" disabled={busy} onClick={() => run(() => api(`/compliance/ownership/${x.id}/approve`, { method: "POST" }), "Ownership approved.")}>Approve</button> })),
    ...p.declined.map((x: any) => ({ x, st: `Declined: ${x.decline_reason}`, act: ["obligation", "control"].includes(x.object_type) ? <button className="btn" onClick={() => ctx.go(`${x.object_type === "obligation" ? "kewajiban" : "kontrol"}/${x.object_id}`)}>Choose a new owner</button> : "" }))];
  return <Panel flush title={`Owner confirmations (${rows.length})`}><Table size={5} head={["Record", "Owner", "Status", "Action"]} empty="" rows={rows.map(({ x, st, act }) => ({ id: x.id, main: x.title, sub: KIND[x.object_type] || x.object_type, cells: [<>{x.owner}<div className="small muted">since {fmtDate(x.effective_from)}</div></>, st, act] }))} /></Panel>;
}
