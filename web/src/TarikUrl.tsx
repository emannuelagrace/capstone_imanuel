import { useState } from "react";
import { api } from "./api";
import type { Doc } from "./types";
import type { Ctx } from "./ui";
import { Form, Select, Submit, Text, useAction, useLoad } from "./ui";

/** Fetches ONE file from an official URL that the analyst chose (FRD FR-RKM-002). The result is a draft; publishing stays a human decision. */
export function TarikUrl({ ctx, docs, onDone }: { ctx: Ctx; docs: Doc[]; onDone: (docId: string) => void }) {
  const [f, setF] = useState({ doc: "", url: "", effective_date: "" }), [curated, reload] = useLoad<any[]>(() => api("/corpus/curated-urls"), [], ctx.notify), { run, busy } = useAction(ctx.notify), known = (curated || []).filter(c => c.document_id === f.doc && c.state === "ACTIVE"), ok = /^https:\/\/\S+\.\S+/i.test(f.url.trim());
  return <Form onSubmit={() => run(async () => { const r = await api(`/corpus/documents/${f.doc}/fetch`, { body: { url: f.url.trim(), effective_date: f.effective_date } }); ctx.notify("ok", r.status === "UNCHANGED" ? "The file is the same as an existing version, so nothing was added." : "A draft version was created. Check its provisions before publishing."); onDone(f.doc); })}>
    <p>One document and one address at a time. The address must be on the permitted list in the <a href="#/sumber">source registry</a>.</p>
    <Select label="Document" required value={f.doc} onChange={doc => setF({ ...f, doc, url: "" })} options={docs.filter(d => !d.is_synthetic && d.source?.status === "ACTIVE").map(d => [d.id, `${d.canonical_number}: ${d.title_id}`])} />
    {!!known.length && <Select label="Approved address" value="" empty="Choose, or enter one below" onChange={url => setF({ ...f, url })} options={known.map(c => [c.url, c.url])} />}
    <Text label="Address of the PDF" required type="url" value={f.url} onChange={url => setF({ ...f, url })} placeholder="https://www.ojk.go.id/…" /><Text label="In effect from" required type="date" value={f.effective_date} onChange={effective_date => setF({ ...f, effective_date })} />
    <div className="acts"><Submit busy={busy}>{busy ? "Fetching…" : "Fetch file"}</Submit><button type="button" className="btn" disabled={busy || !f.doc || !ok} onClick={() => run(async () => { await api("/corpus/curated-urls", { body: { document_id: f.doc, url: f.url.trim() } }); reload(); }, "Address proposed. It is checked weekly after the Compliance Manager approves it.")}>Propose weekly check</button></div></Form>;
}
