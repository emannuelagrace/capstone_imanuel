import { useState } from "react";
import { api } from "../api";
import type { Ctx } from "../ui";
import { Empty, useAction, useLoad } from "../ui";

const emptyRule = { dimension: "THEME", keyword: "", value: "", justification: "" };

export function TaxonomyPanel({ ctx }: { ctx: Ctx }) {
  const [state, setState] = useState("");
  const [nr, setNr] = useState(emptyRule);
  const [d, reload] = useLoad<any>(
    () => api(`/corpus/taxonomy/overview${state ? `?state=${state}` : ""}`), [state], ctx.notify);
  const { run, busy } = useAction(ctx.notify, reload);
  const vocab: string[] = d ? (d.vocabulary[nr.dimension] || []) : [];

  const askWhy = (q: string) => { const w = window.prompt(q); return w && w.trim() ? w.trim() : null; };
  const toggleRule = (r: any) => {
    const why = askWhy(r.is_active ? "Alasan menonaktifkan aturan:" : "Alasan mengaktifkan aturan:");
    if (why) run(async () => { await api(`/corpus/taxonomy/rules/${r.id}`, { body: { is_active: !r.is_active, justification: why } }); });
  };
  const editRule = (r: any) => {
    const v = window.prompt("Label baru untuk aturan ini:", r.value);
    if (!v || !v.trim() || v.trim() === r.value) return;
    const why = askWhy("Alasan perubahan:");
    if (why) run(async () => { await api(`/corpus/taxonomy/rules/${r.id}`, { body: { value: v.trim(), justification: why } }); });
  };

  return <section className="panel">
    <div className="between"><h2>Taksonomi & aturan klasifikasi</h2>
      <select value={state} onChange={e => setState(e.target.value)} aria-label="Filter status label">
        <option value="">Semua status label</option><option value="SUGGESTED">SUGGESTED</option>
        <option value="CONFIRMED">CONFIRMED</option><option value="REMOVED">REMOVED</option>
      </select></div>
    {!d ? <Empty>Memuat…</Empty> : <>
      <h3>Aturan saran otomatis (kata kunci judul → label)</h3>
      {d.rules.length ? <div className="tablewrap"><table className="data">
        <thead><tr><th>Dimensi</th><th>Kata kunci</th><th>Label</th><th>Status</th><th>Aksi</th></tr></thead>
        <tbody>{d.rules.map((r: any) => <tr key={r.id}>
          <td>{r.dimension}</td><td><b>{r.keyword}</b></td><td>{r.value}</td><td>{r.is_active ? "Aktif" : "Nonaktif"}</td>
          <td><div className="row">
            <button className="btn sm" disabled={busy} onClick={() => editRule(r)}>Ubah label</button>
            <button className="btn sm ghost" disabled={busy} onClick={() => toggleRule(r)}>{r.is_active ? "Nonaktifkan" : "Aktifkan"}</button>
          </div></td></tr>)}</tbody></table></div> : <Empty>Belum ada aturan.</Empty>}

      <div className="form" style={{ marginTop: 16 }}><h3>Tambah aturan</h3>
        <select value={nr.dimension} onChange={e => setNr({ ...nr, dimension: e.target.value })}>
          <option value="THEME">THEME</option><option value="POPULATION">POPULATION</option></select>
        <input placeholder="Kata kunci pada judul (mis. kripto)" value={nr.keyword} onChange={e => setNr({ ...nr, keyword: e.target.value })} />
        <input list="vocab-list" placeholder="Label tujuan (pilih yang ada atau ketik label baru)" value={nr.value} onChange={e => setNr({ ...nr, value: e.target.value })} />
        <datalist id="vocab-list">{vocab.map(v => <option key={v} value={v} />)}</datalist>
        <input placeholder="Justifikasi" value={nr.justification} onChange={e => setNr({ ...nr, justification: e.target.value })} />
        <div><button className="btn primary" disabled={busy || !nr.keyword.trim() || !nr.value.trim() || !nr.justification.trim()}
          onClick={() => run(async () => { await api("/corpus/taxonomy/rules", { body: nr }); setNr(emptyRule); })}>Simpan aturan</button></div>
      </div>

      <h3 style={{ marginTop: 20 }}>Label pada dokumen</h3>
      {d.labels.length ? <div className="tablewrap"><table className="data">
        <thead><tr><th>Dokumen</th><th>Dimensi</th><th>Label</th><th>Status</th><th>Sumber</th><th>Aksi</th></tr></thead>
        <tbody>{d.labels.map((l: any) => <tr key={l.id}>
          <td>{l.document}</td><td>{l.dimension}</td><td>{l.value}</td><td>{l.state}</td><td>{l.source}</td>
          <td><div className="row">
            {l.state === "SUGGESTED" && <button className="btn sm" disabled={busy}
              onClick={() => run(async () => { await api(`/corpus/labels/${l.id}/confirm`, { method: "POST", body: {} }); })}>Konfirmasi</button>}
            {l.state !== "REMOVED" && <button className="btn sm ghost" disabled={busy}
              onClick={() => { const reason = askWhy("Alasan menghapus label:");
                if (reason) run(async () => { await api(`/corpus/labels/${l.id}/remove`, { body: { reason } }); }); }}>Hapus</button>}
          </div></td></tr>)}</tbody></table></div> : <Empty>Belum ada label.</Empty>}
    </>}
  </section>;
}