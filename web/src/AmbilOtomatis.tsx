import { useState } from "react";
import { api } from "./api";

type Hasil = { url: string; status: string; number?: string; provisions?: number; error?: string };
const LABEL: Record<string, string> = {
  DRAFT_CREATED: "Draf dibuat", DUPLICATE: "Sudah ada", NOT_PDF: "Bukan PDF",
  NEEDS_MANUAL_UPLOAD: "Metadata tidak terbaca, unggah manual", FAILED: "Gagal",
};

/** Panel utama korpus: AI mengambil regulasi dari sumber ACTIVE (link OJK/BI atau folder Drive). */
export function AmbilOtomatis({ sources, onDone, onSources }: {
  sources: { id: string; name: string }[]; onDone: () => void; onSources: () => void;
}) {
  const [busy, setBusy] = useState(false), [error, setError] = useState("");
  const [hasil, setHasil] = useState<Hasil[] | null>(null);
  const ambil = async () => {
    setBusy(true); setError(""); setHasil(null);
    try {
      setHasil(await api<Hasil[]>("/corpus/crawl?limit=3", { method: "POST" }));
      onDone();
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };
  return <section className="panel">
    <h2>Ambil regulasi otomatis</h2>
    <p className="small muted">{sources.length ? `Sumber aktif: ${sources.map(s => s.name).join(", ")}` : "Belum ada sumber aktif."}</p>
    <div className="row">
      <button className="btn primary" disabled={busy || !sources.length} onClick={ambil}>
        {busy ? <><span className="spinner" aria-hidden="true" /> AI sedang mengambil…</> : "Ambil sekarang"}
      </button>
      <button className="btn ghost" onClick={onSources}>Kelola link sumber</button>
    </div>
    {error && <div className="notice warn" role="alert"><span>{error}</span></div>}
    {hasil && (hasil.length ? <ul className="list">{hasil.map(h => <li key={h.url}>
      <b>{LABEL[h.status] || h.status}</b>{h.number && ` · ${h.number} · ${h.provisions} pasal`}
      <div className="small muted" style={{ wordBreak: "break-all" }}>{h.error || h.url}</div>
    </li>)}</ul> : <p className="small muted">Tidak ada berkas baru.</p>)}
  </section>;
}