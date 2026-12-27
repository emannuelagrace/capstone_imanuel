import { api } from "../api";
import type { Ctx } from "../ui";
import { Due, Empty, Kpi, Nums, PageHead, Panel, Sev, Table, Waiting, fmtDate, fmtTime, plural, useLoad } from "../ui";

type Posture = {
  as_at: string; basis: string;
  kpis: { active_obligations: number; regulations_in_force: number; effective_percent: number; effective_count: number; open_findings: number; overdue_findings: number; reports_issued: number; last_report: { id: string; title: string; issued_at: string } | null };
  by_area: { area: string; obligations: number; effective: number; effective_percent: number; open_findings: number }[];
  new_regulations: { document_id: string; canonical_number: string; title_id: string; issuer: string; version_number: number; effective_date: string }[];
  severity: Record<string, number>; coverage: { gaps: number; partial: number; controls_without_owner: number; excluded_ai_draft: number };
  critical_findings: { finding_id: string; title: string; severity: string; state: string; owner: string | null; target_closure_date: string | null; overdue: boolean; canonical_number: string; number_label: string; provision_version_id: string }[];
  material_gaps: { obligation_id: string; summary: string; owner: string | null; canonical_number: string; number_label: string; provision_version_id: string; age_days: number }[];
  deadlines: { action_id: string; finding_id: string; description: string; due_date: string; state: string; owner: string | null; severity: string; overdue: boolean }[];
  overdue_actions: number; changes: { pending_review: number; over_sla: number; sla_days: number };
};
type Trend = { months: { month: string; findings_opened: number; assessments_signed: number; assessments_effective: number; effective_percent: number }[]; note: string };
const month = (m: string) => new Date(m + "-01T00:00:00").toLocaleDateString("en-GB", { month: "long", year: "numeric" });

function TrendChart({ t }: { t: Trend }) {
  const max = Math.max(1, ...t.months.flatMap(m => [m.findings_opened, m.assessments_effective])), W = 640, H = 190, slot = W / t.months.length, bw = Math.min(28, slot / 3.4), h = (v: number) => (v / max) * (H - 60);
  return <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="New findings and effective assessments per month; the table below holds the same figures" style={{ width: "100%", maxWidth: 760 }}>
    <line x1="0" x2={W} y1={H - 30} y2={H - 30} stroke="#dbe2ee" />{t.months.map((m, i) => { const x = slot * i + slot / 2; return <g key={m.month} fontSize="14" textAnchor="middle" fill="#0b2545">
      {([[m.findings_opened, x - bw / 2 - 2, "#b42318"], [m.assessments_effective, x + bw / 2 + 2, "#067647"]] as [number, number, string][]).map(([v, cx, c]) => <g key={c}><rect x={cx - bw / 2} width={bw} y={H - 30 - h(v)} height={h(v)} rx="3" fill={c} /><text x={cx} y={H - 37 - h(v)}>{v}</text></g>)}<text x={x} y={H - 8} fill="#4a5c74">{month(m.month).slice(0, 3)}</text></g>; })}</svg>;
}

export function Postur({ ctx }: { ctx: Ctx }) {
  const [p, reload, err] = useLoad<Posture>(() => api("/compliance/executive/posture"), [], ctx.notify), [t, again, tErr] = useLoad<Trend>(() => api("/compliance/executive/trend"), [], ctx.notify);
  if (!p) return <Panel flush><Waiting what="compliance position" err={err} retry={reload} /></Panel>;
  const k = p.kpis, last = k.last_report, rep = last ? `laporan/${last.id}` : "laporan";
  const cite = (x: { provision_version_id: string; canonical_number: string; number_label: string }) => <button className="cite" onClick={() => ctx.openCite(x.provision_version_id)}>{x.canonical_number} {x.number_label}</button>;
  const owner = (o: string | null) => o || <span className="st red">No owner</span>;
  return <>
    <PageHead title="Compliance position" intro={`Position as at ${fmtTime(p.as_at)}. Every figure can be traced to its source provision. AI drafts (${p.coverage.excluded_ai_draft}) are not counted.`}><a className="btn primary" href={`#/${rep}`}>{last ? "Open the latest report" : "Open reports"}</a></PageHead>
    <div className="kpis"><Kpi label="Active obligations" value={k.active_obligations} note={`from ${plural(k.regulations_in_force, "published regulation")}`} to={rep} /><Kpi label="Controls proven effective" value={`${k.effective_percent}%`} note={`${k.effective_count} of ${k.active_obligations} obligations`} to={rep} />
      <Kpi label="Open findings" value={k.open_findings} note={`${k.overdue_findings} past the target date`} to={rep} /><Kpi label="Issued reports" value={k.reports_issued} note={last ? `Latest: ${last.title}` : k.reports_issued ? "Withdrawn or replaced since" : "None yet"} to={rep} /></div>
    <Panel flush title="Open critical and high findings"><Table head={["Finding", "Severity", "Source provision", "Owner", "Target date"]} empty="No critical or high finding is open." rows={p.critical_findings.map(f => ({ id: f.finding_id, main: f.title, cells: [<Sev s={f.severity} />, cite(f), owner(f.owner), <Due date={f.target_closure_date} />] }))} /></Panel>
    <Panel flush title="Obligations without a control" sub={`${p.coverage.gaps} active obligations have no control${p.coverage.partial ? `, and ${p.coverage.partial} have a control that is not proven effective yet` : ""}.`}><Table size={6} head={["Obligation", "Source provision", "Owner", "Open for"]} empty="Every active obligation has a control." rows={p.material_gaps.map(g => ({ id: g.obligation_id, main: g.summary, cells: [cite(g), owner(g.owner), plural(g.age_days, "day")] }))} />
      {p.coverage.gaps > p.material_gaps.length && <p className="pager">The {p.material_gaps.length} oldest of {p.coverage.gaps} are shown.</p>}</Panel>
    <div className="halves"><Panel title="Open findings by severity"><Nums rows={["CRITICAL", "HIGH", "MEDIUM", "LOW"].map(s => [<Sev s={s} />, p.severity[s] ?? 0])} /><p className="muted">{plural(p.overdue_actions, "remediation action")} overdue.</p></Panel>
      <Panel title="Regulatory changes"><Nums rows={[["Waiting for assessment", p.changes.pending_review], [`Over the ${p.changes.sla_days}-day limit`, <span className={p.changes.over_sla ? "danger-text" : ""}>{p.changes.over_sla}</span>], ["Controls without an owner", p.coverage.controls_without_owner]]} /></Panel></div>
    <Panel title="Last six months" sub={<>Left bar: new findings. Right bar: assessments signed off as effective.</>}>{!t ? <Waiting what="trend" err={tErr} retry={again} /> : t.months.some(m => m.findings_opened || m.assessments_signed) ? <><TrendChart t={t} />
      <details><summary>Show the figures</summary><div className="scroll"><table className="table"><thead><tr><th scope="col">Month</th><th scope="col">New findings</th><th scope="col">Effective assessments</th><th scope="col">Controls effective at month end</th></tr></thead><tbody>{t.months.map(m => <tr key={m.month}><td>{month(m.month)}</td><td data-l="New findings">{m.findings_opened}</td><td data-l="Effective assessments">{m.assessments_effective}</td><td data-l="Controls effective">{m.effective_percent}%</td></tr>)}</tbody></table></div></details>
      <p className="small muted">Percentages are recalculated from assessments signed off by each month end, against today's active obligations.</p></> : <Empty>There were no findings or assessments in this period.</Empty>}</Panel>
    <Panel flush title="Compliance by area" sub="Share of obligations with a control proven effective."><Table head={["Area", "Obligations", "Proven effective", "Open findings"]} empty="No active obligation has a confirmed theme label yet." rows={p.by_area.map(a => ({ id: a.area, main: a.area, cells: [a.obligations, <><div>{a.effective} of {a.obligations} ({a.effective_percent}%)</div><div className="bar" aria-hidden="true"><i style={{ width: `${a.effective_percent}%` }} /></div></>, a.open_findings] }))} /></Panel>
    <div className="halves"><Panel title="Next remediation deadlines">{p.deadlines.length ? <ul className="list">{p.deadlines.map(d => <li key={d.action_id}><b>{d.description}</b><span><Due date={d.due_date} /> · {d.owner || "no owner"}</span></li>)}</ul> : <Empty>Nothing is due in the next 30 days.</Empty>}</Panel>
      <Panel title="Recently published regulations">{p.new_regulations.length ? <ul className="list">{p.new_regulations.map(r => <li key={`${r.document_id}-${r.version_number}`}><a href={`#/peraturan/${r.document_id}`}>{r.canonical_number}</a><span lang="id">{r.title_id}</span><span className="small muted">Version {r.version_number}, in effect from {fmtDate(r.effective_date)}</span></li>)}</ul> : <Empty>No regulation has been published yet.</Empty>}</Panel></div>
  </>;
}
