import { useState } from "react";
import { api, download } from "../api";
import type { Ctx } from "../ui";
import { Empty, PageHead, Status, fmtDate, fmtTime, useAction, useLoad } from "../ui";

const TABS: [string, string][] = [
  ["trace", "Ketertelusuran"],
  ["evidence", "Bukti & Integritas"],
  ["complete", "Kelengkapan Jejak Audit"],
  ["governance", "Tata Kelola & Log AI"],
];
const STATUS_TONE: Record<string, string> = { PASS: "green", WARN: "amber", FAIL: "red" };

export function Auditor({ ctx }: { ctx: Ctx }) {
  const [tab, setTab] = useState("trace");
  const [ov] = useLoad<any>(() => api("/compliance/auditor/overview"), [], ctx.notify);
  return <>
    <PageHead crumbs="Laporan & Audit" title="Ruang kerja auditor"
      intro="Telusuri rantai pasal → kewajiban → kontrol → bukti → temuan → laporan ke dua arah, verifikasi integritas bukti, dan periksa kelengkapan jejak audit serta tata kelola AI. Akses hanya baca.">
      <button className="btn" onClick={() => download("/audit/export", "rcip_audit_trail.csv").catch(e => ctx.notify("error", e.message))}>Ekspor jejak audit (CSV)</button>
    </PageHead>
    {ov && <div className="kpi-grid">
      <div className="kpi"><span className="kpi-label">Event audit</span><b className="kpi-value">{ov.audit_events}</b><span className="kpi-note">{ov.audit_events_30d} dalam 30 hari</span></div>
      <div className="kpi"><span className="kpi-label">Persetujuan maker-checker</span><b className="kpi-value">{ov.approvals}</b><span className="kpi-note">{ov.obligations_active} kewajiban aktif</span></div>
      <div className="kpi"><span className="kpi-label">Bukti</span><b className="kpi-value">{Object.values(ov.evidence_by_state as Record<string, number>).reduce((a, b) => a + b, 0)}</b>
        <span className="kpi-note">{Object.entries(ov.evidence_by_state).map(([k, v]) => `${k} ${v}`).join(" · ") || "—"}</span></div>
      <div className="kpi"><span className="kpi-label">Panggilan AI</span><b className="kpi-value">{ov.ai_calls}</b><span className="kpi-note">{ov.ai_calls_low_grounding} gagal skema/grounding</span></div>
    </div>}
    <div className="tabs" role="tablist">{TABS.map(([k, l]) => <button key={k} role="tab" className={tab === k ? "on" : ""} onClick={() => setTab(k)}>{l}</button>)}</div>
    {tab === "trace" && <Trace ctx={ctx} />}
    {tab === "evidence" && <EvidenceTab ctx={ctx} />}
    {tab === "complete" && <Completeness ctx={ctx} />}
    {tab === "governance" && <GovernanceTab ctx={ctx} />}
  </>;
}

function Trace({ ctx }: { ctx: Ctx }) {
  const [reports] = useLoad<any[]>(() => api("/compliance/auditor/reports"), [], ctx.notify);
  const [rid, setRid] = useState("");
  const [rt, setRt] = useState<any>(null);
  const [obs] = useLoad<any[]>(() => api("/compliance/obligations"), [], ctx.notify);
  const [pv, setPv] = useState<any>(null);
  const [searchOb, setSearchOb] = useState("");
  const rep = useAction(ctx.notify);
  const fwd = useAction(ctx.notify);

  const filteredObs = (obs || []).filter((o: any) => {
    if (!searchOb.trim()) return true;
    const kw = searchOb.toLowerCase();
    return (o.summary || "").toLowerCase().includes(kw) ||
           (o.citation?.canonical_number || "").toLowerCase().includes(kw) ||
           (o.citation?.number_label || "").toLowerCase().includes(kw);
  });

  return <div className="cols-even">
    <section className="panel">
      <header><div><h2>Laporan → pasal sumber</h2><p>Arah mundur: setiap butir laporan diresolusi ke versi peraturan terbit.</p></div></header>
      <div className="row"><select className="grow" value={rid} onChange={e => setRid(e.target.value)} aria-label="Pilih laporan">
        <option value="">Pilih laporan…</option>{(reports || []).map(r => <option key={r.id} value={r.id}>{r.title} · {r.state}</option>)}</select>
        <button className="btn primary" disabled={!rid || rep.busy} onClick={() => rep.run(async () => setRt(await api(`/compliance/auditor/trace/report/${rid}`)))}>Telusuri</button></div>
      {rt && <>
        <p className="small" style={{ marginTop: 12 }}><b>{rt.total}</b> butir · <span style={{ color: rt.unresolved ? "var(--red)" : "var(--green)" }}>{rt.unresolved} tidak terresolusi</span> · penanda keterlacakan laporan: {rt.traceability_flag ? "terverifikasi" : "tidak ada"}</p>
        <div className="tablewrap"><table className="data"><thead><tr><th>Butir</th><th>Pasal sumber</th><th>Versi</th><th>Status</th></tr></thead>
          <tbody>{rt.items.map((i: any) => <tr key={i.obligation_id}>
            <td className="small">{(i.summary || "").slice(0, 80)}<div className="muted">{i.coverage}</div></td>
            <td>{i.provision_version_id ? <button className="cite" onClick={() => ctx.openCite(i.provision_version_id)}>{i.canonical_number} {i.number_label}</button> : "—"}</td>
            <td className="small">v{i.version_number ?? "?"}<div className="muted">{fmtDate(i.effective_date)}</div></td>
            <td><span className={`badge ${i.resolved ? "green" : "red"}`}>{i.resolved ? "terresolusi" : i.version_state}</span></td></tr>)}</tbody></table></div></>}
    </section>
    <section className="panel">
      <header><div><h2>Pasal → status kepatuhan</h2><p>Arah maju: dari kewajiban ke persetujuan, kontrol, asesmen, bukti, dan temuan.</p></div></header>
      <div className="row" style={{ marginBottom: 12 }}>
        <input className="grow" value={searchOb} onChange={e => setSearchOb(e.target.value)} placeholder="Cari nomor peraturan, pasal, atau ringkasan kewajiban…" aria-label="Cari kewajiban" />
      </div>
      {filteredObs.length ? <ul className="list">{filteredObs.slice(0, 50).map((o: any) => <li key={o.id} className="between small">
        <span>{(o.summary || "").slice(0, 75)}<div className="muted">{o.citation.canonical_number} {o.citation.number_label}</div></span>
        <button className="btn sm" disabled={fwd.busy} onClick={() => fwd.run(async () => setPv(await api(`/compliance/auditor/trace/provision/${o.citation.provision_version_id}`)))}>Telusuri</button></li>)}</ul> : <Empty>Tidak ada kewajiban yang cocok.</Empty>}
      {pv && <div className="verbatim" style={{ marginTop: 12 }}>
        <div className="between"><b>{pv.citation.document.canonical_number} — {pv.citation.number_label}</b><span className={`badge ${pv.status === "EFFECTIVE" ? "green" : pv.status === "NO_CONTROL" ? "red" : "amber"}`}>{pv.status}</span></div>
        {pv.obligations.map((c: any) => <div key={c.obligation.id} className="small" style={{ marginTop: 8 }}>
          <b>{c.obligation.summary}</b> <Status s={c.obligation.state} />
          <div className="muted">pemilik {c.obligation.owner || "—"} · validator {c.obligation.validator || "—"} · penyetuju {c.obligation.approver || "—"}{c.obligation.derived_from_ai ? " · draf AI" : ""}</div>
          {c.approvals.map((a: any, i: number) => <div key={i} className="muted">titik {a.control_point}: {a.outcome} oleh {a.checker} (maker {a.maker}) · {fmtTime(a.decided_at)}</div>)}
          {c.controls.map((k: any) => <div key={k.id}>Kontrol <b>{k.title}</b> ({k.owner || "tanpa pemilik"}): {k.latest_assessment ? `${k.latest_assessment.state} · desain ${k.latest_assessment.design_result || "—"} · operasi ${k.latest_assessment.operating_result || "—"}` : "belum diasesmen"} · bukti {k.evidence.accepted}/{k.evidence.total} diterima</div>)}
          {c.findings.map((f: any) => <div key={f.id}>Temuan {f.severity}: {f.title} — {f.state} ({f.actions.length} tindakan)</div>)}
        </div>)}
        {!pv.obligations.length && <p className="small muted">Pasal ini belum melahirkan kewajiban.</p>}
      </div>}
    </section>
  </div>;
}

function EvidenceTab({ ctx }: { ctx: Ctx }) {
  const [f, setF] = useState({ state: "", q: "" });
  const [applied, setApplied] = useState(f);
  const qs = new URLSearchParams(Object.entries(applied).filter(([, v]) => v)).toString();
  const [rows] = useLoad<any[]>(() => api(`/compliance/auditor/evidence?${qs}`), [qs], ctx.notify);
  const [res, setRes] = useState<Record<string, any>>({});
  const { run, busy } = useAction(ctx.notify);
  return <section className="panel">
    <div className="row"><select value={f.state} onChange={e => setF({ ...f, state: e.target.value })} aria-label="Status bukti">
      {["", "SUBMITTED", "ACCEPTED", "REJECTED"].map(s => <option key={s} value={s}>{s || "Semua status"}</option>)}</select>
      <input className="grow" value={f.q} onChange={e => setF({ ...f, q: e.target.value })} placeholder="Cari nama berkas, keterangan, kontrol" />
      <button className="btn primary" onClick={() => setApplied(f)}>Terapkan</button></div>
    {rows?.length ? <div className="tablewrap" style={{ marginTop: 12 }}><table className="data">
      <thead><tr><th>Berkas</th><th>Kontrol / tindakan</th><th>Pasal yang didukung</th><th>Peninjauan</th><th>Integritas</th></tr></thead>
      <tbody>{rows.map(e => <tr key={e.id}>
        <td><b>{e.filename}</b><div className="small muted">{e.uploaded_by} · {fmtTime(e.uploaded_at)} · {e.size_bytes ?? "?"} B</div><div className="small muted mono">{e.sha256.slice(0, 16)}…</div></td>
        <td className="small">{e.control_title || e.action_description || "—"}</td>
        <td className="small">{e.provisions || "—"}</td>
        <td><Status s={e.state} /><div className="small muted">{e.reviewed_by ? `${e.reviewed_by} · ${fmtTime(e.reviewed_at)}` : "belum ditinjau"}</div>{e.review_rationale && <div className="small">{e.review_rationale}</div>}</td>
        <td>{res[e.id] ? <span className={`badge ${res[e.id].result === "MATCH" ? "green" : "red"}`}>{res[e.id].result}</span> :
          <button className="btn sm" disabled={busy} onClick={() => run(async () => { const r = await api(`/compliance/auditor/evidence/${e.id}/verify`, { method: "POST" }); setRes(x => ({ ...x, [e.id]: r })); })}>Verifikasi hash</button>}</td>
      </tr>)}</tbody></table></div> : <Empty>Tidak ada bukti untuk saringan ini.</Empty>}
  </section>;
}

function Completeness({ ctx }: { ctx: Ctx }) {
  const [d, setD] = useState<any>(null);
  const { run, busy } = useAction(ctx.notify);
  return <section className="panel">
    <header><div><h2>Pemeriksaan kelengkapan jejak audit</h2><p>Menguji bahwa setiap keputusan penting punya persetujuan, pemisahan tugas, dan event audit.</p></div>
      <button className="btn primary" disabled={busy} onClick={() => run(async () => setD(await api("/compliance/auditor/completeness")))}>{d ? "Jalankan ulang" : "Jalankan pemeriksaan"}</button></header>
    {!d ? <Empty>Belum dijalankan. Hasil pemeriksaan juga tercatat di jejak audit.</Empty> : <>
      <p className="small">Diperiksa {fmtTime(d.checked_at)} · lulus {d.summary.PASS} · peringatan {d.summary.WARN} · gagal {d.summary.FAIL} · kelengkapan {d.completeness_percent}%</p>
      <ul className="list">{d.checks.map((c: any) => <li key={c.code}>
        <div className="between"><b className="small">{c.title}</b><span className={`badge ${STATUS_TONE[c.status]}`}>{c.status}{c.count ? ` · ${c.count}` : ""}</span></div>
        {c.count > 0 && <div className="small muted">{c.hint}
          <ul>{c.samples.map((s: any) => <li key={s.ref} className="mono">{s.ref.slice(0, 8)} — {s.label}</li>)}</ul></div>}
      </li>)}</ul></>}
  </section>;
}

function GovernanceTab({ ctx }: { ctx: Ctx }) {
  const [onlyFlagged, setOnlyFlagged] = useState(false);
  const [aiLogs] = useLoad<any[]>(() => api(`/compliance/auditor/ai-logs?only_flagged=${onlyFlagged}`), [onlyFlagged], ctx.notify);
  const [gov] = useLoad<any>(() => api("/compliance/auditor/governance-logs"), [], ctx.notify);
  const [selectedAi, setSelectedAi] = useState<any>(null);

  return <div className="stack">
    <section className="panel">
      <header>
        <div>
          <h2>Log Eksekusi AI &amp; Human-in-the-Loop</h2>
          <p>Audit prompt, model, validasi skema, grounding sitasi, dan tinjauan manusia atas keluaran AI. Klik baris untuk inspeksi prompt &amp; respons.</p>
        </div>
        <label className="row small" style={{ cursor: "pointer" }}>
          <input type="checkbox" checked={onlyFlagged} onChange={e => setOnlyFlagged(e.target.checked)} />
          Hanya tampilkan yang bermasalah / ditinjau manusia
        </label>
      </header>
      {aiLogs?.length ? <div className="tablewrap"><table className="data">
        <thead><tr><th>Template &amp; Model</th><th>Pengguna &amp; Waktu</th><th>Validasi Skema &amp; Sitasi</th><th>Confidence</th><th>Tinjauan Manusia</th></tr></thead>
        <tbody>{aiLogs.map((l: any) => <tr key={l.id} className="clickable" onClick={() => setSelectedAi(l)}>
          <td className="small"><b>{l.template_name}</b> <span className="muted">v{l.template_version}</span><div className="muted mono">{l.model_id}</div></td>
          <td className="small">{l.triggered_by || "system"}<div className="muted">{fmtTime(l.created_at)}</div></td>
          <td className="small">
            <span className={`badge ${l.schema_valid ? "green" : "red"}`}>{l.schema_valid ? "Skema OK" : "Skema Gagal"}</span>{" "}
            <span className={`badge ${l.grounding_passed ? "green" : "amber"}`}>{l.grounding_passed ? "Sitasi OK" : "Low Grounding"}</span>
          </td>
          <td className="small mono">{l.confidence != null ? `${Math.round(Number(l.confidence) * 100)}%` : "—"}</td>
          <td className="small">
            {l.review_state ? (
              <><span className={`badge ${l.review_state === "COMPLETED" ? "teal" : "amber"}`}>{l.review_verdict || l.review_state}</span>
              {l.reviewed_by && <div className="muted">oleh {l.reviewed_by}</div>}</>
            ) : <span className="muted">—</span>}
          </td>
        </tr>)}</tbody>
      </table></div> : <Empty>Belum ada log panggilan AI yang tercatat.</Empty>}
    </section>

    <div className="cols-even">
      <section className="panel">
        <header><div><h2>Riwayat Persetujuan Maker-Checker</h2><p>Jejak pemisahan tugas pembuat, penyunting terakhir, dan penyetuju.</p></div></header>
        {gov?.approvals?.length ? <div className="tablewrap"><table className="data">
          <thead><tr><th>Titik &amp; Objek</th><th>Maker / Checker</th><th>Keputusan</th></tr></thead>
          <tbody>{gov.approvals.slice(0, 30).map((a: any) => <tr key={a.id}>
            <td className="small"><b>Titik #{a.control_point}</b> · {a.object_type}<div className="muted mono">{a.object_id.slice(0, 8)}</div></td>
            <td className="small">Maker: {a.maker || "—"}<div className="muted">Checker: <b>{a.checker || "—"}</b></div></td>
            <td className="small"><span className={`badge ${a.outcome === "APPROVED" ? "green" : "red"}`}>{a.outcome}</span><div className="muted">{fmtTime(a.decided_at)}</div></td>
          </tr>)}</tbody>
        </table></div> : <Empty>Belum ada catatan persetujuan.</Empty>}
      </section>

      <section className="panel">
        <header><div><h2>Log Aktivitas &amp; Akses Dokumen Terkini</h2><p>Rekaman peristiwa sistem dan akses bukti/dokumen terbaru.</p></div></header>
        {gov?.events?.length ? <div className="tablewrap"><table className="data">
          <thead><tr><th>Aksi</th><th>Aktor &amp; Objek</th><th>Waktu</th></tr></thead>
          <tbody>{gov.events.slice(0, 30).map((ev: any) => <tr key={ev.id}>
            <td className="small mono"><b>{ev.action}</b></td>
            <td className="small">{ev.actor || ev.actor_type}<div className="muted">{ev.object_type} {ev.object_id ? `(${ev.object_id.slice(0, 8)})` : ""}</div></td>
            <td className="small muted">{fmtTime(ev.occurred_at)}</td>
          </tr>)}</tbody>
        </table></div> : <Empty>Belum ada event audit.</Empty>}
      </section>
    </div>

    {selectedAi && <div className="modal" onClick={() => setSelectedAi(null)}>
      <div onClick={e => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Detail Audit AI">
        <div className="crumbs">{selectedAi.model_id} · {fmtTime(selectedAi.created_at)}</div>
        <h2>Audit Eksekusi AI: {selectedAi.template_name} (v{selectedAi.template_version})</h2>
        <p className="small muted">Dipicu oleh: <b>{selectedAi.triggered_by || "system"}</b> · Status sajian: {selectedAi.presented_state || "—"}</p>
        <h4 className="small" style={{ marginTop: 14 }}>Prompt Terkirim:</h4>
        <pre className="answer small" style={{ background: "var(--surface)", padding: 12, borderRadius: 8, maxHeight: 180, overflow: "auto" }}>{selectedAi.prompt_rendered}</pre>
        <h4 className="small" style={{ marginTop: 14 }}>Raw Response AI:</h4>
        <pre className="answer small" style={{ background: "var(--surface)", padding: 12, borderRadius: 8, maxHeight: 180, overflow: "auto" }}>{selectedAi.raw_response || "—"}</pre>
        {selectedAi.corrected_text && <>
          <h4 className="small" style={{ marginTop: 14, color: "var(--teal)" }}>Koreksi Manusia ({selectedAi.reviewed_by}):</h4>
          <div className="verbatim small">{selectedAi.corrected_text}</div>
        </>}
        <div style={{ marginTop: 16 }}><button className="btn primary" onClick={() => setSelectedAi(null)}>Tutup</button></div>
      </div>
    </div>}
  </div>;
}