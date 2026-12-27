import { api } from "../api";
import type { Ctx } from "../ui";
import { PageHead, Paged, Panel, Table, Waiting, useLoad } from "../ui";
import { RelasiItem } from "./Regulasi";

/** Everything that waits for a legal position, in one place. */
export function AntrianLegal({ ctx }: { ctx: Ctx }) {
  const [q, reload, err] = useLoad<any>(() => api("/compliance/legal-queue"), [], ctx.notify), [rels, reloadRels, rErr] = useLoad<any[]>(() => api("/corpus/relationships"), [], ctx.notify);
  const pending = (rels || []).filter(r => r.state === "PROPOSED");
  const rows = q ? [...q.changes.map((c: any) => ({ id: `c${c.id}`, main: c.question, sub: `${c.document} ${c.versions}, ${c.provision}`, open: () => ctx.go(`perubahan/${c.change_set_id}`), cells: ["Regulatory change"] })),
    ...q.applicability.map((d: any) => ({ id: `d${d.id}`, main: d.question, sub: `${d.document}, version ${d.version_number}`, open: () => ctx.go(`keberlakuan/${d.id}`), cells: ["Applicability"] })),
    ...q.obligations.map((o: any) => ({ id: `o${o.id}`, main: o.question, sub: `${o.citation}: ${o.summary}`, open: () => ctx.go(`kewajiban/${o.id}`), cells: ["Obligation"] }))] : [];
  return <><PageHead title="Legal queue" intro="Questions from the compliance team that wait for your legal position, with a citation." />
    <Panel flush title={q ? `Waiting for a legal position (${rows.length})` : "Waiting for a legal position"}>{q ? <Table head={["Question", "From"]} rows={rows} empty="No question is waiting for you." /> : <Waiting what="legal queue" err={err} retry={reload} />}</Panel>
    <Panel title={`Relations waiting for approval (${pending.length})`} sub="You can add a legal note or ask the analyst for a revision before the Compliance Manager decides.">{rels ? <Paged items={pending} empty="No relation is waiting for approval.">{r => <RelasiItem key={r.id} r={r} provs={[]} ctx={ctx} onDone={reloadRels} />}</Paged> : <Waiting what="relations" err={rErr} retry={reloadRels} />}</Panel></>;
}
