import { api } from "../api";
import { GATES } from "../en";
import type { Ctx } from "../ui";
import { Cite, Due, Empty, Note, Nums, PageHead, Panel, Waiting, canSeePageAny, fmtTime, plural, rolesOf, useLoad } from "../ui";

type Gate = { key: string; role: string; route: string; count: number };

/** Work first, then the compliance position. Every figure links to the records behind it (FRD DRR-01). */
export function Beranda({ ctx }: { ctx: Ctx }) {
  const [m, reload, err] = useLoad<any>(() => api("/compliance/dashboard"), [], ctx.notify);
  const [gates] = useLoad<Gate[]>(() => api("/agent/inbox"), [], ctx.notify);
  if (!m) return <Panel flush><Waiting what="compliance position" err={err} retry={reload} /></Panel>;
  const roles = rolesOf(ctx.me), see = (p: string) => canSeePageAny(roles, p);
  const total = m.active_obligations || 0, full = m.with_effective_control, part = m.partial_coverage, none = m.gaps, sev = m.findings_by_severity || {}, res = m.latest_signed_results || {}, ob = m.obligations_by_state || {};
  const todo: [number, string, string, string, string, boolean?][] = [
    ...(m.overdue_actions && see("temuan") ? [[m.overdue_actions, "Overdue remediation actions", "Remind the owners or agree on an extension.", "temuan", "Open findings", true] as [number, string, string, string, string, boolean]] : []),
    ...(gates || []).filter(g => g.count && roles.includes(g.role as any) && see(g.key === "review_evidence" ? "permintaan-bukti" : g.route)).map(g => [g.count, GATES[g.key]?.[0] || g.key, "", g.key === "review_evidence" ? "permintaan-bukti" : g.key === "confirm_label" ? "regulasi" : g.route, GATES[g.key]?.[1] || "Open"] as [number, string, string, string, string]),
    ...(m.review_required && roles.includes("COMPLIANCE_OFFICER") ? [[m.review_required, "Obligations to review again", "The source regulation has changed.", "kewajiban", "Review"] as [number, string, string, string, string]] : []),
  ];
  const link = (to: string, text: string) => see(to) ? <a href={`#/${to}`}>{text}</a> : <>{text}</>;
  return <>
    <PageHead title="What needs your attention" intro={`Position as at ${fmtTime(m.as_at)}. AI drafts (${m.excluded_ai_draft}) are not counted.`} />
    <section className="panel flush">{todo.length ? <ul className="list todo">{todo.map(([n, t, s, r, b, late]) => <li key={t}><span className={`n ${late ? "danger-text" : ""}`}>{n}</span><div className="t"><b>{t}</b>{s && <div className="muted">{s}</div>}</div><button className="btn" onClick={() => ctx.go(r)} aria-label={`${b}: ${t}`}>{b}</button></li>)}</ul>
      : gates ? <Empty title="Nothing is waiting for you">New tasks appear here and in Notifications.</Empty> : <Waiting what="tasks" />}</section>
    {total ? <Panel title={`${full} of ${total} active obligations have a control proven effective`} side={see("kewajiban") && <a href="#/kewajiban">All obligations</a>}>
      <div className="ratio" role="img" aria-label={`${full} proven effective, ${part} not proven yet, ${none} without a control`}><i style={{ flex: full, background: "var(--green)" }} /><i style={{ flex: part, background: "#9db7ec" }} /><i style={{ flex: none, background: "var(--red)" }} /></div>
      <div className="legend">{([[full, "Control proven effective", "var(--green)"], [part, "Control not proven effective yet", "#9db7ec"], [none, "No control", "var(--red)"]] as [number, string, string][]).map(([n, l, c]) => <div key={l}><i style={{ background: c }} /><span><b>{n}</b><span className="muted">{l}</span></span></div>)}</div>
      <p className="small muted">Compliance score {m.compliance_score_percent}% ({m.compliance_score.numerator} of {m.compliance_score.denominator}). A control counts as proven when its latest assessment is effective and signed off.</p></Panel>
      : <Note>There are no active obligations yet. Extract obligations from a published provision to begin.</Note>}
    <Panel title="Compliance position"><div className="quad">
      <div><h3>{link("kewajiban", "Obligations")}</h3><Nums rows={[["Active", ob.ACTIVE ?? 0], ["Waiting for approval", ob.PENDING_APPROVAL ?? 0], ["Review required", ob.REVIEW_REQUIRED ?? 0], ["Without an owner", m.obligations_without_owner ?? 0]]} /></div>
      <div><h3>{link("temuan", "Open findings")}</h3><Nums rows={[["Critical", sev.CRITICAL ?? 0], ["High", sev.HIGH ?? 0], ["Medium", sev.MEDIUM ?? 0], ["Low", sev.LOW ?? 0], ["Risk accepted, not resolved", m.risk_accepted ?? 0]]} /></div>
      <div><h3>{link("asesmen", "Signed-off assessments")}</h3><Nums rows={[["Effective", res.EFFECTIVE ?? 0], ["Partially effective", res.PARTIALLY_EFFECTIVE ?? 0], ["Ineffective", res.INEFFECTIVE ?? 0], ["Waiting for sign-off", m.assessments_pending_signoff ?? 0]]} /></div>
      <div><h3>{link("katalog", "Regulations")}</h3><Nums rows={[["In the corpus", Object.values(m.corpus_by_source || {}).reduce((a: number, b: any) => a + b, 0)], ["Changes not assessed", m.changes_pending_review], [`Changes over the ${m.change_review_sla_days}-day limit`, <span className={m.changes_over_sla ? "danger-text" : ""}>{m.changes_over_sla}</span>], ["Changes waiting for Manager", m.changes_pending_confirmation], ["Status unknown", m.corpus_by_status?.UNKNOWN ?? 0]]} /></div></div></Panel>
    <div className="halves">
      <Panel title="Next deadlines" side={see("tenggat") && <a href="#/tenggat">All deadlines</a>}>{m.upcoming_deadlines.length ? <ul className="list">{m.upcoming_deadlines.slice(0, 5).map((x: any) => <li key={x.action_id}>{see("temuan") ? <a href={`#/temuan/${x.finding_id}`}>{x.description}</a> : <b>{x.description}</b>}<span><Due date={x.due_date} /> · {x.owner}</span></li>)}</ul> : <Empty>No remediation action is due in the next 30 days.</Empty>}</Panel>
      <Panel title="Obligations without a control" side={m.material_gaps.length > 5 && <span className="muted">5 of {m.material_gaps.length}</span>}>{m.material_gaps.length ? <ul className="list">{m.material_gaps.slice(0, 5).map((g: any) => <li key={g.obligation_id}>{see("kewajiban") ? <a href={`#/kewajiban/${g.obligation_id}`}>{g.summary}</a> : <b>{g.summary}</b>}
        <span className="muted">{g.provision_version_id ? <Cite c={g} onOpen={ctx.openCite} /> : `${g.canonical_number} ${g.number_label}`} · {g.owner || "no owner"} · open for {plural(g.age_days, "day")}</span></li>)}</ul> : <Empty>Every active obligation has a control.</Empty>}</Panel></div>
  </>;
}
