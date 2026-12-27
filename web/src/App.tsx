import { Component, Suspense, lazy, useCallback, useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import type { Me, Role } from "./types";
import { AskHost, BusyIndicator, Dialog, DocBadges, Empty, Facts, Form, Icon, Note, PageHead, PasalText, ROLE_LABEL, Status, Submit, Waiting, canSeePageAny, fmtDate, homeRoute, rolesOf } from "./ui";
import type { Ctx } from "./ui";
import { api, hasToken, logout as endServerSession, setToken } from "./api";
import { Notifikasi } from "./Notifikasi";
import { Privasi } from "./pages/Privasi";

// Each page is loaded when it is first opened, so the first screen appears quickly.
const Beranda = lazy(() => import("./pages/Beranda").then(m => ({ default: m.Beranda })));
const Postur = lazy(() => import("./pages/Eksekutif").then(m => ({ default: m.Postur })));
const KontrolSaya = lazy(() => import("./pages/KontrolSaya").then(m => ({ default: m.KontrolSaya })));
const Regulasi = lazy(() => import("./pages/Regulasi").then(m => ({ default: m.Regulasi })));
const Perubahan = lazy(() => import("./pages/Regulasi").then(m => ({ default: m.Perubahan })));
const Katalog = lazy(() => import("./pages/Katalog").then(m => ({ default: m.Katalog })));
const Peraturan = lazy(() => import("./pages/Peraturan").then(m => ({ default: m.Peraturan })));
const Kewajiban = lazy(() => import("./pages/Kewajiban").then(m => ({ default: m.Kewajiban })));
const Kontrol = lazy(() => import("./pages/Kontrol").then(m => ({ default: m.Kontrol })));
const Asesmen = lazy(() => import("./pages/Kontrol").then(m => ({ default: m.Asesmen })));
const Temuan = lazy(() => import("./pages/Temuan").then(m => ({ default: m.Temuan })));
const Laporan = lazy(() => import("./pages/Laporan").then(m => ({ default: m.Laporan })));
const Audit = lazy(() => import("./pages/Audit").then(m => ({ default: m.Audit })));
const Copilot = lazy(() => import("./pages/Copilot").then(m => ({ default: m.Copilot })));
const Cari = lazy(() => import("./pages/Cari").then(m => ({ default: m.Cari })));
const Keberlakuan = lazy(() => import("./pages/Keberlakuan").then(m => ({ default: m.Keberlakuan })));
const Admin = lazy(() => import("./pages/Admin").then(m => ({ default: m.Admin })));
const Sumber = lazy(() => import("./pages/Sumber").then(m => ({ default: m.Sumber })));
const AntrianLegal = lazy(() => import("./pages/AntrianLegal").then(m => ({ default: m.AntrianLegal })));
const Auditor = lazy(() => import("./pages/Auditor").then(m => ({ default: m.Auditor })));
const Autopilot = lazy(() => import("./pages/Autopilot").then(m => ({ default: m.Autopilot })));
const Kampanye = lazy(() => import("./pages/Kampanye").then(m => ({ default: m.Kampanye })));
const PermintaanBukti = lazy(() => import("./pages/PermintaanBukti").then(m => ({ default: m.PermintaanBukti })));
const Tenggat = lazy(() => import("./pages/Tenggat").then(m => ({ default: m.Tenggat })));

// Route names stay as they are because the server's notifications link to them.
type Item = { route: string; label: string; icon: string; only?: Role[] };
const MENU: { label: string; items: Item[] }[] = [
  { label: "", items: [{ route: "beranda", label: "Home", icon: "home" }, { route: "antrian-hukum", label: "Legal queue", icon: "scale", only: ["LEGAL_REVIEWER"] }, { route: "kontrol-saya", label: "My controls", icon: "shield", only: ["BUSINESS_CONTROL_OWNER"] },
    { route: "auditor", label: "Auditor workspace", icon: "eye", only: ["INTERNAL_AUDITOR"] }, { route: "autopilot", label: "AI assistance", icon: "spark" }] },
  { label: "Regulations", items: [{ route: "katalog", label: "Regulation library", icon: "book" }, { route: "regulasi", label: "Corpus management", icon: "file" }, { route: "sumber", label: "Source registry", icon: "globe" }, { route: "perubahan", label: "Regulatory changes", icon: "swap" }, { route: "copilot", label: "Regulatory copilot", icon: "chat" }] },
  { label: "Compliance", items: [{ route: "keberlakuan", label: "Applicability", icon: "scale" }, { route: "kewajiban", label: "Obligations", icon: "clip" }, { route: "kontrol", label: "Risks and controls", icon: "shield" }, { route: "tenggat", label: "Deadlines and owners", icon: "clock" },
    { route: "permintaan-bukti", label: "Evidence", icon: "file" }, { route: "asesmen", label: "Assessments", icon: "check" }, { route: "kampanye", label: "Assessment campaigns", icon: "log" }] },
  { label: "Follow-up and reporting", items: [{ route: "temuan", label: "Findings", icon: "flag" }, { route: "laporan", label: "Compliance reports", icon: "chart" }, { route: "audit", label: "Audit trail", icon: "log" }, { route: "admin", label: "Administration", icon: "gear" }] },
];
const BRAND_LOGO = `${import.meta.env.BASE_URL}brand/vteki-logo.png`;
type Toast = { id: number; kind: "ok" | "error"; text: string; undo?: () => void };

function useRoute(): [string, (r: string) => void] {
  const read = () => window.location.hash.replace(/^#\/?/, "");
  const [r, setR] = useState(read());
  useEffect(() => { const f = () => setR(read()); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  return [r, useCallback((to: string) => { window.location.hash = "/" + to; }, [])];
}
class PageGuard extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };
  static getDerivedStateFromError() { return { failed: true }; }
  render() { return this.state.failed ? <div className="panel"><Empty title="This page could not be shown"><p>Your data is safe. Reload the page to try again.</p><button className="btn primary" style={{ marginTop: 12 }} onClick={() => window.location.reload()}>Reload</button></Empty></div> : this.props.children; }
}

export default function App() {
  const [me, setMe] = useState<Me | null>(JSON.parse(sessionStorage.getItem("rcip_me") || "null"));
  const [route, go] = useRoute();
  const [toasts, setToasts] = useState<Toast[]>([]), [cite, setCite] = useState<any>(null), [q, setQ] = useState(""), [menu, setMenu] = useState(false);
  const [waiting, setWaiting] = useState<Record<string, number>>({});
  const main = useRef<HTMLElement>(null), first = useRef(true);
  const drop = (id: number) => setToasts(t => t.filter(x => x.id !== id));
  const notify = useCallback((kind: "ok" | "error", text: string, undo?: () => void) => {
    const id = Date.now() + Math.random();
    setToasts(t => [...t.filter(x => x.text !== text).slice(-2), { id, kind, text, undo }]);
    if (kind === "ok") setTimeout(() => setToasts(t => t.filter(x => x.id !== id)), 8000);
  }, []);
  const openCite = useCallback((pv: string) => { api("/citations/resolve", { body: { provision_version_ids: [pv] } }).then(r => setCite(r.resolved[0])).catch(e => notify("error", e.message)); }, [notify]);
  useEffect(() => { const end = () => { setMe(null); notify("error", "Your session has ended. Please sign in again."); }; window.addEventListener("rcip:session-ended", end); return () => window.removeEventListener("rcip:session-ended", end); }, [notify]);
  // on a new page: close the menu, start at the top, and move the reading position to the content
  useEffect(() => { setMenu(false); setToasts(t => t.filter(x => x.kind === "ok")); if (first.current) { first.current = false; return; } window.scrollTo(0, 0); main.current?.focus({ preventScroll: true }); }, [route]);
  // counts of work that waits for this user's roles, shown beside the menu items
  useEffect(() => {
    if (!me || !hasToken()) return;
    api<any[]>("/agent/inbox").then(gs => { const n: Record<string, number> = {}; gs.filter(g => rolesOf(me).includes(g.role)).forEach(g => { const r = g.key === "review_evidence" ? "permintaan-bukti" : g.key === "confirm_label" ? "regulasi" : g.route; n[r] = (n[r] || 0) + g.count; }); setWaiting(n); }).catch(() => undefined);
  }, [me, route]);

  const shared = <><AskHost /><div className="toasts" aria-live="polite">{toasts.map(t => <div key={t.id} className={`toast ${t.kind}`} role={t.kind === "error" ? "alert" : "status"}><p>{t.text}</p>
    {t.undo && <button className="link" onClick={() => { drop(t.id); t.undo!(); }}>Undo</button>}<button className="icon-btn" aria-label="Dismiss message" onClick={() => drop(t.id)}><Icon n="x" /></button></div>)}<BusyIndicator /></div></>;
  if (!me || !hasToken()) return <>{route === "privasi" ? <main><Privasi /></main> : <Login onDone={m => { setMe(m); setToasts([]); }} />}{shared}</>;

  const ctx: Ctx = { me, notify, go, openCite };
  const roles = rolesOf(me), [page = "", param] = (route || homeRoute(me.role)).split("/");
  const allowed = page === "privasi" || canSeePageAny(roles, page);
  const PAGES: Record<string, () => ReactNode> = {
    beranda: () => me.role === "EXECUTIVE" ? <Postur ctx={ctx} /> : <Beranda ctx={ctx} />, "kontrol-saya": () => <KontrolSaya ctx={ctx} />, regulasi: () => <Regulasi ctx={ctx} selected={param} />, perubahan: () => <Perubahan ctx={ctx} initial={param} />, katalog: () => <Katalog ctx={ctx} />,
    peraturan: () => <Peraturan ctx={ctx} id={param} />, "antrian-hukum": () => <AntrianLegal ctx={ctx} />, sumber: () => <Sumber ctx={ctx} />, keberlakuan: () => <Keberlakuan ctx={ctx} selected={param} />, admin: () => <Admin ctx={ctx} />, kewajiban: () => <Kewajiban ctx={ctx} selected={param} />,
    kontrol: () => <Kontrol ctx={ctx} selected={param} />, asesmen: () => <Asesmen ctx={ctx} />, tenggat: () => <Tenggat ctx={ctx} />, "permintaan-bukti": () => <PermintaanBukti ctx={ctx} />, kampanye: () => <Kampanye ctx={ctx} selected={param} />, temuan: () => <Temuan ctx={ctx} selected={param} />,
    laporan: () => <Laporan ctx={ctx} selected={param} />, autopilot: () => <Autopilot ctx={ctx} />, audit: () => <Audit ctx={ctx} />, auditor: () => <Auditor ctx={ctx} />, copilot: () => <Copilot ctx={ctx} />, privasi: () => <Privasi />,
    cari: () => <Cari ctx={ctx} q={decodeURIComponent(route.split("/").slice(2).join("/"))} />,
  };
  const here = page === "peraturan" ? "katalog" : page;
  return <><div className="shell">
    <a className="skip" href="#content" onClick={e => { e.preventDefault(); main.current?.focus(); }}>Skip to content</a>
    <aside className="side"><div className="side-in" data-open={menu}>
      <a className="brand" href="#/" aria-label="RCIP home"><img src={BRAND_LOGO} alt="V-TEKI" width="90" height="52" />RCIP</a>
      <button className="menu-btn" aria-expanded={menu} onClick={() => setMenu(!menu)}><Icon n={menu ? "x" : "menu"} />Menu</button>
      <nav aria-label="Main menu">{MENU.map(g => ({ ...g, items: g.items.filter(i => canSeePageAny(roles, i.route) && (!i.only || roles.some(r => i.only!.includes(r)))) })).filter(g => g.items.length).map(g => <div key={g.label}>
        {g.label && <h2>{g.label}</h2>}{g.items.map(i => <a key={i.route} href={`#/${i.route}`} aria-current={i.route === here ? "page" : undefined}><Icon n={i.icon} /><span>{i.label}</span>{!!waiting[i.route] && <i aria-label={`${waiting[i.route]} waiting for you`}>{waiting[i.route]}</i>}</a>)}</div>)}</nav>
    </div></aside>
    <div className="stage">
      <header className="top">
        <form className="find" role="search" onSubmit={e => { e.preventDefault(); if (q.trim()) go(`cari/all/${encodeURIComponent(q.trim())}`); }}><Icon n="search" /><input type="search" value={q} onChange={e => setQ(e.target.value)} placeholder="Search provisions, obligations, or findings" aria-label="Search the whole application" /></form>
        <div className="top-end"><Notifikasi go={go} /><div className="who"><b>{roles.map(r => ROLE_LABEL[r]).join(", ")}</b><span className="small muted">{me.username}</span></div><button className="link" onClick={() => { endServerSession().finally(() => { setMe(null); go(""); }); }}>Sign out</button></div>
      </header>
      <main id="content" tabIndex={-1} ref={main}><PageGuard key={page}><Suspense fallback={<div className="panel flush"><Waiting what="page" /></div>}>
        {!allowed || !PAGES[page] ? <><PageHead title="Page not available" /><div className="panel"><Empty title={PAGES[page] ? "Your role does not have access to this page" : "This page does not exist"}><p>Choose another page from the menu.</p></Empty></div></> : <div className="stack" key={`${page}/${param || ""}`}>{PAGES[page]()}</div>}
      </Suspense></PageGuard></main>
      <footer className="foot"><span>RCIP, Capstone V-TEKI × UKDW</span><span>PT Bank Sinar Nusantara (synthetic data)</span><a href="#/privasi">Privacy and data</a></footer>
    </div></div>
    {cite && <Dialog wide title={`${cite.document.canonical_number}, ${cite.number_label}`} onClose={() => setCite(null)}>
      <p className="muted">{cite.document.title_id}</p><PasalText text={cite.text} />
      <Facts rows={[["Issuer", cite.document.issuer], ["Instrument type", cite.document.instrument_type], ["Version", `${cite.document_version.version_number}, in effect from ${fmtDate(cite.document_version.effective_date)}`], ["Document status", <Status s={cite.document.status} />], ["Location", cite.hierarchical_path]]} />
      <DocBadges d={cite.document} />{cite.document.status !== "IN_FORCE" && <Note tone="warn">Check the document status before relying on this provision.</Note>}
      <div className="acts">{canSeePageAny(roles, "peraturan") && cite.document.id && <button className="btn" onClick={() => { setCite(null); go(`peraturan/${cite.document.id}`); }}>Open the regulation</button>}<button className="btn primary" onClick={() => setCite(null)}>Close</button></div></Dialog>}
    {shared}</>;
}

const PERSONAS: [string, string][] = [["officer", "Compliance Officer"], ["manager", "Compliance Manager"], ["owner", "Control Owner"], ["analyst", "Regulatory Analyst"], ["auditor", "Internal Auditor"], ["legal", "Legal Reviewer"], ["executive", "Executive"], ["admin", "System Administrator"]];
function Login({ onDone }: { onDone: (m: Me) => void }) {
  const [u, setU] = useState(""), [p, setP] = useState(""), [err, setErr] = useState(""), [show, setShow] = useState(false), [busy, setBusy] = useState(false);
  useEffect(() => { document.title = "Sign in · RCIP"; }, []);
  const signIn = async () => {
    setBusy(true); setErr("");
    try { const r = await api("/auth/login", { body: { username: u.trim(), password: p } }); setToken(r.access_token, r.refresh_token); const m = { username: r.username, role: r.role, roles: r.roles, user_id: r.user_id }; sessionStorage.setItem("rcip_me", JSON.stringify(m)); onDone(m); }
    catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  };
  return <main className="login" style={{ maxWidth: "none", padding: 0, gap: 0, flexDirection: "row" }}>
    <section className="login-art"><div className="brand"><img src={BRAND_LOGO} alt="V-TEKI IT & Business Consulting" width="146" height="84" /><div>RCIP<div style={{ fontSize: 16, fontWeight: 400 }}>Regulatory &amp; Compliance Intelligence Platform</div></div></div>
      <div className="stack"><h1>From the provision to the proof.</h1><dl>{[["Provision", "The Indonesian text, exactly as published"], ["Obligation", "What the organisation must or must not do"], ["Control", "How the organisation makes sure it is done"], ["Evidence", "Proof that the control was carried out"]].map(([a, b]) => <div key={a}><dt>{a}</dt><dd>{b}</dd></div>)}</dl></div>
      <p className="small">Synthetic data for demonstration, not official legal text. <a href="#/privasi">Privacy and data</a></p></section>
    <section className="login-form"><div className="stack"><div><h2 style={{ fontSize: 28 }}>Sign in</h2><p className="muted">Menus and tasks follow the role of your account.</p></div>
      {err && <Note tone="error">{err}</Note>}
      <Form onSubmit={signIn}>
        <label className="field">Username<input required value={u} onChange={e => setU(e.target.value)} autoComplete="username" autoCapitalize="none" data-msg="Enter your username." /></label>
        <div className="field"><label htmlFor="pw">Password</label><span className="pw"><input id="pw" required type={show ? "text" : "password"} value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" data-msg="Enter your password." /><button type="button" className="icon-btn" aria-label={show ? "Hide password" : "Show password"} onClick={() => setShow(!show)}><Icon n={show ? "eyeoff" : "eye"} /></button></span></div>
        <Submit busy={busy}>{busy ? "Signing in…" : "Sign in"}</Submit></Form>
      <details><summary>Demonstration accounts</summary><dl className="facts">{PERSONAS.map(([n, l]) => <div key={n} style={{ display: "contents" }}><dt>{n}</dt><dd>{l}</dd></div>)}</dl></details></div></section></main>;
}
