import { useState } from "react";
import { api } from "./api";

export type Cite = { id: string; label: string };

/** Search published provisions and cite one or more of them. */
export function CitationPicker({ value, onChange }: { value: Cite[]; onChange: (v: Cite[]) => void }) {
  const [q, setQ] = useState(""), [hits, setHits] = useState<any[] | null>(null), [busy, setBusy] = useState(false);
  const search = async () => { if (!q.trim()) return; setBusy(true); try { setHits(await api<any[]>(`/corpus/search?q=${encodeURIComponent(q.trim())}&limit=8`)); } catch { setHits([]); } setBusy(false); };
  const add = (h: any) => { if (!value.some(v => v.id === h.provision_version_id)) onChange([...value, { id: h.provision_version_id, label: `${h.canonical_number} ${h.number_label}${h.version_number != null ? ` v${h.version_number}` : ""}` }]); setHits(null); setQ(""); };
  return <fieldset><legend>Cited provisions</legend><div className="tight">
    {value.map(v => <div key={v.id} className="between"><b>{v.label}</b><button type="button" className="link" onClick={() => onChange(value.filter(x => x.id !== v.id))}>Remove</button></div>)}
    <div className="row"><input className="grow" aria-label="Search for a provision to cite" value={q} onChange={e => setQ(e.target.value)} onKeyDown={e => { if (e.key === "Enter") { e.preventDefault(); search(); } }} placeholder="Keyword, for example: insiden" /><button type="button" className="btn" disabled={busy || !q.trim()} onClick={search}>Search</button></div>
    {hits && (hits.length ? <ul className="list">{hits.map(h => <li key={h.provision_version_id}><button type="button" className="link" onClick={() => add(h)}>Cite {h.canonical_number} {h.number_label}{h.version_number != null && `, version ${h.version_number}`}</button><span className="small" lang="id">{String(h.text).slice(0, 160)}…</span></li>)}</ul> : <p className="muted">No published provision matches. Try another keyword.</p>)}
    {!value.length && <p className="hint">Cite at least one provision.</p>}</div></fieldset>;
}
