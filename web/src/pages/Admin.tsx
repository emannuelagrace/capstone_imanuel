import { useState } from "react";
import { api } from "../api";
import type { Role, User } from "../types";
import type { Ctx } from "../ui";
import { Empty, PageHead, ROLE_LABEL, can, fmtTime, useAction, useLoad } from "../ui";
import { TaxonomyPanel } from "./AdminTaxonomy";

const ROLES = Object.keys(ROLE_LABEL) as Role[];
const emptyNew = { username: "", email: "", password: "", roles: ["REGULATORY_ANALYST"] as Role[], justification: "Pembuatan akun baru" };

export function Admin({ ctx }: { ctx: Ctx }) {
  const userRoles = ctx.me.roles?.length ? ctx.me.roles : [ctx.me.role];
  const isAdmin = userRoles.includes("SYSTEM_ADMINISTRATOR");
  const [cfg, reload] = useLoad<any[]>(() => api("/config"), [], ctx.notify);
  const [users, reloadUsers] = useLoad<(User & { is_active: boolean; email: string })[]>(() => userRoles.some(r => can(r, "user_admin_read")) ? api("/admin/users") : Promise.resolve([]), [], ctx.notify);
  const [nu, setNu] = useState(emptyNew);
  const userAct = useAction(ctx.notify, reloadUsers);
  const canMetrics = userRoles.some(r => ["SYSTEM_ADMINISTRATOR", "INTERNAL_AUDITOR"].includes(r));
  const [metrics] = useLoad<any>(() => canMetrics ? api("/metrics") : Promise.resolve(null), [], ctx.notify);
  const [jobs, reloadJobs] = useLoad<any>(() => canMetrics ? api("/admin/jobs") : Promise.resolve(null), [], ctx.notify);
  const [edit, setEdit] = useState<Record<string, { value: string; why: string }>>({});
  const [userEdits, setUserEdits] = useState<Record<string, { roles: Role[]; justification: string }>>({});
  const { run, busy } = useAction(ctx.notify, reload);
  const admin = isAdmin;
  const toggle = (arr: Role[], role: Role) => arr.includes(role) ? arr.filter(x => x !== role) : [...arr, role];
  return <>
    <PageHead crumbs="Laporan & Audit" title="Administrasi" intro="Kelola pengguna dan peran, konfigurasi runtime, serta kesehatan job sistem. Setiap perubahan administratif wajib memiliki justifikasi dan jejak audit." />
    <section className="panel"><h2>Konfigurasi</h2>
      {cfg?.length ? <div className="tablewrap"><table className="data"><thead><tr><th>Parameter</th><th>Nilai</th><th>Batas</th><th>Terakhir diubah</th>{admin && <th>Ubah</th>}</tr></thead>
        <tbody>{cfg.map(c => <tr key={c.key}><td><b>{c.key}</b><div className="small muted">{c.description}</div></td><td>{c.value}{c.value !== c.default && <div className="small muted">bawaan {c.default}</div>}</td>
          <td className="small">{c.min} – {c.max}</td><td className="small">{c.updated_by ? `${c.updated_by} · ${fmtTime(c.updated_at)}` : "—"}</td>
          {admin && <td><div className="row" style={{ flexWrap: "nowrap" }}>
            <input style={{ width: 80 }} type="number" step="any" value={edit[c.key]?.value ?? ""} placeholder={String(c.value)} onChange={e => setEdit({ ...edit, [c.key]: { value: e.target.value, why: edit[c.key]?.why || "" } })} />
            <input style={{ width: 160 }} value={edit[c.key]?.why ?? ""} placeholder="Justifikasi" onChange={e => setEdit({ ...edit, [c.key]: { value: edit[c.key]?.value || "", why: e.target.value } })} />
            <button className="btn sm" disabled={busy || !edit[c.key]?.value || !edit[c.key]?.why.trim()} onClick={() => run(async () => { await api(`/config/${c.key}`, { method: "PUT", body: { value: Number(edit[c.key].value), justification: edit[c.key].why } }); setEdit({ ...edit, [c.key]: { value: "", why: "" } }); }, `${c.key} diperbarui.`)}>Simpan</button></div></td>}</tr>)}</tbody></table></div> : <Empty>Belum ada konfigurasi.</Empty>}
      {!admin && <p className="hint">Hanya Administrator Sistem yang dapat mengubah parameter.</p>}
    </section>
    <section className="panel"><h2>Pengguna & penetapan peran</h2>
      {(users || []).length ? <div className="tablewrap"><table className="data"><thead><tr><th>Pengguna</th><th>Peran aktif</th><th>Status</th>{admin && <th>Ubah peran</th>}</tr></thead><tbody>
        {(users || []).map(u => { const current = u.roles || [u.role]; const draft = userEdits[u.id] || { roles: current, justification: "" }; return <tr key={u.id}>
          <td><b>{u.username}</b><div className="small muted">{u.email}</div></td>
          <td>{current.map(r => ROLE_LABEL[r]).join(", ")}</td><td>{u.is_active ? "Aktif" : "Nonaktif"}</td>
          {admin && <td><div className="form">{u.id !== ctx.me.user_id && <><div className="row" style={{ flexWrap: "wrap" }}>{ROLES.map(role => <label key={role} className="small"><input type="checkbox" checked={draft.roles.includes(role)} onChange={() => setUserEdits({ ...userEdits, [u.id]: { ...draft, roles: toggle(draft.roles, role) } })} /> {ROLE_LABEL[role]}</label>)}</div>
            <input value={draft.justification} placeholder="Justifikasi perubahan peran" onChange={e => setUserEdits({ ...userEdits, [u.id]: { ...draft, justification: e.target.value } })} />
            <button className="btn sm" disabled={userAct.busy || !draft.roles.length || !draft.justification.trim() || JSON.stringify([...draft.roles].sort()) === JSON.stringify([...current].sort())} onClick={() => userAct.run(async () => { await api(`/admin/users/${u.id}`, { method: "PATCH", body: { roles: draft.roles, justification: draft.justification } }); setUserEdits({ ...userEdits, [u.id]: { roles: draft.roles, justification: "" } }); }, "Peran pengguna diperbarui.")}>Simpan peran</button></>}
            {u.id !== ctx.me.user_id && <button className="btn sm ghost" disabled={userAct.busy} onClick={() => { const reason = window.prompt(u.is_active ? "Alasan menonaktifkan akun:" : "Alasan mengaktifkan akun:"); if (reason?.trim()) userAct.run(() => api(`/admin/users/${u.id}`, { method: "PATCH", body: { is_active: !u.is_active, justification: reason } }), u.is_active ? "Akun dinonaktifkan; objek tanpa pemilik dicatat." : "Akun diaktifkan."); }}>{u.is_active ? "Nonaktifkan" : "Aktifkan"}</button>}</div></td>}
        </tr>; })}
      </tbody></table></div> : <Empty>Belum ada pengguna.</Empty>}
      {admin && <div className="form" style={{ marginTop: 16 }}><h3>Tambah pengguna</h3>
        <input placeholder="Username" value={nu.username} onChange={e => setNu({ ...nu, username: e.target.value })} />
        <input placeholder="Email" value={nu.email} onChange={e => setNu({ ...nu, email: e.target.value })} />
        <input type="password" placeholder="Password (min. 8 karakter)" value={nu.password} onChange={e => setNu({ ...nu, password: e.target.value })} />
        <div className="row" style={{ flexWrap: "wrap" }}>{ROLES.map(role => <label key={role} className="small"><input type="checkbox" checked={nu.roles.includes(role)} onChange={() => setNu({ ...nu, roles: toggle(nu.roles, role) })} /> {ROLE_LABEL[role]}</label>)}</div>
        <input value={nu.justification} placeholder="Justifikasi pembuatan akun" onChange={e => setNu({ ...nu, justification: e.target.value })} />
        <div><button className="btn primary" disabled={userAct.busy || !nu.username.trim() || !nu.email.trim() || nu.password.length < 8 || !nu.roles.length || !nu.justification.trim()} onClick={() => userAct.run(async () => { await api("/admin/users", { body: nu }); setNu(emptyNew); }, "Pengguna dibuat.")}>Tambah pengguna</button></div>
      </div>}
    </section>
    {admin && <section className="panel"><div className="between"><h2>Pemantauan job sistem</h2><button className="btn sm" onClick={reloadJobs}>Muat ulang</button></div>
      {jobs ? <><p className="small">Outbox menunggu diproses: <b>{jobs.queue.outbox_pending}</b></p><button className="btn primary" disabled={busy} onClick={() => run(async () => { await api("/admin/jobs/outbox/run", { method: "POST", body: {} }); reloadJobs(); }, "Job outbox dimasukkan ke antrean worker.")}>Jalankan pemrosesan outbox</button>
        <div className="tablewrap" style={{ marginTop: 12 }}><table className="data"><thead><tr><th>Event</th><th>Status</th><th>Percobaan</th><th>Dibuat</th></tr></thead><tbody>{jobs.recent.map((j: any) => <tr key={j.id}><td>{j.event_type}</td><td>{j.status}</td><td>{j.attempts}</td><td>{fmtTime(j.occurred_at)}</td></tr>)}</tbody></table></div></> : <Empty>Data job belum tersedia.</Empty>}
    </section>}
        {admin && <TaxonomyPanel ctx={ctx} />}
    {metrics && <section className="panel"><h2>Metrik layanan</h2><p className="small muted">Uptime {Math.round(metrics.uptime_seconds / 60)} menit</p>
      <ul className="list">{Object.entries(metrics.events).map(([k, v]) => <li key={k} className="between small"><span>{k}</span><b>{String(v)}</b></li>)}</ul>
      <h3 style={{ fontSize: 15, marginTop: 10 }}>Endpoint tersibuk</h3>
      <ul className="list">{Object.entries(metrics.routes).sort((a: any, b: any) => b[1].requests - a[1].requests).slice(0, 8).map(([k, v]: any) => <li key={k} className="between small"><span>{k}</span><span>{v.requests} req · {v.avg_ms} ms · {v.errors} error</span></li>)}</ul>
    </section>}
  </>;
}
