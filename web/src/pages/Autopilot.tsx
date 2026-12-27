import { useEffect } from "react";
import { api } from "../api";
import { GATES } from "../en";
import type { Ctx } from "../ui";
import { AiBadge, Empty, PageHead, Panel, ROLE_LABEL, Status, Waiting, canSeePageAny, fmtTime, rolesOf, useAction, useLoad } from "../ui";

type Gate = { key: string; label: string; role: string; route: string; count: number };
type Run = { id: string; trigger: string; status: string; started_at: string; finished_at: string | null; result: Record<string, any> };
const STAGES: [string, string][] = [["changes", "Summarise regulatory changes"], ["classify", "Suggest classification labels"], ["obligations", "Draft obligations"], ["evidence", "Pre-check evidence"], ["report_narrative", "Draft the report narrative"]];
const OUTCOME: Record<string, string> = { LLM_UNAVAILABLE: "Skipped because the AI service is not available", FAILED: "Failed" };

export function Autopilot({ ctx }: { ctx: Ctx }) {
  const [gates, reloadG, gErr] = useLoad<Gate[]>(() => api("/agent/inbox"), [], ctx.notify), [runs, reloadR] = useLoad<Run[]>(() => api("/agent/runs"), [], ctx.notify);
  const { run, busy } = useAction(ctx.notify, () => { reloadG(); reloadR(); });
  const active = runs?.[0]?.status === "RUNNING", last = runs?.find(r => r.status === "DONE"), roles = rolesOf(ctx.me);
  useEffect(() => { if (!active) return; const t = setInterval(() => { reloadR(); reloadG(); }, 4000); return () => clearInterval(t); }, [active]);
  const canRun = roles.some(x => ["REGULATORY_ANALYST", "SYSTEM_ADMINISTRATOR"].includes(x)), open = (gates || []).filter(g => g.count > 0);
  return <>
    <PageHead title="AI assistance" intro="AI prepares summaries, suggestions, and drafts. People make every decision, from publishing a regulation to closing a finding.">
      {canRun && <button className="btn primary" disabled={busy || active} onClick={() => run(() => api("/agent/run", { body: {} }), "The AI assistant is running in the background.")}>{active ? <><span className="spin" aria-hidden="true" />Running…</> : "Run now"}</button>}</PageHead>
    <Panel flush title="Waiting for a person">{!gates ? <Waiting what="tasks" err={gErr} retry={reloadG} /> : open.length ? <ul className="list todo">{open.map(g => { const [t, b] = GATES[g.key] || [g.key, "Open"], to = g.key === "review_evidence" ? "permintaan-bukti" : g.key === "confirm_label" ? "regulasi" : g.route; return <li key={g.key}><span className="n">{g.count}</span><div className="t"><b>{t}</b><div className="muted">For the {ROLE_LABEL[g.role as keyof typeof ROLE_LABEL]}</div></div>{canSeePageAny(roles, to) && <button className="btn" onClick={() => ctx.go(to)} aria-label={`${b}: ${t}`}>{b}</button>}</li>; })}</ul> : <Empty>Nothing is waiting.</Empty>}</Panel>
    <Panel title="Last run" sub={last ? `${fmtTime(last.started_at)} to ${fmtTime(last.finished_at)}` : undefined} side={last && <Status s={last.status} />}><AiBadge text="Every result stays a draft until a person validates it. The label cannot be removed." />
      <ol className="list">{STAGES.map(([k, l]) => { const v = last?.result[k]; return <li key={k}><b>{l}</b>{last && <span className="muted">{OUTCOME[v?.status] || Object.entries(v || {}).filter(([, x]) => typeof x === "number").map(([key, x]) => `${key.replace(/_/g, " ")}: ${x}`).join(", ") || "Nothing new to do"}</span>}</li>; })}</ol>
      <p className="small muted">{last ? "" : "There is no completed run yet. "}The assistant runs by itself only when the administrator enables it.</p></Panel>
  </>;
}
