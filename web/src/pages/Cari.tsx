import { useState } from "react";
import { api } from "../api";
import { canDo } from "../permissions";
import type { Facets, Finding, Obligation } from "../types";
import type { Ctx } from "../ui";
import { Cite, Highlight, PageHead, Paged, Select, Sev, Status, Tabs, Text, Waiting, fmtDate, stateLabel, useLoad } from "../ui";

type Kind = "p" | "o" | "f";
export function Cari({ ctx, q }: { ctx: Ctx; q: string }) {
  const role = ctx.me.role, canO = canDo(role, "obligation", "R"), canF = canDo(role, "finding", "R");
  const [kind, setKind] = useState<Kind>("p"), [flt, setFlt] = useState({ instrument_type: "", status: "", year: "", as_of: "" });
  const [facets] = useLoad<Facets>(() => api("/corpus/facets"), [], ctx.notify);
  const [hits, reload, err] = useLoad<any[]>(() => { const p = new URLSearchParams({ q }); (Object.keys(flt) as (keyof typeof flt)[]).forEach(k => flt[k] && p.set(k, flt[k])); return api(`/corpus/search?${p}`); }, [q, flt], ctx.notify);
  const [obs] = useLoad<Obligation[]>(() => canO ? api("/compliance/obligations") : Promise.resolve([]), [], ctx.notify), [fs] = useLoad<Finding[]>(() => canF ? api("/compliance/findings") : Promise.resolve([]), [], ctx.notify);
  const terms = q.toLowerCase().split(/\s+/).filter(Boolean), match = (s: string) => terms.every(t => s.toLowerCase().includes(t));
  const ob = (obs || []).filter(o => match(`${o.summary} ${o.original_text} ${o.citation.canonical_number} ${o.citation.number_label}`)), fd = (fs || []).filter(f => match(`${f.title} ${f.description}`));
  const set = (k: keyof typeof flt) => (v: string) => setFlt({ ...flt, [k]: v });
  return <><PageHead title={`Results for “${q}”`} />
    <section className="panel flush"><Tabs<Kind> value={kind} onChange={setKind} items={[["p", "Provisions", hits?.length], ...(canO ? [["o", "Obligations", ob.length] as [Kind, string, number]] : []), ...(canF ? [["f", "Findings", fd.length] as [Kind, string, number]] : [])]} />
      {kind === "p" && <><div className="filters"><Select label="Instrument type" empty="All types" value={flt.instrument_type} onChange={set("instrument_type")} options={(facets?.instrument_type || []).map(x => String(x.value))} /><Select label="Status" empty="All statuses" value={flt.status} onChange={set("status")} options={(facets?.status || []).map(x => [String(x.value), stateLabel(String(x.value))])} />
        <Select label="Year" empty="All years" value={flt.year} onChange={set("year")} options={(facets?.year || []).map(x => String(x.value))} /><Text label="In effect on" type="date" value={flt.as_of} onChange={set("as_of")} /></div>
        {!hits ? <Waiting what="results" err={err} retry={reload} /> : <Paged items={hits} empty="No published provision matches. Try a base word, or remove a filter.">{h => <li key={h.provision_version_id}><Cite c={h} onOpen={ctx.openCite} /><p className="law compact" lang="id">{h.snippet ? <Highlight text={h.snippet} /> : h.text}</p><span className="small muted">{h.instrument_type}, version {h.version_number}, in effect from {fmtDate(h.effective_date)}. <a href={`#/peraturan/${h.document_id}`}>Open the regulation</a></span></li>}</Paged>}</>}
      {kind === "o" && <Paged items={ob} empty="No obligation matches.">{o => <li key={o.id}><a href={`#/kewajiban/${o.id}`}>{o.summary}</a><span className="row"><Cite c={o.citation} onOpen={ctx.openCite} /><Status s={o.state} /></span></li>}</Paged>}
      {kind === "f" && <Paged items={fd} empty="No finding matches.">{f => <li key={f.id}><a href={`#/temuan/${f.id}`}>{f.title}</a><span className="row"><Sev s={f.severity} /><Status s={f.state} /></span></li>}</Paged>}
    </section></>;
}
