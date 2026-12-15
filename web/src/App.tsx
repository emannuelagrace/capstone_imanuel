import { useCallback, useEffect, useState } from "react";
import type { FormEvent } from "react";
import type { Me, Role } from "./types";
import { BusyIndicator, PasalText, ROLE_LABEL, canSeePageAny, rolesOf, fmtDate, homeRoute } from "./ui";
import { api, hasToken, setToken } from "./api";
import { canDo } from "./permissions";
import type { Ctx } from "./ui";
import { Beranda } from "./pages/Beranda";
import { Postur } from "./pages/Eksekutif";
import { KontrolSaya } from "./pages/KontrolSaya";
import { Regulasi, Perubahan } from "./pages/Regulasi";
import { Katalog } from "./pages/Katalog";
import { Peraturan } from "./pages/Peraturan";
import { Kewajiban } from "./pages/Kewajiban";
import { Kontrol, Asesmen } from "./pages/Kontrol";
import { Temuan } from "./pages/Temuan";
import { Laporan } from "./pages/Laporan";
import { Audit } from "./pages/Audit";
import { Copilot } from "./pages/Copilot";
import { Cari } from "./pages/Cari";
import { Keberlakuan } from "./pages/Keberlakuan";
import { Admin } from "./pages/Admin";
import { Sumber } from "./pages/Sumber";  // halaman registri sumber regulasi
import { AntrianLegal } from "./pages/AntrianLegal";
import { Auditor } from "./pages/Auditor";
import { Autopilot } from "./pages/Autopilot";


type Item = { route: string; label: string; desc: string; only?: Role[] };
const MENU: { label: string; items: Item[] }[] = [
  { label: "Beranda", items: [{ route: "beranda", label: "Beranda", desc: "Postur kepatuhan", only: ["EXECUTIVE"] }] },
  { label: "Autopilot", items: [{ route: "autopilot", label: "Autopilot AI", desc: "Agen AI & antrean tinjauan manusia" }] },
  { label: "Antrian hukum", items: [{ route: "antrian-hukum", label: "Antrian hukum", desc: "Eskalasi yang menunggu posisi hukum", only: ["LEGAL_REVIEWER"] }] },
  { label: "Kontrol saya", items: [{ route: "kontrol-saya", label: "Kontrol saya", desc: "Bukti & temuan milik Anda", only: ["BUSINESS_CONTROL_OWNER"] }] },
  { label: "Pusat Regulasi", items: [    
    { route: "regulasi", label: "Korpus & pasal", desc: "Dokumen, versi imutabel, dan teks pasal" },
    { route: "katalog", label: "Katalog peraturan", desc: "Telusuri seluruh peraturan" },
    { route: "sumber", label: "Sumber regulasi", desc: "Registri sumber & persetujuan penggunaan" },
    { route: "perubahan", label: "Perubahan regulasi", desc: "Bandingkan versi, deteksi perubahan material" }] },
  { label: "Tanya regulasi", items: [{ route: "copilot", label: "Tanya regulasi", desc: "Jawaban bersitasi + antrean tinjauan" }] },
  { label: "Kepatuhan", items: [
    { route: "keberlakuan", label: "Keberlakuan", desc: "Apakah peraturan mengikat organisasi" },
    { route: "kewajiban", label: "Kewajiban", desc: "Draf AI, validasi, dan persetujuan" },
    { route: "kontrol", label: "Risiko & kontrol", desc: "Pemetaan, pemilik, bukti kontrol" },
    { route: "asesmen", label: "Asesmen & sign-off", desc: "Efektivitas desain dan operasional" }] },
  { label: "Temuan & Remediasi", items: [{ route: "temuan", label: "Register temuan", desc: "Tindakan, bukti penutupan, validasi" }] },
  { label: "Laporan & Audit", items: [
    { route: "laporan", label: "Laporan kepatuhan", desc: "Draf, persetujuan, dan penerbitan" },
    { route: "auditor", label: "Ruang auditor", desc: "Ketertelusuran, bukti, kelengkapan jejak audit", only: ["INTERNAL_AUDITOR"] },
    { route: "audit", label: "Jejak audit", desc: "Siapa melakukan apa, kapan" },
    { route: "admin", label: "Administrasi", desc: "Parameter runtime, pengguna, metrik" }] },
];
const SEARCH_KINDS = ["Semua", "Peraturan", "Kewajiban", "Temuan"];

function useRoute(): [string, (r: string) => void] {
  const read = () => window.location.hash.replace(/^#\/?/, "") || "beranda";
  const [r, setR] = useState(read());
  useEffect(() => { const f = () => setR(read()); window.addEventListener("hashchange", f); return () => window.removeEventListener("hashchange", f); }, []);
  return [r, (to: string) => { window.location.hash = "/" + to; window.scrollTo(0, 0); }];
}

export default function App() {
  const [me, setMe] = useState<Me | null>(JSON.parse(sessionStorage.getItem("rcip_me") || "null"));
  const [route, go] = useRoute();
  const [msg, setMsg] = useState<{ kind: "ok" | "error"; text: string; at: number } | null>(null);
  const [cite, setCite] = useState<any>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [q, setQ] = useState(""), [kind, setKind] = useState("Semua");
  const notify = useCallback((kind: "ok" | "error", text: string) => { setMsg({ kind, text, at: Date.now() }); if (kind === "ok") setTimeout(() => setMsg(m => (m?.text === text ? null : m)), 4000); }, []);
  const openCite = useCallback((pv: string) => { api("/citations/resolve", { body: { provision_version_ids: [pv] } }).then(r => setCite(r.resolved[0])).catch(e => notify("error", e.message)); }, [notify]);
  useEffect(() => { const close = () => setOpen(null); document.addEventListener("click", close); return () => document.removeEventListener("click", close); }, []);
  // pesan lama dibersihkan saat pindah halaman; pesan dari aksi yang baru saja memicu navigasi tetap tampil
  useEffect(() => setMsg(m => (m && Date.now() - m.at < 1500 ? m : null)), [route]);

  // Peninjau Hukum langsung diarahkan ke halaman kerjanya (Antrian hukum)
  if (!me || !hasToken()) return <Login onDone={m => { setMe(m); if (m.role === "LEGAL_REVIEWER") go("antrian-hukum"); }} />;  const ctx: Ctx = { me, notify, go, openCite };
  const [page, param] = route.split("/");
  const logout = () => { setToken(""); sessionStorage.removeItem("rcip_me"); setMe(null); };
  const search = (e: FormEvent) => { e.preventDefault(); if (q.trim()) go(`cari/${encodeURIComponent(kind)}/${encodeURIComponent(q.trim())}`); };

  return <>
    {/* bagian kepala menempel saat digulir (styles.css .sitehead): keterangan peran selalu terlihat */}
    <div className="sitehead">
    <div className="utility"><div className="wrap">
      <span>PT Bank Sinar Nusantara <span className="muted">(profil sintetis)</span></span>
      <span className="hide-sm">{fmtDate(new Date().toISOString())}</span>
      <span className="spacer" />
      <span>Masuk sebagai <b>{me.username}</b> — {rolesOf(me).map(r => ROLE_LABEL[r]).join(" + ")}</span>
      <button onClick={logout}>Keluar</button>
    </div></div>
    <div className="mainbar"><div className="wrap">
      <button className="wordmark" onClick={() => go(homeRoute(me.role))} aria-label="Beranda RCIP"><img className="brand-logo" src={BRAND_LOGO} alt="V-TEKI IT & Business Consulting" /><i className="divider" aria-hidden="true" /><strong>RCIP</strong><span>Regulatory & Compliance Intelligence</span></button>
      <nav className="menu" aria-label="Menu utama">
        {MENU.map(g => ({ ...g, items: g.items.filter(i => canSeePageAny(rolesOf(me), i.route) && (!i.only || rolesOf(me).some(r => i.only!.includes(r)))) })).filter(g => g.items.length > 0).map(g => {
                    const active = g.items.some(i => i.route === (page === "peraturan" ? "katalog" : page));  // halaman detail ikut menandai Katalog
          if (g.items.length === 1) return <div className="menu-group" key={g.label}><button className={active ? "active" : ""} onClick={() => go(g.items[0].route)}>{g.label}</button></div>;
          return <div key={g.label} className={`menu-group ${open === g.label ? "open" : ""}`} onClick={e => e.stopPropagation()}>
            <button className={active ? "active" : ""} aria-expanded={open === g.label} onClick={() => setOpen(open === g.label ? null : g.label)}>{g.label} ▾</button>
            <div className="dropdown" role="menu">{g.items.map(i => <button key={i.route} role="menuitem" onClick={() => { setOpen(null); go(i.route); }}><b>{i.label}</b><small>{i.desc}</small></button>)}</div>
          </div>;
        })}
      </nav>
    </div></div>
    </div>
    <div className="searchband"><div className="wrap">
      <form className="searchrow" onSubmit={search} role="search">
        <input value={q} onChange={e => setQ(e.target.value)} placeholder="Cari pasal, kewajiban, atau temuan — mis. laporan insiden TI" aria-label="Kata kunci pencarian" />
        <button type="submit">Cari</button>
      </form>
      <div className="chips">{SEARCH_KINDS.filter(k => k === "Kewajiban" ? rolesOf(me).some(r => canDo(r, "obligation", "R")) : k === "Temuan" ? rolesOf(me).some(r => canDo(r, "finding", "R")) : true).map(k => <button key={k} type="button" className={`chip-filter ${k === kind ? "on" : ""}`} onClick={() => setKind(k)}>{k}</button>)}</div>
    </div></div>
    <main className="wrap">
      {msg && <div className={`notice ${msg.kind}`} role="status"><span>{msg.text}</span><button onClick={() => setMsg(null)}>Tutup</button></div>}
            {canSeePageAny(rolesOf(me), page) && page === "katalog" && <Katalog ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "peraturan" && <Peraturan ctx={ctx} id={param} />}
      {!canSeePageAny(rolesOf(me), page) && (queueMicrotask(() => go(homeRoute(me.role))), null)}
      {canSeePageAny(rolesOf(me), page) && page === "beranda" && (me.role === "EXECUTIVE" ? <Postur ctx={ctx} /> : <Beranda ctx={ctx} />)}
{canSeePageAny(rolesOf(me), page) && page === "kontrol-saya" && <KontrolSaya ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "regulasi" && <Regulasi ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "perubahan" && <Perubahan ctx={ctx} initial={param} />}
      {canSeePageAny(rolesOf(me), page) && page === "antrian-hukum" && <AntrianLegal ctx={ctx} />}      {canSeePageAny(rolesOf(me), page) && page === "sumber" && <Sumber ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "keberlakuan" && <Keberlakuan ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "admin" && <Admin ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "kewajiban" && <Kewajiban ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "kontrol" && <Kontrol ctx={ctx} selected={param} />}
      {canSeePageAny(rolesOf(me), page) && page === "asesmen" && <Asesmen ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "temuan" && <Temuan ctx={ctx} selected={param} />}
      {canSeePageAny(rolesOf(me), page) && page === "laporan" && <Laporan ctx={ctx} selected={param} />}
      {canSeePageAny(rolesOf(me), page) && page === "autopilot" && <Autopilot ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "audit" && <Audit ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "auditor" && <Auditor ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "copilot" && <Copilot ctx={ctx} />}
      {canSeePageAny(rolesOf(me), page) && page === "cari" && <Cari ctx={ctx} kind={decodeURIComponent(param || "Semua")} q={decodeURIComponent(route.split("/").slice(2).join("/"))} />}
    </main>
    {/* Footer ringkas: nama aplikasi + program, rata tengah (lihat footer.site di styles.css) */}
    <BusyIndicator />
    <footer className="site"><div className="wrap">
            <img className="brand-logo" src={BRAND_LOGO} alt="V-TEKI IT & Business Consulting" />
      <b>RCIP</b><p>Capstone V-TEKI × UKDW · Intelligence for the Real World</p>
    </div></footer>
    {cite && <div className="modal" onClick={() => setCite(null)}><div onClick={e => e.stopPropagation()} role="dialog" aria-modal="true" aria-label="Teks pasal">
      <div className="crumbs">{cite.document.issuer} · {cite.document.title_id}</div>
      <h2>{cite.document.canonical_number} — {cite.number_label}</h2>
      <p className="muted small">Versi {cite.document_version.version_number} ({cite.document_version.state}), berlaku {fmtDate(cite.document_version.effective_date)} · jalur {cite.hierarchical_path}</p>
      <PasalText text={cite.text} />{/* teks pasal per ayat/huruf */}
      <button className="btn primary" onClick={() => setCite(null)} autoFocus>Tutup</button>
    </div></div>}
  </>;
}

// Logo resmi V-TEKI (dari sampul V-TEKI Company Profile 2026, latar transparan) — web/public/brand/vteki-logo.png
const BRAND_LOGO = `${import.meta.env.BASE_URL}brand/vteki-logo.png`;

const PERSONAS: [string, string][] = [["officer", "Pejabat Kepatuhan"], ["manager", "Manajer Kepatuhan"], ["owner", "Pemilik Kontrol"],
  ["analyst", "Analis Regulasi"], ["auditor", "Auditor Internal"], ["legal", "Peninjau Hukum"], ["executive", "Eksekutif"], ["admin", "Administrator"]];

function Login({ onDone }: { onDone: (m: Me) => void }) {
  const [u, setU] = useState(""), [p, setP] = useState(""), [err, setErr] = useState("");
  const [showPw, setShowPw] = useState(false);  // ikon mata: tampilkan/sembunyikan password
  const [loggingIn, setLoggingIn] = useState(false);  // tombol Masuk menampilkan "Memproses…" selama menunggu server
  const go = async (e: FormEvent) => {
    e.preventDefault();
    setLoggingIn(true); setErr("");
    try { const r = await api("/auth/login", { body: { username: u, password: p } }); setToken(r.access_token); const m = { username: r.username, role: r.role, roles: r.roles, user_id: r.user_id }; sessionStorage.setItem("rcip_me", JSON.stringify(m)); onDone(m); } catch (e: any) { setErr(e.message); }
    finally { setLoggingIn(false); }
  };
  return <div className="login-shell">
    <section className="login-art">
      <div className="login-brand"><img className="brand-logo" src={BRAND_LOGO} alt="V-TEKI IT & Business Consulting" /><div><strong>RCIP</strong><span>Regulatory & Compliance Intelligence</span></div></div>
      <div>
        <h1>Dari pasal regulasi sampai bukti pelaksanaannya.</h1>
        <div className="verbatim">“Bank wajib menyampaikan laporan insiden TI kepada Otoritas Jasa Keuangan paling lambat 12 (dua belas) jam setelah insiden TI diketahui.”</div>
        <p style={{ maxWidth: "52ch" }}>Setiap kewajiban di platform ini dapat ditelusuri ke pasal dan versi peraturan yang melahirkannya, lalu ke kontrol, asesmen, bukti, temuan, dan laporan.</p>
      </div>
      <small>Korpus demo sintetis · bukan teks resmi</small>
    </section>
    <section className="login-form">
      <form onSubmit={go} className="form">
        <h2>Masuk</h2>
        <p className="muted small" style={{ margin: 0 }}>Masuk dengan akun Anda. Setiap peran memiliki menu dan aksi yang berbeda.</p>
        {err && <div className="notice error">{err}</div>}
        <label className="field">Username<input value={u} onChange={e => setU(e.target.value)} autoComplete="username" /></label>
                <label className="field">Password<span className="pw-wrap">
          <input type={showPw ? "text" : "password"} value={p} onChange={e => setP(e.target.value)} autoComplete="current-password" />
          <button type="button" className="pw-eye" onClick={() => setShowPw(s => !s)}
            aria-label={showPw ? "Sembunyikan password" : "Tampilkan password"} title={showPw ? "Sembunyikan password" : "Tampilkan password"}>
            <svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
              <path d="M2 12s3.5-7 10-7 10 7 10 7-3.5 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" />
              {showPw && <line x1="3" y1="3" x2="21" y2="21" />}
            </svg>
          </button>
        </span></label>
        <button className="btn primary" type="submit" disabled={loggingIn}>{loggingIn ? <><span className="spinner" aria-hidden="true" /> Memproses…</> : "Masuk"}</button>
        <div className="persona">{PERSONAS.map(([n, l]) => <div key={n}><b>{n}</b>{l}</div>)}</div>
      </form>
    </section>
  </div>;
}