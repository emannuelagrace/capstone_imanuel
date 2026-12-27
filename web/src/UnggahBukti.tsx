import { useState } from "react";
import { api } from "./api";
import type { Ctx } from "./ui";
import { Check, Form, Submit, Text, useAction } from "./ui";

const EMPTY = { description: "", evidence_type: "", period_start: "", period_end: "", source_system: "", valid_until: "" };

/** Evidence upload for a control or a remediation action. The synthetic-data statement is required; the server refuses files without it. */
export function UnggahBukti({ ctx, path, onDone, requestId, supersedes, meta = true, expected, period }: {
  ctx: Ctx; path: string; onDone: () => void; requestId?: string; supersedes?: { id: string; filename: string }[]; meta?: boolean; expected?: string | null; period?: { start: string | null; end: string | null } }) {
  const init = { ...EMPTY, evidence_type: expected || "", period_start: period?.start || "", period_end: period?.end || "" };
  const [f, setF] = useState(init), [file, setFile] = useState<File | null>(null), [ack, setAck] = useState(false), [old, setOld] = useState(""), [k, setK] = useState(0);
  const { run, busy } = useAction(ctx.notify, onDone);
  const set = (key: keyof typeof EMPTY) => (v: string) => setF({ ...f, [key]: v });
  const send = async () => {
    const form = new FormData(); form.append("file", file!); form.append("synthetic_acknowledged", "true");
    (Object.keys(f) as (keyof typeof f)[]).forEach(key => { if (f[key] && (meta || key === "description")) form.append(key, f[key]); });
    if (requestId) form.append("request_id", requestId); if (old) form.append("supersedes_id", old);
    if (await run(() => api(path, { form }), "Evidence sent. A Compliance Officer will review it.")) { setF(init); setFile(null); setAck(false); setOld(""); setK(x => x + 1); }
  };
  return <Form onSubmit={send}>
    <label className="field">Evidence file<input key={k} required type="file" onChange={e => setFile(e.target.files?.[0] || null)} /></label>
    <Text label="Description" value={f.description} onChange={set("description")} placeholder="For example: control log, December 2026" />
    {meta && <div className="cols2"><Text label="Evidence type" value={f.evidence_type} onChange={set("evidence_type")} placeholder="For example: log, minutes, receipt" /><Text label="Source system" value={f.source_system} onChange={set("source_system")} placeholder="For example: incident ticketing" />
      <Text label="Period start" type="date" value={f.period_start} onChange={set("period_start")} /><Text label="Period end" type="date" min={f.period_start || undefined} value={f.period_end} onChange={set("period_end")} /><Text label="Valid until (optional)" type="date" value={f.valid_until} onChange={set("valid_until")} />
      {!!supersedes?.length && <label className="field">Replaces older evidence<select value={old} onChange={e => setOld(e.target.value)}><option value="">No</option>{supersedes.map(x => <option key={x.id} value={x.id}>{x.filename}</option>)}</select></label>}</div>}
    <Check on={ack} onChange={setAck} required msg="Confirm this before sending the file.">This file contains synthetic data only, no customer or personal data.</Check>
    <div><Submit busy={busy}>Send evidence</Submit></div></Form>;
}
