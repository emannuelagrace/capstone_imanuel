import { useState } from "react";
import { api } from "../api";
import type { Ctx } from "../ui";
import { Empty, useAction, useLoad } from "../ui";

export function TaxonomyPanel({ ctx }: { ctx: Ctx }) {
  const [state, setState] = useState("");
  const [d, reload] = useLoad<any>(
    () => api(`/corpus/taxonomy/overview${state ? `?state=${state}` : ""}`), [state], ctx.notify);
  const { run, busy } = useAction(ctx.notify, reload);
  return <section className="panel">
    <div className="between"><h2>Taksonomi & aturan klasifikasi</h2>
      <select value={state} onChange={e => setState(e.target.value)}>
        <option value="">Semua status</option><option value="SUGGESTED">SUGGESTED</option>
        <option value="CONFIRMED">CONFIRMED</option><option value="REMOVED">REMOVED</option>
      </select></div>
    {d && <>
      <h3>Aturan saran otomatis (kata kunci judul → label)</h3>
      {Object.entries(d.rules).map(([dim, rules]: [string, any]) =>
        <div key={dim} className="small" style={{ marginBottom: 8 }}><b>{dim}</b>:{" "}
          {Object.entries(rules).map(([kw, val]) => `"${kw}" → ${val}`).join(" · ")}</div>)}
      <h3>Label</h3>
      {d.labels.length ? <div className="tablewrap"><table className="data">
        <thead><tr><th>Dokumen</th><th>Dimensi</th><th>Label</th><th>Status</th><th>Sumber</th><th>Aksi</th></tr></thead>
        <tbody>{d.labels.map((l: any) => <tr key={l.id}>
          <td>{l.document}</td><td>{l.dimension}</td><td>{l.value}</td><td>{l.state}</td><td>{l.source}</td>
          <td><div className="row">
            {l.state === "SUGGESTED" && <button className="btn sm" disabled={busy}
              onClick={() => run(async () => { await api(`/corpus/labels/${l.id}/confirm`, { method: "POST", body: {} }); })}>Konfirmasi</button>}
            {l.state !== "REMOVED" && <button className="btn sm ghost" disabled={busy}
              onClick={() => { const reason = window.prompt("Alasan menghapus label:");
                if (reason?.trim()) run(async () => { await api(`/corpus/labels/${l.id}/remove`, { body: { reason } }); }); }}>Hapus</button>}
          </div></td></tr>)}</tbody></table></div> : <Empty>Belum ada label.</Empty>}
    </>}
  </section>;
}