import { useEffect, useState } from "react";
import { api, download } from "../api";
import type { Ctx } from "../ui";
import { Empty, Facts, Note, PageHead, Select, Table, Text, Waiting, can, fmtTime, useLoad, vocab } from "../ui";
import { Dialog } from "../ui";

const SIZE = 200, TYPES = ["auth", "obligation", "applicability_decision", "assessment_campaign", "evidence_request", "change", "relationship", "document", "document_version", "risk", "control", "finding", "remediation_action", "evidence", "assessment", "compliance_report"];
export const words = (s?: string | null) => s ? vocab(s.toUpperCase()) : "—";

export function Audit({ ctx }: { ctx: Ctx }) {
  const [f, setF] = useState({ object_type: "", action: "", actor: "", date_from: "", date_to: "" }), [applied, setApplied] = useState(f), [open, setOpen] = useState<any>(null);
  const qs = new URLSearchParams(Object.entries(applied).filter(([, v]) => v)).toString(), allowed = can(ctx.me.role, "audit_read");
  const [first, reload, err] = useLoad<any[]>(() => allowed ? api(`/audit?limit=${SIZE}&${qs}`) : Promise.resolve([]), [qs], ctx.notify), [more, setMore] = useState<any[]>([]), [end, setEnd] = useState(false);
  useEffect(() => { setMore([]); setEnd(false); }, [first]);
  const rows = first && [...first, ...more], set = (k: keyof typeof f) => (v: string) => setF({ ...f, [k]: v });
  const older = () => api<any[]>(`/audit?limit=${SIZE}&before_id=${rows![rows!.length - 1].id}&${qs}`).then(x => { setMore([...more, ...x]); setEnd(x.length < SIZE); }).catch(e => ctx.notify("error", e.message));
  const scoped = ["REGULATORY_ANALYST", "COMPLIANCE_OFFICER"].includes(ctx.me.role);
  return <><PageHead title="Audit trail" intro="Who did what, and when. Entries cannot be changed or deleted by anyone, including administrators."><button className="btn" onClick={() => download(`/audit/export?${qs}`, "rcip_audit_trail.csv").then(() => ctx.notify("ok", "The audit trail was downloaded.")).catch(e => ctx.notify("error", e.message))}>Download CSV</button></PageHead>
    {scoped && <Note>You see only the actions that you performed yourself. Your role limits this list.</Note>}
    <section className="panel flush"><form className="filters" onSubmit={e => { e.preventDefault(); setApplied(f); }}><Select label="Record type" empty="All records" value={f.object_type} onChange={set("object_type")} options={TYPES.map(t => [t, words(t)])} /><Text label="Action code" value={f.action} onChange={set("action")} placeholder="For example: CLOSED" /><Text label="Username" value={f.actor} onChange={set("actor")} />
      <Text label="From" type="date" value={f.date_from} onChange={set("date_from")} /><Text label="To" type="date" min={f.date_from || undefined} value={f.date_to} onChange={set("date_to")} /><button className="btn primary">Apply filters</button></form>
      {rows ? <Table size={12} head={["Action", "By", "Record", "Time"]} empty="No entry matches these filters." rows={rows.map(r => ({ id: r.id, main: words(r.action), sub: r.reason, open: () => setOpen(r), cells: [r.actor_type === "SYSTEM" ? "System" : r.actor, words(r.object_type), fmtTime(r.occurred_at)] }))} /> : <Waiting what="audit trail" err={err} retry={reload} />}
      {!!rows?.length && !end && rows.length % SIZE === 0 && <div className="pager"><span>The latest {rows.length} entries are loaded.</span><button className="btn" onClick={older}>Load older entries</button></div>}</section>
    {!allowed && <Empty>Your role does not have access to the audit trail.</Empty>}
    {open && <Dialog wide title={words(open.action)} onClose={() => setOpen(null)}><Facts rows={[["By", open.actor_type === "SYSTEM" ? "System" : open.actor], ["Time", fmtTime(open.occurred_at)], ["Record", `${words(open.object_type)} ${open.object_id || ""}${open.object_version != null ? `, version ${open.object_version}` : ""}`], ["Reason", open.reason], ["Action code", <span className="mono">{open.action}</span>], ["Network address", open.ip], ["Session", open.session_id], ["Browser", open.user_agent], ["Triggered by event", open.triggering_event_id]]} />
      <h3>Before</h3><pre className="answer mono">{open.before ? JSON.stringify(open.before, null, 1) : "No earlier value"}</pre><h3>After</h3><pre className="answer mono">{open.after ? JSON.stringify(open.after, null, 1) : "No new value"}</pre></Dialog>}
  </>;
}
