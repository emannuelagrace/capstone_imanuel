import { useEffect } from "react";
import { api } from "../api";
import type { Ctx } from "../ui";
import { AiBadge, PageHead, Status, fmtTime, useAction, useLoad } from "../ui";

type Gate = { key: string; label: string; role: string; route: string; count: number };
type Run = { id: string; trigger: string; status: string; started_at: string; finished_at: string | null; result: Record<string, any> };

const STAGE_LABEL: Record<string, string> = {
  ingest: "1. Ambil regulasi dari link aktif", publish: "2. Terbitkan versi", changes: "3. Ringkas perubahan",
  classify: "4. Klasifikasi", applicability: "5. Keberlakuan", obligations: "6. Ekstrak kewajiban",
  risk_control: "7. Usul risiko & kontrol", evidence: "8. Pra-tinjau bukti", assessment: "9. Draf asesmen",
  findings: "10. Gap → temuan → remediasi", report: "11. Draf laporan",
};

export function Autopilot({ ctx }: { ctx: Ctx }) {
  const [gates, reloadG] = useLoad<Gate[]>(() => api("/agent/inbox"), [], ctx.notify);
  const [runs, reloadR] = useLoad<Run[]>(() => api("/agent/runs"), [], ctx.notify);
  const { run, busy } = useAction(ctx.notify, () => { reloadG(); reloadR(); });
  const active = runs?.[0]?.status === "RUNNING";
  useEffect(() => { if (!active) return; const t = setInterval(() => { reloadR(); reloadG(); }, 4000); return () => clearInterval(t); }, [active]);
  const last = runs?.find(r => r.status === "DONE");

  return <>
    <PageHead crumbs="Autopilot" title="Agen AI kepatuhan"
      intro="AI mengerjakan langkah 1–15 secara otomatis. Manusia hanya meninjau titik kendali di bawah (maker-checker tetap berlaku)." />
    <section className="panel">
      <div className="between">
        <div><h2>Jalankan agen</h2><AiBadge /></div>
                <div className="row" style={{ gap: 8 }}>
          <button className="btn primary" disabled={busy || active}
            onClick={() => run(() => api("/agent/run", { body: { stages: ["publish", "changes", "classify", "applicability", "obligations", "risk_control", "evidence", "assessment", "findings", "report"] } }), "Tahap AI dijalankan di latar belakang.")}>
            {active ? <><span className="spinner" aria-hidden="true" /> Agen bekerja…</> : "Jalankan tahap AI"}
          </button>
          <button className="btn" disabled={busy || active}
            onClick={() => run(() => api("/agent/run", { body: {} }), "Agen dijalankan (termasuk tarik dokumen).")}>
            Tarik dokumen + semua tahap
          </button>
        </div>
      </div>
      <p className="small muted">Berjalan otomatis tiap 6 jam (Celery beat). Tahap yang gagal atau LLM mati dilewati tanpa menghentikan tahap lain.</p>
    </section>
    <section className="panel"><h2>Menunggu tinjauan manusia</h2>
      <ul className="list">{(gates || []).filter(g => g.count > 0).map(g =>
        <li key={g.key} className="between"><span><b>{g.count}</b> · {g.label} <span className="small muted">({g.role})</span></span>
          <button className="btn sm" onClick={() => ctx.go(g.route)}>Tinjau</button></li>)}
      </ul>
      {gates && !gates.some(g => g.count > 0) && <p className="small muted">Tidak ada yang menunggu.</p>}
    </section>
    <section className="panel"><h2>Putaran terakhir</h2>
      {!last ? <p className="small muted">Belum ada putaran selesai.</p> : <>
        <p className="small muted">{fmtTime(last.started_at)} → {fmtTime(last.finished_at)} · <Status s={last.status} /></p>
        <ul className="list">{Object.entries(last.result).map(([k, v]) =>
          <li key={k}><b>{STAGE_LABEL[k] || k}</b><div className="small muted">{JSON.stringify(v)}</div></li>)}</ul></>}
    </section>
  </>;
}