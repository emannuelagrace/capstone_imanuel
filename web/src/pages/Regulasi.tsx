import { useEffect, useState } from "react";
import { canDo } from "../permissions";
import { ApiError, api, openFile } from "../api";
import type { Doc, Source } from "../types";
import type { Ctx } from "../ui";
import  {INSTRUMENT_TYPES,Empty, Flow, PageHead, PasalText, Status, can, fmtDate, teksRapi, isWebUrl, useAction, useLoad } from "../ui";
import { CitationPicker } from "../CitationPicker";
import type { Cite } from "../CitationPicker";
import { AmbilOtomatis } from "../AmbilOtomatis";

// jenis instrumen yang bisa dipilih (SEOJK = Surat Edaran OJK)
const INSTRUMENTS = INSTRUMENT_TYPES;
// Contoh format nomor per jenis instrumen (sesuai pola di app/corpus/catalog.py); jenis lain memakai "NOMOR .. TAHUN .."
const NUMBER_HINT: Record<string, string> = { POJK: "4/POJK.05/2021", SEOJK: "12/SEOJK.05/2026", PBI: "23/1/PBI/2021",
  PADG: "21/9/PADG/2019", PADK: "5/PADK/2023", PDK: "5/PDK/2023" };
const numberHint = (type: string) => NUMBER_HINT[type] || "NOMOR 16 TAHUN 2024";
// isian awal form "Daftarkan dokumen" (termasuk metadata katalog)
const EMPTY_ND = { canonical_number: "", title_id: "", instrument_type: "POJK", source_id: "", year: "", enacted_date: "", promulgated_date: "", gazette_ref: "" };
// isian form "Ubah data dokumen" dari dokumen yang dipilih
const docForm = (d: Doc) => ({ canonical_number: d.canonical_number, title_id: d.title_id, instrument_type: d.instrument_type, issuer: d.issuer || "",
  year: d.year ? String(d.year) : "", enacted_date: d.enacted_date || "", promulgated_date: d.promulgated_date || "", gazette_ref: d.gazette_ref || "" });
const fmtSize = (n?: number | null) => n == null ? "" : n < 1024 ? `${n} B` : n < 1048576 ? `${(n / 1024).toLocaleString("id-ID", { maximumFractionDigits: 1 })} KB` : `${(n / 1048576).toLocaleString("id-ID", { maximumFractionDigits: 1 })} MB`;

// low_confidence_text = true → teks pasal hasil OCR yang belum dikonfirmasi analis
type Prov = { provision_version_id: string; number_label: string; path: string; text: string; confidence: number; corrected_by_human: boolean; low_confidence_text?: boolean };
// Satu kelompok BAB berisi daftar pasalnya (dipakai untuk tampilan BAB → Pasal)
type BabGroup = { bab: string; pasal: Prov[] };

/** Kelompokkan pasal per BAB (array of array): [{ bab: "BAB I", pasal: [Pasal 1, Pasal 2] }, ...].
 *  Sumbernya `path` dari segmenter ("BAB I/Pasal 1"); pasal tanpa BAB masuk grup "Tanpa BAB". Urutan pasal dipertahankan. */
function groupByBab(provs: Prov[]): BabGroup[] {
  const groups: BabGroup[] = [];
  for (const p of provs) {
    const bab = p.path.includes("/") ? p.path.split("/")[0] : "Tanpa BAB";
    const last = groups[groups.length - 1];
    if (last && last.bab === bab) last.pasal.push(p);
    else groups.push({ bab, pasal: [p] });
  }
  return groups;
}

// Halaman "Korpus & pasal": daftar dokumen (kanan) dan isi pasal versi terpilih (kiri)
export function Regulasi({ ctx }: { ctx: Ctx }) {
  const [docs, reload] = useLoad<Doc[]>(() => api("/corpus/documents"), [], ctx.notify);
  const [sel, setSel] = useState<string>("");
  const [provs, setProvs] = useState<Prov[]>([]);
    const [nd, setNd] = useState(EMPTY_ND);
  // registri sumber: hanya sumber ACTIVE yang boleh dipilih saat mendaftarkan dokumen
  const [sources] = useLoad<Source[]>(() => api("/corpus/sources"), [], ctx.notify);
  const activeSources = (sources || []).filter(x => x.status === "ACTIVE");
  // filter daftar dokumen: kata kunci (nomor/judul/penerbit), status dokumen, jenis instrumen
  const [fq, setFq] = useState(""), [fStatus, setFStatus] = useState(""), [fType, setFType] = useState("");
  const [editId, setEditId] = useState("");  // dokumen yang sedang diubah datanya (tidak perlu memilih versi)
  const { run, busy } = useAction(ctx.notify, reload);
  const analyst = can(ctx.me.role, "corpus_write"), officer = can(ctx.me.role, "obligation_extract");
  useEffect(() => { if (!sel && docs?.[0]?.versions.length) setSel(docs[0].versions[docs[0].versions.length - 1].id); }, [docs]);
  // muat ulang daftar pasal versi terpilih (dipanggil saat ganti versi dan setelah koreksi/konfirmasi teks)
  const loadProvs = () => { if (sel) api<Prov[]>(`/corpus/versions/${sel}/provisions`).then(setProvs).catch(e => ctx.notify("error", e.message)); };
  useEffect(loadProvs, [sel]);
  const selDoc = docs?.find(d => d.versions.some(v => v.id === sel));
  const selVer = selDoc?.versions.find(v => v.id === sel);
  // draft = versi masih boleh diubah (belum terbit); hanya saat draf tombol koreksi/konfirmasi muncul
  const draft = !!selVer && ["SEGMENTED_DRAFT", "UNDER_CORRECTION"].includes(selVer.state);
  // jumlah pasal OCR yang belum diperiksa → ditampilkan di kotak peringatan
  const ocrPending = provs.filter(p => p.low_confidence_text).length;
  // terapkan filter; huruf besar/kecil diabaikan
  const term = fq.trim().toLowerCase();
  const shown = (docs || []).filter(d => (!fStatus || d.status === fStatus) && (!fType || d.instrument_type === fType)
    && (!term || [d.canonical_number, d.title_id, d.issuer || ""].some(x => x.toLowerCase().includes(term))));
  const statuses = Array.from(new Set((docs || []).map(d => d.status)));
  // unggah versi: URL asal WAJIB; berkas yang sama persis dengan versi lain ditolak (DUPLICATE_SUSPECTED)
  const upload = (docId: string, file: File, origin: string, eff: string, got: string) => run(async () => {
  const form = new FormData();
  form.append("file", file); form.append("origin_url", origin.trim());
  form.append("effective_date", eff);  // tanggal berlaku diisi analis (bukan tanggal hari ini)
  form.append("retrieved_at", got);    // BR-RKM-002-1: tanggal berkas diambil dari sumbernya (wajib)
    try {
      const r = await api(`/corpus/documents/${docId}/versions`, { form }); setSel(r.version_id);
      // PDF hasil pindaian: beri tahu halaman mana yang dibaca lewat OCR
      if (r.extraction_method === "OCR") ctx.notify("ok", `PDF hasil pindaian: halaman ${r.ocr_pages.join(", ")} dibaca lewat OCR. Periksa setiap pasal sebelum publikasi.`);
      // URL tetap diterima walau di luar situs sumber, tetapi analis diberi tahu agar memeriksa ulang
      if (r.origin_outside_source) ctx.notify("ok", "Versi diunggah. Perhatian: URL asal berada di luar situs sumber dokumen ini; pastikan URL-nya benar.");
    } catch (e) {
      // duplikat: tunjukkan dokumen yang sudah memuat berkas itu dan buka versinya
      if (e instanceof ApiError && e.code === "DUPLICATE_SUSPECTED" && e.offending?.existing_version_id) {
        setSel(e.offending.existing_version_id);
        throw new Error(`${e.message}. Versi tersebut sekarang ditampilkan; unggahan dibatalkan.`);
      }
      throw e;
    }
  }, "Versi baru diunggah dan tersegmentasi. Periksa pasal lalu publikasikan.");
  const extract = (pv: string) => run(() => api("/compliance/obligations/extract", { body: { provision_version_id: pv } }),
    "Draf kewajiban dibuat dan berlabel Draf AI. Validasi di halaman Kewajiban.");

  return <>
    <PageHead crumbs="Pusat Regulasi" title="Korpus & pasal" intro="Dokumen regulasi terkurasi. Versi yang sudah terbit tidak dapat diubah; setiap kewajiban menyitasi pasal pada versi tertentu." />
    <div className="cols">
      <div>
        {selVer ? <section className="panel">
          {/* judul versi; bila teksnya dari OCR ditambah keterangan " · teks via OCR" */}
          <header><div><h2>{selDoc?.canonical_number}</h2><p>{selDoc?.title_id} · versi {selVer.version_number}, berlaku {fmtDate(selVer.effective_date)}{selVer.extraction_method === "OCR" ? " · teks via OCR" : ""}</p>
            {/* provenans: sumber, URL asal, berkas asli → semua peran dapat membuka PDF aslinya untuk dibandingkan */}
            <div className="prov-meta">{selDoc?.source?.name && <>Sumber: {selDoc.source.name} · </>}
              {isWebUrl(selVer.origin_url) ? <>URL asal: <a href={selVer.origin_url!} target="_blank" rel="noreferrer">{selVer.origin_url}</a></> : "URL asal belum tercatat"}
              {selVer.file_name && <> · {selVer.file_name} ({fmtSize(selVer.size_bytes)})</>}
              {selVer.retrieved_at && <> · diambil {fmtDate(selVer.retrieved_at)}</>}</div></div>
            <span className="row">{selVer.has_file && <button className="btn sm" onClick={() => openFile(`/corpus/versions/${selVer.id}/file`).catch(e => ctx.notify("error", e.message))}>Lihat berkas asli</button>}
              <Status s={selVer.state} /></span></header>
                        {/* tanggal berlaku versi DRAF boleh diperbaiki; versi terbit imutabel (tarik lalu unggah ulang) */}
          {draft && analyst && <VersionDate key={selVer.id} v={selVer} busy={busy} run={run} />}
          {/* versi lama (URL kosong / penanda seed): Analis dapat melengkapi URL asal; setelah terisi dikunci server */}
          {analyst && !isWebUrl(selVer.origin_url) && <OriginUrlFill key={selVer.id} v={selVer} busy={busy} run={run} />}
          {/* kotak peringatan kuning: publikasi diblokir selama masih ada pasal OCR yang belum dikonfirmasi */}
          {draft && ocrPending > 0 && <div className="notice warn"><span>{ocrPending} pasal berasal dari OCR dan belum diperiksa. Bandingkan dengan PDF aslinya, lalu klik <b>Konfirmasi teks</b> atau <b>Koreksi teks</b> pada setiap pasal sebelum publikasi.</span></div>}
          {/* Pasal dikelompokkan per BAB; setiap BAB bisa dilipat/dibuka */}
          {provs.length ? groupByBab(provs).map(g => <details key={g.bab} className="bab" open>
            <summary><span className="bab-title">{g.bab}</span> <span className="small muted">{g.pasal.length} pasal</span></summary>
            {/* setiap pasal ditampilkan lewat komponen ProvItem (lihat di bawah) */}
            <ul className="list">{g.pasal.map(p => <ProvItem key={p.provision_version_id} p={p} draft={draft} analyst={analyst}
              canExtract={officer && selVer.state === "PUBLISHED"} busy={busy} run={run} extract={extract} onSaved={loadProvs} />)}</ul>
          </details>) : <Empty>Versi ini belum memiliki pasal.</Empty>}
        </section> : <Empty>Pilih versi dokumen di samping untuk membaca pasalnya.</Empty>}
      </div>
      <aside>
        {/* Daftarkan dokumen diletakkan PALING ATAS agar Analis tidak perlu menggulir ke bawah daftar dokumen */}
        {analyst && <AmbilOtomatis sources={activeSources} onDone={reload} onSources={() => ctx.go("sumber")} />}
        {analyst && <details className="panel">
          <summary>Cadangan: daftarkan dokumen manual</summary>
          <div className="form">
            <label className="field">Nomor regulasi<input value={nd.canonical_number} onChange={e => setNd({ ...nd, canonical_number: e.target.value })}placeholder={`mis. ${numberHint(nd.instrument_type)}`} /></label>
            <label className="field">Judul<input value={nd.title_id} onChange={e => setNd({ ...nd, title_id: e.target.value })} placeholder="Penerapan Manajemen Risiko bagi Bank Umum" /></label>
            <label className="field">Jenis instrumen<select value={nd.instrument_type} onChange={e => setNd({ ...nd, instrument_type: e.target.value })}>{INSTRUMENTS.map(x => <option key={x}>{x}</option>)}</select></label>
                        <div className="form-2">
              <label className="field">Tahun (kosong = dari nomor)<input inputMode="numeric" maxLength={4} value={nd.year} onChange={e => setNd({ ...nd, year: e.target.value.replace(/\D/g, "") })} placeholder="mis. 2024" /></label>
              <label className="field">Rujukan lembaran<input value={nd.gazette_ref} onChange={e => setNd({ ...nd, gazette_ref: e.target.value })} placeholder="LN 2022/No. 196" /></label>
              <label className="field">Tanggal penetapan<input type="date" value={nd.enacted_date} onChange={e => setNd({ ...nd, enacted_date: e.target.value })} /></label>
              <label className="field">Tanggal pengundangan<input type="date" value={nd.promulgated_date} onChange={e => setNd({ ...nd, promulgated_date: e.target.value })} /></label>
            </div>
            {/* sumber wajib dipilih dari registri; sumber yang belum disetujui Manajer tidak muncul */}
            <label className="field">Sumber regulasi<select value={nd.source_id} onChange={e => setNd({ ...nd, source_id: e.target.value })}>
              <option value="">Pilih sumber aktif</option>{activeSources.map(x => <option key={x.id} value={x.id}>{x.name}</option>)}</select></label>
            {sources && !activeSources.length && <p className="small muted" style={{ margin: 0 }}>Belum ada sumber aktif. Daftarkan di menu <button className="rowlink" style={{ display: "inline", padding: 0 }} onClick={() => ctx.go("sumber")}>Sumber regulasi</button>.</p>}
            <button className="btn primary" disabled={busy || !nd.canonical_number || !nd.title_id || !nd.source_id} onClick={() => run(async () => {
              // issuer diisi dari penerbit sumber agar konsisten
              const src = activeSources.find(x => x.id === nd.source_id);
                            await api("/corpus/documents", { body: { canonical_number: nd.canonical_number, title_id: nd.title_id, instrument_type: nd.instrument_type,
                source_id: nd.source_id, issuer: src?.issuer_name, year: nd.year ? Number(nd.year) : null, enacted_date: nd.enacted_date || null,
                promulgated_date: nd.promulgated_date || null, gazette_ref: nd.gazette_ref || null } });
              setNd(EMPTY_ND);
            }, "Dokumen terdaftar. Unggah versi pertamanya.")}>Daftarkan dokumen</button>
          </div>
        </details>}
        {/* Klasifikasi & silsilah dokumen terpilih juga di atas, di bawah "Daftarkan dokumen", agar tidak perlu menggulir */}
                {/* FR-RKM-010: status dokumen terpilih beserta dasarnya; Analis dapat menetapkan override berjustifikasi */}
        {selDoc && <DocStatus key={`st-${selDoc.id}`} doc={selDoc} ctx={ctx} busy={busy} run={run} />}
        {selDoc && <DocGovernance key={selDoc.id} doc={selDoc} docs={docs || []} ctx={ctx} onChange={reload} />}
        <section className="panel">
          <h2>Dokumen</h2>
          {/* kotak pencarian + filter status & jenis instrumen */}
          <div className="doc-filter">
            <input value={fq} onChange={e => setFq(e.target.value)} placeholder="Cari nomor, judul, atau penerbit" aria-label="Cari dokumen" />
            <div className="form-2">
              <select value={fStatus} onChange={e => setFStatus(e.target.value)} aria-label="Filter status"><option value="">Semua status</option>{statuses.map(x => <option key={x} value={x}>{x}</option>)}</select>
              <select value={fType} onChange={e => setFType(e.target.value)} aria-label="Filter jenis"><option value="">Semua jenis</option>{INSTRUMENTS.map(x => <option key={x}>{x}</option>)}</select>
            </div>
            {docs && <span className="small muted">{shown.length} dari {docs.length} dokumen</span>}
          </div>
          {shown.length ? <ul className="list">{shown.map(d => <li key={d.id}>
            <div className="between"><div className="title">{d.canonical_number}</div><span className="row" style={{ gap: 4 }}>{canDo(ctx.me.role, "doc_status", "U") && <button className="btn sm ghost" onClick={() => setEditId(editId === d.id ? "" : d.id)}>{editId === d.id ? "Tutup" : "Ubah"}</button>}<button className="btn sm ghost" onClick={() => ctx.go(`peraturan/${d.id}`)}>Detail</button><Status s={d.status} /></span></div><div className="sub">{d.issuer} · {d.title_id}</div>
            {editId === d.id && <DocEdit key={`edit-${d.id}`} doc={d} busy={busy} run={run} onClose={() => setEditId("")} />}
            {!!d.labels?.length && <div className="row" style={{ marginTop: 6, gap: 4 }}>{d.labels.map((l, i) => <span key={i} className={`badge ${l.state === "CONFIRMED" ? "teal" : ""}`} title={`${l.dimension} · ${l.state === "CONFIRMED" ? "terkonfirmasi" : "saran aturan"}`}>{l.value}</span>)}</div>}
            <div className="row" style={{ marginTop: 8 }}>{d.versions.map(v => <span key={v.id} className="row" style={{ gap: 4 }}>
              {/* Tombol pilih versi; versi yang ditarik diberi keterangan "(ditarik)" */}
              <button className={`btn sm ${v.id === sel ? "primary" : ""}`} onClick={() => setSel(v.id)}>v{v.version_number}{v.state === "WITHDRAWN" ? " (ditarik)" : ""}</button>
              {analyst && v.state !== "PUBLISHED" && v.state !== "WITHDRAWN" && <button className="btn sm" disabled={busy} onClick={() => run(() => api(`/corpus/versions/${v.id}/publish`, { method: "POST" }), `Versi ${v.version_number}dipublikasikan dan dibekukan.${v.version_number > 1 ? " Perbandingan dengan versi sebelumnya dibuat otomatis di Perubahan regulasi." : ""}`)}>Publikasikan </button>}
            </span>)}</div>
            {/* Tombol Hapus/Tarik versi & Hapus dokumen (khusus Analis); kosongkan pilihan bila versi yang dibuka ikut terhapus */}
            {d.number_anomaly && <div className="small" style={{ marginTop: 4 }}><span className="badge amber" title="FR-RKM-008: nomor tetap diterima, tetapi formatnya tidak sesuai pola jenis instrumen">Format nomor tidak lazim</span></div>}
            {/* FRD PUBLISHED → WITHDRAWN: permintaan tarik versi dari Analis diputuskan Manajer Kepatuhan */}
            {d.versions.filter(v => v.withdrawal).map(v => <WithdrawalBox key={v.id} v={v} role={ctx.me.role} me={ctx.me.user_id} busy={busy} run={run} />)}
            {analyst && <CorpusActions role={ctx.me.role} doc={d} busy={busy} run={run} onRemoved={id => { if (d.versions.some(v => v.id === sel) && (id === d.id || id === sel)) setSel(""); }} />}
            {/* formulir unggah: URL asal wajib diisi sebelum berkas dikirim */}
            {analyst && <details><summary className="small muted">Cadangan: unggah manual</summary><UploadForm busy={busy} onUpload={(f, url, eff, got) => upload(d.id, f, url, eff, got)} /></details>}
          </li>)}</ul> : <Empty>{docs?.length ? "Tidak ada dokumen yang cocok dengan filter." : "Belum ada dokumen."}</Empty>}
        </section>
      </aside>
    </div>
  </>;
}

// Tipe fungsi run() dari useAction: menjalankan aksi API lalu menampilkan pesan sukses/gagal
type Run = (fn: () => Promise<unknown>, okText?: string) => Promise<boolean>;

/** Satu pasal: label OCR, tombol Konfirmasi teks / Koreksi teks (hanya Analis, hanya versi draf),
 *  dan tombol Ekstrak kewajiban (hanya Officer, hanya versi terbit). */
function ProvItem({ p, draft, analyst, canExtract, busy, run, extract, onSaved }: {
  p: Prov; draft: boolean; analyst: boolean; canExtract: boolean; busy: boolean; run: Run; extract: (pv: string) => void; onSaved: () => void }) {
  // edit = kotak koreksi sedang terbuka; text = isi kotak koreksi
  const [edit, setEdit] = useState(false), [text, setText] = useState(p.text);
  const [manual, setManual] = useState(false);  // FR-AOM-004 (d): formulir kewajiban manual sedang terbuka
  // Simpan koreksi: PATCH teks baru → bila berhasil, tutup kotak & muat ulang daftar pasal
  const save = async () => {
    if (await run(() => api(`/corpus/provision-versions/${p.provision_version_id}`, { method: "PATCH", body: { text } }),
      `${p.number_label} dikoreksi; tercatat di jejak audit.`)) { setEdit(false); onSaved(); }
  };
  // Konfirmasi teks: teks OCR sudah benar → hapus tanda OCR tanpa mengubah teks
  const confirm = async () => {
    if (await run(() => api(`/corpus/provision-versions/${p.provision_version_id}/confirm-text`, { method: "POST" }),
      `${p.number_label}: teks dikonfirmasi sesuai PDF.`)) onSaved();
  };
  return <li>
    <div className="between">
      {/* judul pasal + badge status teks */}
      <div><b style={{ fontFamily: "var(--serif)", fontSize: 17 }}>{p.number_label}</b> <span className="small muted">keyakinan segmentasi {p.confidence}</span>
        {p.low_confidence_text && <span className="badge amber" style={{ marginLeft: 6 }}>Teks OCR · perlu konfirmasi</span>}
        {p.corrected_by_human && !p.low_confidence_text && <span className="badge" style={{ marginLeft: 6 }}>Diperiksa analis</span>}</div>
      {/* tombol aksi: Ekstrak (Officer, versi terbit) · Koreksi & Konfirmasi (Analis, versi draf) */}
      <span className="row">
                {canExtract && <button className="btn sm" disabled={busy} onClick={() => extract(p.provision_version_id)}>Ekstrak kewajiban</button>}
                {canExtract && !manual && <button className="btn sm ghost" disabled={busy} onClick={() => setManual(true)}>Susun manual</button>}
                {draft && analyst && !edit && <button className="btn sm ghost" onClick={() => { setText(teksRapi(p.text)); setEdit(true); }}>Koreksi teks</button>}
        {draft && analyst && p.low_confidence_text && !edit && <button className="btn sm" disabled={busy} onClick={confirm}>Konfirmasi teks</button>}
      </span>
    </div>
    {/* mode koreksi: kotak teks + Simpan/Batal; mode baca: teks pasal rata kanan-kiri */}
    {edit ? <div className="form" style={{ marginTop: 8 }}>
      <textarea rows={Math.min(14, Math.max(4, text.split("\n").length + 1))} value={text} onChange={e => setText(e.target.value)} />
      <p className="small muted" style={{ margin: 0 }}>Baris yang terpotong dari PDF sudah digabung per paragraf/butir. Periksa kembali dengan PDF aslinya sebelum menyimpan.</p>
      <div className="row">
        <button className="btn primary sm" disabled={busy || !text.trim()} onClick={save}>Simpan koreksi</button>
        <button className="btn sm ghost" onClick={() => setEdit(false)}>Batal</button>
      </div>
    </div> : <PasalText text={p.text} className="justify" />}
    {manual && <ManualObligation pv={p.provision_version_id} busy={busy} run={run} onClose={() => setManual(false)} />}
    {/* teks ditampilkan per ayat/angka/huruf; teks asli tetap utuh (terlihat saat Koreksi teks) */}
  </li>;
}
/** FR-AOM-004 (d): jalur manual tanpa AI — selalu tersedia, terutama saat layanan AI tidak tersedia.
 *  Hasilnya muncul di halaman Kewajiban berstatus Validasi, lalu divalidasi dan disetujui Manajer seperti biasa. */
function ManualObligation({ pv, busy, run, onClose }: { pv: string; busy: boolean; run: Run; onClose: () => void }) {
  const [f, setF] = useState({ summary: "", actions: "", frequency: "", deadline: "", evidence: "" });
  const submit = async () => {
    if (await run(() => api("/compliance/obligations/manual", { body: { provision_version_id: pv, plain_language_summary: f.summary,
      required_actions: f.actions.split("\n").map(x => x.trim()).filter(Boolean), frequency: f.frequency || null,
      deadline_expression: f.deadline || null, required_evidence: f.evidence || null } }),
      "Kewajiban manual dibuat (bukan draf AI). Lanjutkan validasi di halaman Kewajiban.")) onClose();
  };
  return <div className="form" style={{ marginTop: 8 }}>
    <p className="small muted" style={{ margin: 0 }}>Jalur manual: susun kewajiban dari teks pasal di atas tanpa AI. Hasilnya tetap melalui validasi dan persetujuan Manajer.</p>
    <label className="field">Ringkasan kewajiban (wajib)<textarea rows={2} value={f.summary} onChange={e => setF({ ...f, summary: e.target.value })} /></label>
    <label className="field">Tindakan yang diwajibkan (satu per baris)<textarea rows={2} value={f.actions} onChange={e => setF({ ...f, actions: e.target.value })} /></label>
    <div className="form-2">
      <label className="field">Frekuensi<input value={f.frequency} onChange={e => setF({ ...f, frequency: e.target.value })} placeholder="mis. bulanan" /></label>
      <label className="field">Tenggat<input value={f.deadline} onChange={e => setF({ ...f, deadline: e.target.value })} placeholder="mis. 10 hari kerja setelah akhir bulan" /></label>
    </div>
    <label className="field">Bukti yang diperlukan<input value={f.evidence} onChange={e => setF({ ...f, evidence: e.target.value })} /></label>
    <div className="row"><button className="btn primary sm" disabled={busy || !f.summary.trim()} onClick={submit}>Simpan kewajiban</button>
      <button className="btn sm ghost" onClick={onClose}>Batal</button></div>
  </div>;
}

/** Unggah versi: isi URL asal (wajib) → pilih berkas → klik Unggah. */
function UploadForm({ busy, onUpload }: { busy: boolean; onUpload: (f: File, url: string, eff: string, got: string) => Promise<boolean> }) {
  const today = new Date().toISOString().slice(0, 10);
  const [url, setUrl] = useState(""), [file, setFile] = useState<File | null>(null), [k, setK] = useState(0), [eff, setEff] = useState("");
  const [got, setGot] = useState(today);  // tanggal pengambilan: bawaan hari ini, boleh diubah ke tanggal unduh sebenarnya
  const okUrl = /^https?:\/\/\S+\.\S+/.test(url.trim());  // pemeriksaan ringan; server tetap memeriksa
  // status unggah: selama berkas diproses, tombol berubah menjadi "Mengunggah… n dtk" dan muncul keterangan proses
  const [sending, setSending] = useState(false), [secs, setSecs] = useState(0);
  useEffect(() => {
    if (!sending) return;
    setSecs(0);
    const t = setInterval(() => setSecs(s => s + 1), 1000);
    return () => clearInterval(t);
  }, [sending]);
  const isPdf = !!file && file.name.toLowerCase().endsWith(".pdf");
  return <div className="form" style={{ marginTop: 10 }}>
    <fieldset disabled={sending} style={{ border: 0, padding: 0, margin: 0, display: "grid", gap: "inherit" }}>
    <label className="field">URL asal dokumen (wajib)<input value={url} onChange={e => setUrl(e.target.value)} placeholder="https://www.ojk.go.id/id/regulasi/..." /></label>
        <label className="field">Tanggal berlaku versi ini (wajib)<input type="date" value={eff} onChange={e => setEff(e.target.value)} /></label>
        <label className="field">Tanggal pengambilan berkas (wajib)<input type="date" value={got} max={today} onChange={e => setGot(e.target.value)} /></label>       
    <label className="field">Berkas versi baru (.pdf/.txt)<input key={k} type="file" accept=".pdf,.txt" onChange={e => setFile(e.target.files?.[0] || null)} /></label>
    </fieldset>
    <div><button className="btn sm primary" disabled={sending || busy || !file || !okUrl || !eff || !got} onClick={async () => {
      if (!file) return;
      setSending(true);
      try {
        if (await onUpload(file, url, eff, got)) { setFile(null); setUrl(""); setEff(""); setGot(today); setK(x => x + 1); }
      } finally { setSending(false); }
    }}>{sending ? <><span className="spinner" aria-hidden="true" /> Mengunggah… {secs} dtk</> : "Unggah versi"}</button>
      {url && !okUrl && <span className="small" style={{ color: "var(--red)", marginLeft: 8 }}>URL harus diawali http:// atau https://</span>}</div>
    {sending && <div className="notice warn" role="status" aria-live="polite"><span>
      Berkas sedang diunggah dan dipecah per pasal{isPdf ? "; bila PDF hasil pindaian, teksnya dibaca lewat OCR dan bisa memakan waktu beberapa menit" : ""}.
      Jangan tutup atau muat ulang halaman sampai muncul pesan berhasil atau gagal.</span></div>}
  </div>;
}

/** Perbaiki tanggal berlaku versi DRAF (mis. salah isi saat unggah). Versi terbit tidak bisa diubah. */
function VersionDate({ v, busy, run }: { v: Doc["versions"][number]; busy: boolean; run: Run }) {
  const [dt, setDt] = useState(v.effective_date);
  return <div className="row" style={{ margin: "6px 0 10px" }}>
    <label className="small muted">Tanggal berlaku versi {v.version_number}</label>
    <input type="date" value={dt} onChange={e => setDt(e.target.value)} aria-label={`Tanggal berlaku versi ${v.version_number}`} />
    <button className="btn sm" disabled={busy || !dt || dt === v.effective_date}
      onClick={() => run(() => api(`/corpus/versions/${v.id}`, { method: "PATCH", body: { effective_date: dt } }), "Tanggal berlaku diperbarui.")}>Simpan tanggal</button>
  </div>;
}
/** Lengkapi URL asal versi lama (kosong / penanda seed). Sekali tersimpan, URL dikunci oleh server. */
function OriginUrlFill({ v, busy, run }: { v: Doc["versions"][number]; busy: boolean; run: Run }) {
  const [url, setUrl] = useState("");
  const valid = /^https?:\/\/\S+\.\S+/i.test(url.trim());
  return <div className="row" style={{ margin: "6px 0 10px" }}>
    <label className="small muted">URL asal versi {v.version_number}</label>
    <input type="url" placeholder="https://..." value={url} style={{ minWidth: 280 }}
      onChange={e => setUrl(e.target.value)} aria-label={`URL asal versi ${v.version_number}`} />
    <button className="btn sm" disabled={busy || !valid}
      onClick={() => run(() => api(`/corpus/versions/${v.id}/origin-url`, { method: "PATCH", body: { origin_url: url.trim() } }),
        "URL asal disimpan dan dikunci.")}>Isi URL asal</button>
    <span className="small muted">Setelah disimpan, URL tidak dapat diubah.</span>
  </div>;
}
/** Ubah data dokumen. Nomor regulasi dikunci bila dokumen pernah terbit
 *  (kewajiban & sitasi sudah memakai nomor itu); judul, jenis, dan penerbit tetap boleh diperbaiki. */
function DocEdit({ doc, busy, run, onClose }: { doc: Doc; busy: boolean; run: Run; onClose?: () => void }) {
  const [f, setF] = useState(docForm(doc));
  const [open, setOpen] = useState(!!onClose);  // dibuka dari tombol "Ubah" di daftar → langsung tampil formulir
  const frozen = doc.versions.some(v => v.state === "PUBLISHED" || v.state === "WITHDRAWN");
  // kirim hanya kolom yang berubah
  const changes = Object.fromEntries(Object.entries(f).filter(([k, v]) => v.trim() !== String((doc as any)[k] ?? "")).map(([k, v]) => [k, v.trim()]));
    // tahun → angka; tahun/tanggal/lembaran yang dikosongkan → null (server menghapus nilainya)
  const body = Object.fromEntries(Object.entries(changes).map(([k, v]) => [k, k === "year" ? (v ? Number(v) : null)
    : ["enacted_date", "promulgated_date", "gazette_ref"].includes(k) && !v ? null : v]));
  
  return <section className="panel">
    <div className="between"><h2>Data dokumen</h2>{!open && <button className="btn sm ghost" onClick={() => setOpen(true)}>Ubah</button>}</div>
    {open && <div className="form">
      <label className="field">Nomor regulasi<input value={f.canonical_number} disabled={frozen} onChange={e => setF({ ...f, canonical_number: e.target.value })} /></label>
      {frozen && <p className="small muted" style={{ margin: 0 }}>Nomor dikunci karena dokumen pernah terbit.</p>}
      <label className="field">Judul<input value={f.title_id} onChange={e => setF({ ...f, title_id: e.target.value })} /></label>
      <div className="form-2">
        <label className="field">Jenis<select value={f.instrument_type} onChange={e => setF({ ...f, instrument_type: e.target.value })}>{INSTRUMENTS.map(x => <option key={x}>{x}</option>)}</select></label>
        <label className="field">Penerbit<input value={f.issuer} onChange={e => setF({ ...f, issuer: e.target.value })} /></label>
                <label className="field">Tahun<input inputMode="numeric" maxLength={4} value={f.year} onChange={e => setF({ ...f, year: e.target.value.replace(/\D/g, "") })} placeholder="mis. 2024" /></label>
        <label className="field">Rujukan lembaran<input value={f.gazette_ref} onChange={e => setF({ ...f, gazette_ref: e.target.value })} /></label>
        <label className="field">Tanggal penetapan<input type="date" value={f.enacted_date} onChange={e => setF({ ...f, enacted_date: e.target.value })} /></label>
        <label className="field">Tanggal pengundangan<input type="date" value={f.promulgated_date} onChange={e => setF({ ...f, promulgated_date: e.target.value })} /></label>
      </div>
      <div className="row">
        <button className="btn primary sm" disabled={busy || !Object.keys(changes).length || !f.canonical_number.trim() || !f.title_id.trim()}
          onClick={async () => { if (await run(() => api(`/corpus/documents/${doc.id}`, { method: "PATCH", body }), "Data dokumen diperbarui; tercatat di jejak audit.")) { setOpen(false); onClose?.(); } }}>Simpan</button>
       <button className="btn sm ghost" onClick={() => { setOpen(false); setF(docForm(doc)); onClose?.(); }}>Batal</button>
      </div>
      {!Object.keys(changes).length && <p className="small muted" style={{ margin: 0 }}>Ubah salah satu isian untuk mengaktifkan tombol Simpan.</p>}
    </div>}
  </section>;
}
const BASIS_LABEL: Record<string, string> = { RELATIONSHIP: "relasi terkonfirmasi", DATE: "tanggal berlaku", MANUAL_OVERRIDE: "override manual" };
const OVERRIDE_STATUSES = ["IN_FORCE", "NOT_YET_IN_FORCE", "AMENDED", "PARTIALLY_REVOKED", "REVOKED", "SUPERSEDED", "SUPERSEDED_WITH_TRANSITION", "UNKNOWN"];

/** FR-RKM-010: status dokumen + dasarnya (relasi / tanggal berlaku / override). Analis dapat menetapkan status lain
 *  dengan justifikasi wajib (audit STATUS_OVERRIDE_RECORDED); SUPERSEDED_WITH_TRANSITION wajib catatan transisi. */
function DocStatus({ doc, ctx, busy, run }: { doc: Doc; ctx: Ctx; busy: boolean; run: Run }) {
  const [open, setOpen] = useState(false);
  const [f, setF] = useState({ status: doc.status, justification: "", transitional_note: doc.transitional_note || "" });
  const canOverride = canDo(ctx.me.role, "doc_status", "U") && doc.versions.some(v => v.state === "PUBLISHED");
  const swt = f.status === "SUPERSEDED_WITH_TRANSITION";
  const submit = async () => {
    if (await run(() => api(`/corpus/documents/${doc.id}/status`, { body: { status: f.status, justification: f.justification,
      transitional_note: swt ? f.transitional_note : null } }), "Status dokumen ditetapkan (override); tercatat di jejak audit.")) setOpen(false);
  };
  return <section className="panel">
    <div className="between"><h2>Status dokumen</h2><Status s={doc.status} /></div>
    <p className="small" style={{ margin: "4px 0" }}>Dasar: {doc.status_basis ? BASIS_LABEL[doc.status_basis] || doc.status_basis : "belum tercatat"}
      {doc.status_changed_at && <> · {fmtDate(doc.status_changed_at)}</>}</p>
    {doc.status_basis === "MANUAL_OVERRIDE" && doc.status_justification && <p className="small muted" style={{ margin: "4px 0" }}>Justifikasi: {doc.status_justification}</p>}
    {doc.status === "SUPERSEDED_WITH_TRANSITION" && <div className="notice warn"><span>Masa transisi, perlu telaah manusia. Catatan: {doc.transitional_note}</span></div>}
    {doc.status === "UNKNOWN" && <div className="notice warn"><span>Status tidak diketahui: dokumen ini tidak dapat disitasi dalam laporan kepatuhan yang diterbitkan.</span></div>}
    {canOverride && !open && <button className="btn sm ghost" onClick={() => setOpen(true)}>Ubah status (override)</button>}
    {open && <div className="form" style={{ marginTop: 8 }}>
      <label className="field">Status baru<select value={f.status} onChange={e => setF({ ...f, status: e.target.value })}>{OVERRIDE_STATUSES.map(x => <option key={x} value={x}>{x}</option>)}</select></label>
      <label className="field">Justifikasi (wajib)<textarea rows={2} value={f.justification} onChange={e => setF({ ...f, justification: e.target.value })} /></label>
      {swt && <label className="field">Catatan transisi (wajib)<textarea rows={2} value={f.transitional_note} onChange={e => setF({ ...f, transitional_note: e.target.value })} /></label>}
      <div className="row"><button className="btn primary sm" disabled={busy || !f.justification.trim() || (swt && !f.transitional_note.trim()) || f.status === doc.status} onClick={submit}>Simpan override</button>
        <button className="btn sm ghost" onClick={() => setOpen(false)}>Batal</button></div>
    </div>}
  </section>;
}

/** Hapus versi draf / dokumen yang belum pernah terbit; tarik (bukan hapus) versi yang sudah terbit.
 *  Konfirmasi dua langkah di dalam halaman agar tidak terhapus karena salah klik. */
function CorpusActions({ doc, busy, run, onRemoved, role }: { doc: Doc; busy: boolean; run: Run; onRemoved: (id: string) => void; role: string }) {
  // Aksi yang sedang menunggu konfirmasi (null = belum ada yang diklik)
  const [pending, setPending] = useState<{ kind: "version" | "withdraw" | "document"; id: string; label: string } | null>(null);
  // Alasan penarikan (wajib untuk "Tarik versi")
  const [reason, setReason] = useState("");
  // Dokumen yang pernah terbit tidak boleh dihapus → tombol "Hapus dokumen" disembunyikan
  const everPublished = doc.versions.some(v => v.state === "PUBLISHED" || v.state === "WITHDRAWN");
  // Dijalankan saat klik "Ya, hapus/tarik": panggil endpoint sesuai jenis aksi, lalu tutup konfirmasi bila berhasil
  const go = async () => {
    if (!pending) return;
    const ok = pending.kind === "version" ? await run(() => api(`/corpus/versions/${pending.id}`, { method: "DELETE" }), `${pending.label} dihapus.`)
      : pending.kind === "withdraw" ? await run(() => api(`/corpus/versions/${pending.id}/withdraw`, { body: { reason } }), `Penarikan ${pending.label} diajukan ke Manajer Kepatuhan.`)
      : await run(() => api(`/corpus/documents/${pending.id}`, { method: "DELETE" }), `Dokumen ${doc.canonical_number} dihapus.`);
    if (ok) { onRemoved(pending.id); setPending(null); setReason(""); }
  };
  return <div style={{ marginTop: 8 }}>
    {/* Tahap 1: tombol aksi. Versi terbit → "Tarik", versi draf → "Hapus" */}
    {!pending && <div className="row" style={{ gap: 4 }}>
      {doc.versions.map(v => v.state === "WITHDRAWN" || v.withdrawal ? null : v.state === "PUBLISHED"
        ? !canDo(role, "doc_status", "U") ? null : <button key={v.id} className="btn sm ghost" disabled={busy} onClick={() => setPending({ kind: "withdraw", id: v.id, label: `Versi ${v.version_number}` })}>Ajukan tarik v{v.version_number} </button>
        : <button key={v.id} className="btn sm ghost danger-text" disabled={busy} onClick={() => setPending({ kind: "version", id: v.id, label: `Versi ${v.version_number}` })}>Hapus v{v.version_number}</button>)}
      {!everPublished && canDo(role, "source_registry", "D") && <button className="btn sm ghost danger-text" disabled={busy} onClick={() => setPending({ kind: "document", id: doc.id, label: doc.canonical_number })}>Hapus dokumen</button>}
    </div>}
    {/* Tahap 2: kotak konfirmasi agar tidak terhapus karena salah klik */}
    {pending && <div className="decision" style={{ marginTop: 6 }}>
      <p className="small" style={{ marginTop: 0 }}>{pending.kind === "withdraw"
        ? <>Ajukan penarikan <b>{pending.label}</b> ke Manajer Kepatuhan? Setelah disetujui, versi tidak lagi dipakai pencarian, copilot, dan ekstraksi; teks & jejak auditnya tetap tersimpan, dan kewajiban/keputusan yang menyitasinya ditandai untuk ditinjau.</>        : <>Hapus <b>{pending.label}</b> secara permanen? Tindakan ini tidak dapat dibatalkan dan tercatat di jejak audit.</>}</p>
      {pending.kind === "withdraw" && <input value={reason} onChange={e => setReason(e.target.value)} placeholder="Alasan penarikan (wajib)" style={{ width: "100%", marginBottom: 6 }} />}
      <div className="row"><button className="btn sm danger" disabled={busy || (pending.kind === "withdraw" && !reason.trim())} onClick={go}>{pending.kind === "withdraw" ? "Ya, ajukan" : "Ya, hapus"}</button>
        <button className="btn sm ghost" onClick={() => { setPending(null); setReason(""); }}>Batal</button></div>
    </div>}
  </div>;
}

/** Permintaan tarik versi: semua peran melihat statusnya; Manajer Kepatuhan (bukan pengaju) menyetujui/menolak. */
function WithdrawalBox({ v, role, me, busy, run }: { v: Doc["versions"][number]; role: string; me: string; busy: boolean; run: Run }) {
  const [why, setWhy] = useState("");
  const w = v.withdrawal!;
  const decide = (outcome: string) => run(() => api(`/corpus/withdrawals/${w.id}/decision`, { body: { outcome, reason: why } }),
    outcome === "APPROVED" ? `Versi ${v.version_number} ditarik; kewajiban/keputusan yang menyitasinya ditandai untuk ditinjau.` : "Penarikan ditolak; versi tetap terbit.");
  return <div className="decision" style={{ marginTop: 6 }}>
    <p className="small" style={{ margin: 0 }}><span className="badge amber">Penarikan v{v.version_number} menunggu Manajer</span> Alasan: {w.reason}{w.requested_by ? ` · diajukan ${w.requested_by}` : ""}</p>
    {canDo(role, "doc_status", "A") && (w.requested_by_id === me
      ? <p className="small muted" style={{ marginBottom: 0 }}>Anda pengaju penarikan ini sehingga tidak dapat memutuskannya.</p>
      : <div className="row" style={{ marginTop: 6 }}><input className="grow" value={why} onChange={e => setWhy(e.target.value)} placeholder="Alasan (wajib bila ditolak)" />
        <button className="btn sm primary" disabled={busy} onClick={() => decide("APPROVED")}>Setujui penarikan</button>
        <button className="btn sm danger" disabled={busy || !why.trim()} onClick={() => decide("REJECTED")}>Tolak</button></div>)}
  </div>;
}

const CHANGE_LABEL: Record<string, string> = { TEXT_MODIFIED: "Teks diubah", PROVISION_ADDED: "Pasal ditambahkan", PROVISION_DELETED: "Pasal dihapus",
  PROVISION_RENUMBERED: "Pasal dinomori ulang" };
const SEMANTIC = ["DEADLINE_CHANGED", "OBLIGATION_ADDED", "OBLIGATION_REMOVED", "OBLIGATION_MODIFIED", "THRESHOLD_CHANGED", "SCOPE_CHANGED",
  "DEFINITION_CHANGED", "SANCTION_CHANGED", "EFFECTIVE_DATE_CHANGED", "EDITORIAL_ONLY"];
const REVIEW_STEPS: [string, string][] = [["DETECTED", "Terdeteksi"], ["IN_REVIEW", "Direviu"], ["VALIDATED", "Dinilai material"], ["MATERIAL_CONFIRMED", "Dikonfirmasi Manajer"]];
const RELATION_TYPES: [string, string][] = [["AMENDS", "AMENDS (mengubah)"], ["REVOKES", "REVOKES (mencabut)"],
  ["PARTIALLY_REVOKES", "PARTIALLY_REVOKES (mencabut sebagian)"], ["SUPERSEDES", "SUPERSEDES (menggantikan)"],
  ["REFERS_TO", "REFERS_TO (merujuk)"], ["IMPLEMENTS", "IMPLEMENTS (melaksanakan)"]];
const published = (d?: Doc) => (d?.versions || []).filter(v => v.state === "PUBLISHED");

// Halaman "Perubahan regulasi": bandingkan dua versi terbit (atas), nilai perubahan per pasal (kiri), relasi dokumen (kanan)
export function Perubahan({ ctx, initial }: { ctx: Ctx; initial?: string }) {
  const [docs, reloadDocs] = useLoad<Doc[]>(() => api("/corpus/documents"), [], ctx.notify);
  const [sets, reloadSets] = useLoad<any[]>(() => api("/corpus/changesets"), [], ctx.notify);
  const [sel, setSel] = useState<string | null>(initial || null);  // initial: dibuka dari Antrian hukum
  const [pick, setPick] = useState({ doc: "", from: "", to: "" });
  const { run, busy } = useAction(ctx.notify, reloadSets);
  const reviewer = ctx.me.role === "REGULATORY_ANALYST"; // FRD: hanya Analis yang menjalankan deteksi/perbandingan
  const multi = docs?.filter(d => published(d).length > 1) || [];
  const doc = multi.find(d => d.id === pick.doc);
  const vers = published(doc);
  // pilihan bawaan: dokumen pertama, dua versi terbit terakhir
  useEffect(() => {
    if (!pick.doc && multi.length) { const v = published(multi[0]); setPick({ doc: multi[0].id, from: v[v.length - 2].id, to: v[v.length - 1].id }); }
  }, [multi.length]);
  const chooseDoc = (id: string) => { const v = published(multi.find(d => d.id === id)); setPick({ doc: id, from: v[v.length - 2]?.id || "", to: v[v.length - 1]?.id || "" }); };
  const cmp = () => run(async () => {
    const r = await api<any>("/corpus/changes", { body: { base_version_id: pick.from, new_version_id: pick.to } });
    setSel(r.change_set_id);
  }, "Perbandingan selesai. Perubahan belum berdampak apa pun sampai dinilai dan dikonfirmasi Manajer.");
  const current = sel || sets?.[0]?.id;
  const currentSet = sets?.find(s => s.id === current);
  const relDoc = doc || docs?.find(d => d.canonical_number === currentSet?.document);
  const sameVersion = !pick.from || pick.from === pick.to;
  return <>
    <PageHead crumbs="Pusat Regulasi" title="Perubahan regulasi" intro="Diff antarversi, lalu reviu manusia: Analis memvalidasi jenis & materialitas, Manajer Kepatuhan mengonfirmasi (titik kendali 1). Peninjau Hukum menjawab eskalasi dengan posisi hukum beserta sitasi." />
    {reviewer && <section className="panel" style={{ marginBottom: 20 }}>
      {multi.length ? <div className="compare-bar">
        <label className="field">Dokumen<select value={pick.doc} onChange={e => chooseDoc(e.target.value)}>
          {multi.map(d => <option key={d.id} value={d.id}>{d.canonical_number} · {d.title_id}</option>)}</select></label>
        <label className="field">Dari<select value={pick.from} onChange={e => setPick({ ...pick, from: e.target.value })}>
          {vers.map(v => <option key={v.id} value={v.id}>v{v.version_number}</option>)}</select></label>
        <label className="field">Ke<select value={pick.to} onChange={e => setPick({ ...pick, to: e.target.value })}>
          {vers.map(v => <option key={v.id} value={v.id}>v{v.version_number}</option>)}</select></label>
        <button className="btn primary" disabled={busy || sameVersion} onClick={cmp}>Bandingkan</button>
      </div> : <p className="muted small" style={{ margin: 0 }}>Belum ada dokumen dengan dua versi terbit. Analis perlu mengunggah dan memublikasikan versi baru terlebih dahulu.</p>}
    </section>}
    <div className="cols">
      <div>{current ? <ChangeSetView key={current} id={current} ctx={ctx} onChange={reloadSets} /> : <Empty>Belum ada perbandingan versi.</Empty>}</div>
      <aside>
        {relDoc && docs && <RelasiPanel key={relDoc.id} doc={relDoc} docs={docs} ctx={ctx} onChange={reloadDocs} />}
        <section className="panel"><h2>Hasil perbandingan</h2>
          {sets?.length ? <ul className="list">{sets.map(s => <li key={s.id}><button className="rowlink" onClick={() => setSel(s.id)}>
            <div className="title">{s.document} · v{s.base_version} → v{s.new_version}</div>
            <div className="sub">{s.status === "CROSS_DOCUMENT" ? `Lintas dokumen → ${s.amended_document}` : s.status === "NO_CHANGE" ? "Tanpa perubahan (NO_CHANGE)" : `${s.total} perubahan`}{s.status !== "CROSS_DOCUMENT" && ` · ${s.unchanged} pasal tidak berubah`} · {Object.entries(s.states).map(([k, v]) => `${v} ${k.toLowerCase().replace("_", " ")}`).join(", ")}</div>
          </button></li>)}</ul> : <Empty>Belum ada.</Empty>}
        </section>
      </aside>
    </div>
  </>;
}

// Daftar kartu perubahan. Peninjau Hukum secara bawaan hanya melihat yang menunggu posisi hukum.
function ChangeSetView({ id, ctx, onChange }: { id: string; ctx: Ctx; onChange: () => void }) {
  const [cs, reload] = useLoad<any>(() => api(`/corpus/changesets/${id}`), [id], ctx.notify);
  const [all, setAll] = useState(false);
  if (!cs) return <div className="panel">Memuat…</div>;
  const legal = ctx.me.role === "LEGAL_REVIEWER";
  const shown = legal && !all ? cs.changes.filter((c: any) => c.review_state === "ESCALATED") : cs.changes;
  return <>
    <p className="small muted" style={{ margin: "0 0 10px" }}><b>{cs.document}</b> · v{cs.base_version} → v{cs.new_version} · {cs.title}<br />
      {cs.status === "CROSS_DOCUMENT" ? <>Lintas dokumen (pemicu: relasi AMENDS) · dokumen yang diubah: {cs.amended_document}</>
        : <>Cakupan: {cs.provisions_total} pasal diperhitungkan — {cs.changes.length} berubah/ditambah/dihapus, {cs.unchanged} tidak berubah</>}</p>
    {legal && <label className="small" style={{ display: "block", marginBottom: 10 }}><input type="checkbox" checked={all} onChange={e => setAll(e.target.checked)} /> Tampilkan semua perubahan (bawaan: hanya yang menunggu posisi hukum)</label>}
    {shown.length ? shown.map((c: any) => <ChangeItem key={c.id} c={c} ctx={ctx} onDone={() => { reload(); onChange(); }} />) : <Empty>{legal ? "Tidak ada eskalasi yang menunggu posisi hukum." : cs.status === "CROSS_DOCUMENT" ? `Perubahan lintas dokumen: ${cs.document} mengubah ${cs.amended_document} (v${cs.amended_version}) melalui relasi AMENDS yang telah dikonfirmasi. Tinjau pasal pengubah pada relasi tersebut.` : cs.status === "NO_CHANGE" ? `Tidak ada perubahan (NO_CHANGE): seluruh ${cs.provisions_total} pasal identik. Perbandingan ini tetap tercatat dan langsung ditutup.` : "Tidak ada perubahan."}</Empty>}
  </>;
}

// Label status kartu: indikasi sistem sebelum dinilai, keputusan manusia sesudahnya
function changeBadge(c: any) {
  if (c.review_state === "MATERIAL_CONFIRMED") return <span className="badge red">Material · dikonfirmasi</span>;
  if (c.review_state === "VALIDATED") return <span className="badge red">Material · menunggu Manajer</span>;
  if (c.review_state === "REJECTED") return <span className="badge">Bukan material</span>;
  if (c.review_state === "ESCALATED") return <span className="badge amber">Menunggu posisi hukum</span>;
  if (c.change_type === "PROVISION_RENUMBERED") return <span className="badge" title="FR-RCI-002: teks pasal sama, hanya nomornya yang berubah">Dinomori ulang · teks sama</span>;
  return c.is_material ? <span className="badge red" title="Indikasi deterministik, bukan keputusan">Material · {(CHANGE_LABEL[c.change_type] || "berubah").toLowerCase()}</span>
    : <span className="badge amber">Perlu ditinjau</span>;
}

// Satu kartu perubahan beserta tombolnya
function ChangeItem({ c, ctx, onDone }: { c: any; ctx: Ctx; onDone: () => void }) {
  const [f, setF] = useState({ semantic_type: c.change_type === "PROVISION_ADDED" ? "OBLIGATION_ADDED" : "DEADLINE_CHANGED", reason: "" });
  const [q, setQ] = useState(""), [why, setWhy] = useState(""), [cites, setCites] = useState<Cite[]>([]);
  const { run, busy } = useAction(ctx.notify, onDone);
  const role = ctx.me.role;
  const open = ["DETECTED", "IN_REVIEW"].includes(c.review_state);
  const decide = (material: boolean) => run(() => api(`/corpus/changes/${c.id}/validate`,
    { body: { material, semantic_type: material ? f.semantic_type : "EDITORIAL_ONLY", reason: f.reason } }),
    material ? "Dinilai material; menunggu konfirmasi Manajer Kepatuhan." : "Dicatat bukan material.");
  return <section className="panel change-card">
    <div className="between"><div className="row"><b className="change-title">{c.provision}</b>{changeBadge(c)}</div>
      <span className="small muted">kemiripan {c.similarity}</span></div>
    {/* diff_html di-escape di server; hanya tag <ins>/<del> yang dihasilkan */}
    {c.diff_html && <div className="verbatim" dangerouslySetInnerHTML={{ __html: c.diff_html }} />}
    {c.review_state !== "REJECTED" && c.review_state !== "ESCALATED" && <div style={{ marginTop: 8 }}><Flow steps={REVIEW_STEPS} now={c.review_state} /></div>}
    {c.review_reason && <p className="small">Dinilai oleh {c.validated_by}: {c.semantic_type} — {c.review_reason}</p>}
    {c.legal_question && <p className="small" style={{ whiteSpace: "pre-line" }}>Pertanyaan hukum: {c.legal_question}{c.legal_answer && <><br />Posisi hukum{c.legal_position_version ? ` v${c.legal_position_version}` : ""}{c.legal_reviewer ? ` (${c.legal_reviewer})` : ""}: {c.legal_answer}</>}</p>}
    {c.return_reason && <p className="small" style={{ color: "var(--red)" }}>Dikembalikan Manajer: {c.return_reason}</p>}
    {c.review_state === "MATERIAL_CONFIRMED" && <div className="notice ok"><span>Dikonfirmasi {c.confirmed_by}. Ditandai untuk ditinjau: {c.impact?.obligations?.length || 0} kewajiban, {c.impact?.applicability_decisions?.length || 0} keputusan keberlakuan, {c.impact?.controls?.length || 0} kontrol.{c.impact?.note ? ` ${c.impact.note}` : ""}</span></div>}

    {/* Maker: Analis Regulasi menilai materialitas (FRD Eksibit 26; alasan wajib, tercatat di audit) */}
    {role === "REGULATORY_ANALYST" && open && <div className="decision">
      <div className="form-2">
        <label className="field">Jenis perubahan (bila material)<select value={f.semantic_type} onChange={e => setF({ ...f, semantic_type: e.target.value })}>{SEMANTIC.map(x => <option key={x}>{x}</option>)}</select></label>
        <label className="field">Alasan (wajib)<input value={f.reason} onChange={e => setF({ ...f, reason: e.target.value })} placeholder="mis. tenggat pelaporan dipercepat" /></label>
      </div>
      <div className="row" style={{ marginTop: 10 }}>
        <button className="btn primary" disabled={busy || !f.reason} onClick={() => decide(true)}>Konfirmasi material</button>
        <button className="btn" disabled={busy || !f.reason} onClick={() => decide(false)}>Bukan material</button>
      </div>
      <div className="row" style={{ marginTop: 10 }}>
        <input className="grow" value={q} onChange={e => setQ(e.target.value)} placeholder="Ragu? Tulis pertanyaan untuk Peninjau Hukum" />
        <button className="btn" disabled={busy || !q} onClick={() => run(() => api(`/corpus/changes/${c.id}/escalate`, { body: { question: q } }), "Diteruskan ke Peninjau Hukum.")}>Eskalasi</button></div>
    </div>}
    {/* Penasihat: Peninjau Hukum menjawab eskalasi dengan posisi hukum beserta sitasi (FRD Eksibit 26) */}
    {role === "LEGAL_REVIEWER" && c.review_state === "ESCALATED" && <div className="decision"><h4>Posisi hukum</h4>
      <div className="row"><input className="grow" value={why} onChange={e => setWhy(e.target.value)} placeholder="Posisi hukum" /></div>
      <CitationPicker value={cites} onChange={setCites} />
      <div className="row" style={{ marginTop: 8 }}>
        <button className="btn primary" disabled={busy || !why || !cites.length} onClick={() => run(() => api(`/corpus/changes/${c.id}/legal-answer`, { body: { answer: why, citation_provision_version_ids: cites.map(x => x.id) } }), "Posisi hukum tercatat; perubahan kembali ke Analis untuk dinilai.")}>Kirim</button></div></div>}
    {/* Checker: Manajer Kepatuhan (titik kendali 1); server menolak bila Manajer juga penilainya */}
    {role === "COMPLIANCE_MANAGER" && c.review_state === "VALIDATED" && <div className="decision"><h4>Konfirmasi materialitas (titik kendali 1)</h4>
      <p className="small" style={{ marginTop: 0 }}>Konfirmasi akan menandai kewajiban dan keputusan keberlakuan yang menyitasi pasal ini menjadi Perlu ditinjau. Tidak ada yang disunting otomatis.</p>
      <div className="row"><input className="grow" value={why} onChange={e => setWhy(e.target.value)} placeholder="Alasan (wajib bila dikembalikan)" />
        <button className="btn primary" disabled={busy} onClick={() => run(() => api(`/corpus/changes/${c.id}/confirm-materiality`, { body: { outcome: "APPROVED", reason: why } }), "Materialitas dikonfirmasi; dampak hilir ditandai.")}>Konfirmasi material</button>
        <button className="btn danger" disabled={busy || !why} onClick={() => run(() => api(`/corpus/changes/${c.id}/confirm-materiality`, { body: { outcome: "REJECTED", reason: why } }), "Dikembalikan ke penilai.")}>Kembalikan</button></div></div>}
  </section>;
}

// FR-RKM-009 krit. 2: relasi dibaca dari sisi dokumen target sebagai relasi invers
const INVERSE_LABEL: Record<string, string> = { AMENDED_BY: "diubah oleh", REVOKED_BY: "dicabut oleh",
  PARTIALLY_REVOKED_BY: "dicabut sebagian oleh", SUPERSEDED_BY: "digantikan oleh", REFERRED_TO_BY: "dirujuk oleh", IMPLEMENTED_BY: "dilaksanakan oleh" };

/** FR-RKM-009 krit. 4: PARTIALLY_REVOKES wajib menyebut pasal dokumen TARGET yang dicabut. */
function AffectedPicker({ target, value, onChange }: { target?: Doc; value: string[]; onChange: (v: string[]) => void }) {
  const [provs, setProvs] = useState<Prov[]>([]);
  useEffect(() => { const v = published(target).pop(); if (v) api<Prov[]>(`/corpus/versions/${v.id}/provisions`).then(setProvs).catch(() => setProvs([])); else setProvs([]); }, [target?.id]);
  if (!target) return null;
  const toggle = (id: string) => onChange(value.includes(id) ? value.filter(x => x !== id) : [...value, id]);
  return <fieldset style={{ border: "1px solid var(--line)", borderRadius: 8, padding: 8 }}>
    <legend className="small"><b>Pasal {target.canonical_number} yang dicabut</b> (wajib untuk pencabutan sebagian)</legend>
    {provs.length ? <div className="row" style={{ flexWrap: "wrap", gap: 8 }}>{provs.map(p => <label key={p.provision_version_id} className="row small" style={{ gap: 4 }}>
      <input type="checkbox" checked={value.includes(p.provision_version_id)} onChange={() => toggle(p.provision_version_id)} />{p.number_label}</label>)}</div>
      : <p className="small muted" style={{ margin: 0 }}>Dokumen target belum punya versi terbit.</p>}
  </fieldset>;
}

// Status relasi (arahan mentor): Analis ajukan → (Peninjau Hukum boleh minta revisi) → Manajer setujui/tolak
const REL_STATE: Record<string, [string, string]> = {
  PROPOSED: ["Menunggu persetujuan Manajer", "amber"], REVISION_REQUESTED: ["Analis sedang melakukan revisi", "amber"],
  CONFIRMED: ["Disetujui", "green"], REJECTED: ["Ditolak", "red"],
};

export function RelasiItem({ r, provs, ctx, onDone, docs }: { r: any; provs: Prov[]; ctx: Ctx; onDone: () => void; docs?: Doc[] }) {
const { run, busy } = useAction(ctx.notify, onDone);
  const [text, setText] = useState("");                                         // catatan hukum / alasan tolak
  const [rev, setRev] = useState({ relation_type: r.relation_type, citing: r.citing_provision_version_id || "" });
  const [affected, setAffected] = useState<string[]>(r.affected_provision_version_ids || []);
  const incoming = r.direction === "INCOMING";  // dilihat dari dokumen target → tampil sebagai relasi invers
  const role = ctx.me.role;
  const legal = role === "LEGAL_REVIEWER", analyst = role === "REGULATORY_ANALYST";
  const manager = role === "COMPLIANCE_MANAGER" && r.proposed_by_id !== ctx.me.user_id;  // pengusul tidak boleh menyetujui
  const [label, tone] = REL_STATE[r.state] || [r.state, ""];
  const url = `/corpus/relationships/${r.id}`;
  return <li>
    <div className="between"><span className="small">{incoming
        ? <>{r.target} <b>{INVERSE_LABEL[r.inverse_type] || r.inverse_type}</b> {r.source}</>
        : <>{r.source} <b>{r.relation_type}</b> {r.target}</>}
      {!!r.affected_provision_version_ids?.length && <span className="muted"> · {r.affected_provision_version_ids.length} pasal terdampak</span>}
      {r.proposed_by && <span className="muted"> · diusulkan {r.proposed_by}</span>}</span>
      <span className={`badge ${tone}`} title={r.state}>{label}</span></div>
    {r.legal_note && <p className="small" style={{ margin: "4px 0" }}>Catatan hukum ({r.legal_reviewer}): {r.legal_note}</p>}
    {r.reject_reason && <p className="small" style={{ margin: "4px 0" }}>Alasan ditolak ({r.rejected_by}): {r.reject_reason}</p>}

    {legal && r.state === "PROPOSED" && <div className="form" style={{ marginTop: 6 }}>
      <label className="field">Catatan hukum<textarea rows={2} value={text} onChange={e => setText(e.target.value)} /></label>
      <div className="row">
        <button className="btn sm" disabled={busy || !text.trim()} onClick={() => run(() => api(`${url}/legal-note`, { body: { note: text } }), "Catatan hukum disimpan.")}>Simpan catatan</button>
        <button className="btn sm" disabled={busy || !text.trim()} onClick={() => run(() => api(`${url}/request-revision`, { body: { note: text } }), "Revisi diminta; menunggu Analis.")}>Minta revisi</button>
      </div></div>}

    {analyst && r.state === "REVISION_REQUESTED" && incoming && <p className="small muted" style={{ margin: "4px 0" }}>Revisi dilakukan dari halaman dokumen sumber ({r.source}).</p>}
    {analyst && r.state === "REVISION_REQUESTED" && !incoming && <div className="form" style={{ marginTop: 6 }}>
      <div className="form-2"><label className="field">Jenis relasi<select value={rev.relation_type} onChange={e => setRev({ ...rev, relation_type: e.target.value })}>{RELATION_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
        <label className="field">Pasal penetap<select value={rev.citing} onChange={e => setRev({ ...rev, citing: e.target.value })}><option value="">Pilih pasal</option>{provs.map(p => <option key={p.provision_version_id} value={p.provision_version_id}>{p.number_label}</option>)}</select></label></div>
      {rev.relation_type === "PARTIALLY_REVOKES" && <AffectedPicker target={docs?.find(d => d.id === r.target_document_id)} value={affected} onChange={setAffected} />}
      <div><button className="btn sm primary" disabled={busy || !rev.citing || (rev.relation_type === "PARTIALLY_REVOKES" && !affected.length)} onClick={() => run(() => api(`${url}/resubmit`, { body: { relation_type: rev.relation_type, citing_provision_version_id: rev.citing, ...(rev.relation_type === "PARTIALLY_REVOKES" ? { affected_provision_version_ids: affected } : {}) } }), "Relasi diajukan ulang ke Manajer.")}>Ajukan ulang</button></div></div>}
    {role === "COMPLIANCE_MANAGER" && r.state === "REVISION_REQUESTED" && <p className="small muted" style={{ margin: "4px 0" }}>Analis sedang melakukan revisi. Persetujuan dapat diberikan setelah relasi diajukan ulang.</p>}
    {manager && r.state === "PROPOSED" && <div className="form" style={{ marginTop: 6 }}>
      <label className="field">Alasan (wajib bila menolak)<input value={text} onChange={e => setText(e.target.value)} /></label>
      <div className="row">
        <button className="btn sm primary" disabled={busy} onClick={() => run(() => api(`${url}/confirm`, { method: "POST" }), "Relasi disetujui; status dokumen target diperbarui.")}>Setujui</button>
        <button className="btn sm" disabled={busy || !text.trim()} onClick={() => run(() => api(`${url}/reject`, { body: { reason: text } }), "Relasi ditolak.")}>Tolak</button>
      </div></div>}
  </li>;
}

// Panel kanan: relasi dokumen beserta pasal penetap. Analis mengusulkan; Manajer (bukan pengusul) mengonfirmasi; legal hanya membaca.
function RelasiPanel({ doc, docs, ctx, onChange }: { doc: Doc; docs: Doc[]; ctx: Ctx; onChange: () => void }) {
  const [rels, reload] = useLoad<any[]>(() => api(`/corpus/relationships?document_id=${doc.id}`), [doc.id], ctx.notify);
  const [rf, setRf] = useState({ target_document_id: "", relation_type: "AMENDS", citing: "" });
  const [affected, setAffected] = useState<string[]>([]);
  const [provs, setProvs] = useState<Prov[]>([]);
  useEffect(() => { const v = published(doc).pop(); if (v) api<Prov[]>(`/corpus/versions/${v.id}/provisions`).then(setProvs).catch(() => setProvs([])); }, [doc.id]);
  const { run, busy } = useAction(ctx.notify, () => { reload(); onChange(); });
  const partial = rf.relation_type === "PARTIALLY_REVOKES";
  const role = ctx.me.role;
  const proposer = role === "REGULATORY_ANALYST";
  return <section className="panel"><h2>Relasi dokumen</h2>
    {proposer && <p className="muted small" style={{ marginTop: 2 }}>Catat bila <b>{doc.canonical_number}</b> mengubah atau mencabut dokumen lain.</p>}
    {rels?.length ? <ul className="list">{rels.map(r => <RelasiItem key={r.id} r={r} provs={provs} docs={docs} ctx={ctx} onDone={() => { reload(); onChange(); }} />)}</ul>
      : <p className="small muted">Belum ada relasi.</p>}
    {proposer && <div className="form" style={{ marginTop: 8 }}>
      <label className="field">Dokumen ini…<select value={rf.relation_type} onChange={e => setRf({ ...rf, relation_type: e.target.value })}>{RELATION_TYPES.map(([k, l]) => <option key={k} value={k}>{l}</option>)}</select></label>
      <label className="field">Dokumen target<select value={rf.target_document_id} onChange={e => setRf({ ...rf, target_document_id: e.target.value })}><option value="">Pilih</option>{docs.filter(d => d.id !== doc.id).map(d => <option key={d.id} value={d.id}>{d.canonical_number}</option>)}</select></label>
      <label className="field">Pasal penetap<select value={rf.citing} onChange={e => setRf({ ...rf, citing: e.target.value })}><option value="">Pilih pasal</option>{provs.map(p => <option key={p.provision_version_id} value={p.provision_version_id}>{p.number_label}</option>)}</select></label>
      {partial && <AffectedPicker target={docs.find(d => d.id === rf.target_document_id)} value={affected} onChange={setAffected} />}
      <div><button className="btn primary" disabled={busy || !rf.target_document_id || !rf.citing || (partial && !affected.length)} onClick={() => run(async () => { await api("/corpus/relationships", { body: { source_document_id: doc.id, target_document_id: rf.target_document_id, relation_type: rf.relation_type, citing_provision_version_id: rf.citing, affected_provision_version_ids: partial ? affected : [] } }); setRf({ target_document_id: "", relation_type: "AMENDS", citing: "" }); setAffected([]); }, "Relasi diusulkan; menunggu konfirmasi.")}>Usulkan relasi</button></div>
      <p className="small muted" style={{ margin: 0 }}>Relasi disetujui atau ditolak oleh Manajer Kepatuhan; status dokumen berubah otomatis setelah disetujui.</p>   
  </div>}
  </section>;
}

function DocGovernance({ doc, docs, ctx, onChange }: { doc: Doc; docs: Doc[]; ctx: Ctx; onChange: () => void }) {
  // Taxonomy Label dan Relasi regulasi punya hak baca sendiri di tabel: hanya dimuat bila peran berhak membacanya
  const canLab = canDo(ctx.me.role, "taxonomy", "R"), canRel = canDo(ctx.me.role, "relationship", "R");
  const [labels, reloadL] = useLoad<any[]>(() => canLab ? api(`/corpus/documents/${doc.id}/labels`) : Promise.resolve([]), [doc.id], ctx.notify);
  const [rels, reloadR] = useLoad<any[]>(() => canRel ? api(`/corpus/relationships?document_id=${doc.id}`) : Promise.resolve([]), [doc.id], ctx.notify);
  const [rf, setRf] = useState({ target_document_id: "", relation_type: "AMENDS", citing: "" });
  const [provs, setProvs] = useState<Prov[]>([]);
  const [affected, setAffected] = useState<string[]>([]);
  // pasal penetap diambil dari versi TERBIT terakhir dokumen sumber (sitasi wajib dari versi terbit)
  useEffect(() => { const v = published(doc).pop(); if (v) api<Prov[]>(`/corpus/versions/${v.id}/provisions`).then(setProvs).catch(() => setProvs([])); else setProvs([]); }, [doc.id]);
  const { run, busy } = useAction(ctx.notify, () => { reloadL(); reloadR(); onChange(); });
  const partial = rf.relation_type === "PARTIALLY_REVOKES";
  const analyst = canDo(ctx.me.role, "taxonomy", "U");  const canAddRel = canDo(ctx.me.role, "relationship", "C");
  if (!canLab && !canRel) return null;  // peran tanpa hak baca label maupun relasi tidak melihat panel ini sama sekali
  return <section className="panel"><h2>Klasifikasi & silsilah</h2>
    {canLab && <>
    <p className="muted small" style={{ marginTop: 2 }}>Label dari taksonomi terkendali; saran aturan perlu dikonfirmasi analis.</p>
    {labels?.length ? <ul className="list">{labels.map(l => <li key={l.id} className="between"><span className="small"><b>{l.value}</b> <span className="muted">{l.dimension}</span></span>
      <span className="row"><Status s={l.state === "SUGGESTED" ? "SUBMITTED" : l.state === "CONFIRMED" ? "ACCEPTED" : "REJECTED"} />
        {analyst && l.state === "SUGGESTED" && <button className="btn sm" disabled={busy} onClick={() => run(() => api(`/corpus/labels/${l.id}/confirm`, { method: "POST" }), "Label dikonfirmasi.")}>Konfirmasi</button>}
        {canDo(ctx.me.role, "taxonomy", "D") && l.state !== "REMOVED" && <button className="btn sm ghost" disabled={busy} onClick={() => run(() => api(`/corpus/labels/${l.id}/remove`, { body: { reason: "Tidak sesuai isi dokumen" } }), "Label dihapus dengan alasan.")}>Hapus</button>}</span></li>)}</ul> : <p className="small muted">Belum ada label.</p>}
    </>}
    {canRel && <>
    <h3 style={{ fontSize: 16, marginTop: 14 }}>Relasi dokumen</h3>
    {rels?.length ? <ul className="list">{rels.map(r => <RelasiItem key={r.id} r={r} provs={provs} docs={docs} ctx={ctx} onDone={() => { reloadR(); onChange(); }} />)}</ul> : <p className="small muted">Belum ada relasi.</p>}   {canAddRel && <div className="form" style={{ marginTop: 8 }}>
      <div className="form-2"><label className="field">Dokumen ini…<select value={rf.relation_type} onChange={e => setRf({ ...rf, relation_type: e.target.value })}>{RELATION_TYPES.map(([x, l]) => <option key={x} value={x}>{l}</option>)}</select></label>
        <label className="field">Dokumen target<select value={rf.target_document_id} onChange={e => setRf({ ...rf, target_document_id: e.target.value })}><option value="">Pilih</option>{docs.filter(d => d.id !== doc.id).map(d => <option key={d.id} value={d.id}>{d.canonical_number}</option>)}</select></label></div>
      <label className="field">Pasal penetap (wajib untuk konfirmasi)<select value={rf.citing} onChange={e => setRf({ ...rf, citing: e.target.value })}><option value="">Pilih pasal</option>{provs.map(p => <option key={p.provision_version_id} value={p.provision_version_id}>{p.number_label}</option>)}</select></label>
      {partial && <AffectedPicker target={docs.find(d => d.id === rf.target_document_id)} value={affected} onChange={setAffected} />}
      <div><button className="btn" disabled={busy || !rf.target_document_id || (partial && !affected.length)} onClick={() => run(async () => { await api("/corpus/relationships", { body: { source_document_id: doc.id, target_document_id: rf.target_document_id, relation_type: rf.relation_type, citing_provision_version_id: rf.citing || null, affected_provision_version_ids: partial ? affected : [] } }); setAffected([]); }, "Relasi diusulkan.")}>Usulkan relasi</button></div>
    </div>}
    </>}
  </section>};