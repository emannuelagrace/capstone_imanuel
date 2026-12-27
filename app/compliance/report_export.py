"""Ekspor laporan kepatuhan ke PDF, Word (.docx), dan CSV dalam bahasa Indonesia atau Inggris (Q-08).

Label diterjemahkan; ringkasan kewajiban dan kutipan pasal tetap teks aslinya karena itulah rekamannya (DRR-12)."""
import csv
import html
import io
from datetime import datetime

T = {
    "id": {"title": "Laporan Kepatuhan", "org": "Organisasi", "asat": "Posisi per", "period": "Periode", "scope": "Lingkup", "all": "Seluruh peraturan",
           "state": "Status laporan", "issued": "Diterbitkan oleh", "generated": "Disusun oleh", "summary": "Ringkasan",
           "active": "Kewajiban aktif", "effective": "Dengan kontrol efektif", "score": "Skor kepatuhan", "gaps": "Tanpa kontrol",
           "open": "Temuan terbuka", "overdue": "Tindakan terlambat", "coverage": "Cakupan kontrol", "inventory": "Daftar kewajiban",
           "obligation": "Kewajiban", "citation": "Sitasi", "owner": "Pemilik", "cov": "Cakupan", "eff": "Efektif", "verbatim": "Bunyi pasal",
           "findings": "Temuan", "sev": "Tingkat", "st": "Status", "target": "Target", "assess": "Hasil asesmen", "control": "Kontrol",
           "design": "Desain", "oper": "Operasional", "changes": "Perubahan peraturan", "pending": "Belum tuntas", "disclaimer": "Penafian",
           "withdrawn": "LAPORAN INI SUDAH DITARIK. Alasan", "superseded": "Laporan ini sudah digantikan oleh laporan yang lebih baru.",
           "draft": "DRAF - belum diterbitkan", "none": "Tidak ada.", "warn": "Peringatan kualitas korpus", "yes": "Ya", "no": "Tidak",
           "material": "perubahan material", "version": "versi", "synthetic": "teks sintetis"},
    "en": {"title": "Compliance Report", "org": "Organisation", "asat": "As at", "period": "Period", "scope": "Scope", "all": "All regulations",
           "state": "Report status", "issued": "Issued by", "generated": "Prepared by", "summary": "Summary",
           "active": "Active obligations", "effective": "With effective control", "score": "Compliance score", "gaps": "Without control",
           "open": "Open findings", "overdue": "Overdue actions", "coverage": "Control coverage", "inventory": "Obligation inventory",
           "obligation": "Obligation", "citation": "Citation", "owner": "Owner", "cov": "Coverage", "eff": "Effective", "verbatim": "Provision text (Indonesian original)",
           "findings": "Findings", "sev": "Severity", "st": "Status", "target": "Target", "assess": "Assessment results", "control": "Control",
           "design": "Design", "oper": "Operating", "changes": "Regulatory changes", "pending": "Pending items", "disclaimer": "Disclaimer",
           "withdrawn": "THIS REPORT HAS BEEN WITHDRAWN. Reason", "superseded": "This report has been superseded by a newer report.",
           "draft": "DRAFT - not issued", "none": "None.", "warn": "Corpus quality warnings", "yes": "Yes", "no": "No",
           "material": "material changes", "version": "version", "synthetic": "synthetic text"},
}
MEDIA = {"pdf": "application/pdf", "csv": "text/csv; charset=utf-8",
         "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def _sections(r: dict, L: dict, lang: str) -> list[tuple]:
    """Isi laporan sebagai daftar blok netral: ('h'|'p'|'warn'|'table', ...). Dipakai bersama oleh PDF dan Word."""
    p, m = r["payload"], r["payload"].get("metrics") or {}
    sc = p.get("scope") or {}
    out: list[tuple] = []
    if r["state"] == "WITHDRAWN":
        out.append(("warn", f"{L['withdrawn']}: {r.get('withdrawn_reason') or '-'}"))
    elif r["state"] == "SUPERSEDED":
        out.append(("warn", L["superseded"]))
    elif r["state"] != "ISSUED":
        out.append(("warn", L["draft"]))
    period = f"{sc['period_start']} - {sc.get('period_end') or '-'}" if sc.get("period_start") else {"id": "tidak dibatasi", "en": "not restricted"}[lang]
    out.append(("table", None, [[L["org"], sc.get("organisation") or "-"], [L["asat"], (sc.get("as_at") or "")[:16].replace("T", " ") + " UTC"],
                                [L["period"], period], [L["scope"], ", ".join(sc.get("documents") or []) or L["all"]],
                                [L["state"], r["state"]], [L["generated"], r.get("generated_by") or "-"], [L["issued"], r.get("issued_by") or "-"]]))
    out += [("h", L["summary"]), ("table", None, [
        [L["active"], m.get("active_obligations", 0)], [L["effective"], m.get("with_effective_control", 0)],
        [L["score"], f"{m.get('compliance_score_percent', 0)}%"], [L["gaps"], m.get("gaps", 0)],
        [L["open"], m.get("open_findings", 0)], [L["overdue"], m.get("overdue_actions", 0)]])]
    for w in (p.get("corpus_basis") or {}).get("quality_warnings") or []:
        if lang == "id":
            out.append(("p", f"{L['warn']}: {w}"))
    out.append(("h", L["inventory"]))
    rows = []
    for i in p.get("obligation_inventory") or []:
        c = i["citation"]
        cite = f"{c['canonical_number']} {c['number_label']}" + (f" {c['citation_unit']}" if c.get("citation_unit") else "") + f" ({L['version']} {c['version_number']})"
        if c.get("is_synthetic"):
            cite += f" [{L['synthetic']}]"
        rows.append([i.get("summary") or "-", cite, i.get("owner") or "-", i.get("coverage") or "-", L["yes"] if i.get("effective") else L["no"], c.get("verbatim") or ""])
    out.append(("table", [L["obligation"], L["citation"], L["owner"], L["cov"], L["eff"], L["verbatim"]], rows) if rows else ("p", L["none"]))
    out.append(("h", L["assess"]))
    rows = [[a["control"], a["design_result"] or "-", a["operating_result"] or "-", a["state"]] for a in p.get("assessment_results") or []]
    out.append(("table", [L["control"], L["design"], L["oper"], L["st"]], rows) if rows else ("p", L["none"]))
    out.append(("h", L["findings"]))
    rows = [[f.get("title") or "-", f["severity"], f["state"], f.get("owner") or "-", f.get("target_closure_date") or "-"] for f in p.get("findings") or []]
    out.append(("table", [L["findings"], L["sev"], L["st"], L["owner"], L["target"]], rows) if rows else ("p", L["none"]))
    out.append(("h", L["changes"]))
    ch = p.get("regulatory_changes") or []
    out += [("p", f"{c['canonical_number']}: v{c['base_version']} - v{c['new_version']}, {c['material_changes']} {L['material']}") for c in ch] or [("p", L["none"])]
    out.append(("h", L["pending"]))
    pend = [f"{k}: {len(v)}" for k, v in (p.get("pending") or {}).items() if v]
    out.append(("p", "; ".join(pend) or L["none"]))
    out += [("h", L["disclaimer"]), ("p", p.get("disclaimer_en") if lang == "en" and p.get("disclaimer_en") else p.get("disclaimer") or "-")]
    return out


def _pdf(title: str, blocks: list[tuple]) -> bytes:
    import pymupdf
    e = html.escape
    parts = [f"<h1>{e(title)}</h1>"]
    for b in blocks:
        if b[0] == "h":
            parts.append(f"<h2>{e(b[1])}</h2>")
        elif b[0] == "p":
            parts.append(f"<p>{e(str(b[1]))}</p>")
        elif b[0] == "warn":
            parts.append(f'<p class="warn">{e(str(b[1]))}</p>')
        elif b[1]:  # baris panjang ditulis sebagai kartu agar kutipan pasal tetap terbaca di kertas A4
            for row in b[2]:
                parts.append(f"<p><b>{e(str(row[0]))}</b><br/>" + "<br/>".join(
                    f"<i>{e(str(h))}:</i> {e(str(v))}" for h, v in zip(b[1][1:], row[1:])) + "</p>")
        else:
            parts.append("<p>" + "<br/>".join(f"<b>{e(str(k))}:</b> {e(str(v))}" for k, v in b[2]) + "</p>")
    css = "body{font-family:sans-serif;font-size:10.5pt;line-height:1.35} h1{font-size:18pt} h2{font-size:13pt;margin-top:14pt} .warn{color:#b42318;font-weight:bold}"
    story, buf = pymupdf.Story(html="".join(parts), user_css=css), io.BytesIO()
    writer, page = pymupdf.DocumentWriter(buf), pymupdf.paper_rect("a4")
    more = 1
    while more:
        dev = writer.begin_page(page)
        more, _ = story.place(page + (50, 50, -50, -50))
        story.draw(dev)
        writer.end_page()
    writer.close()
    return buf.getvalue()


def _docx(title: str, blocks: list[tuple]) -> bytes:
    from docx import Document
    from docx.shared import Pt, RGBColor
    d = Document()
    d.styles["Normal"].font.size = Pt(11)
    d.add_heading(title, 0)
    for b in blocks:
        if b[0] == "h":
            d.add_heading(b[1], 1)
        elif b[0] == "p":
            d.add_paragraph(str(b[1]))
        elif b[0] == "warn":
            run = d.add_paragraph().add_run(str(b[1]))
            run.bold, run.font.color.rgb = True, RGBColor(0xB4, 0x23, 0x18)
        else:
            head, rows = b[1], b[2]
            t = d.add_table(rows=1 if head else 0, cols=len(head or rows[0]), style="Table Grid")
            if head:
                for c, h in zip(t.rows[0].cells, head):
                    c.paragraphs[0].add_run(str(h)).bold = True
            for row in rows:
                for c, v in zip(t.add_row().cells, row):
                    c.text = str(v)
            d.add_paragraph()
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def _cell(v) -> str:
    """Cegah formula injection saat CSV dibuka di spreadsheet."""
    s = "" if v is None else str(v)
    return "'" + s if s[:1] in ("=", "+", "-", "@", "\t") else s


def _csv(r: dict, L: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["obligation_id", L["obligation"], L["citation"], L["version"], L["owner"], L["cov"], L["eff"], L["verbatim"]])
    for i in r["payload"].get("obligation_inventory") or []:
        c = i["citation"]
        w.writerow([_cell(x) for x in (i["obligation_id"], i.get("summary"), f"{c['canonical_number']} {c['number_label']}", c["version_number"],
                                       i.get("owner"), i.get("coverage"), L["yes"] if i.get("effective") else L["no"], c.get("verbatim"))])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


def render(report: dict, fmt: str, lang: str) -> tuple[bytes, str]:
    L = T[lang]
    if fmt == "csv":
        return _csv(report, L), MEDIA[fmt]
    title = f"{L['title']}: {report['title']}"
    blocks = _sections(report, L, lang)
    blocks.append(("p", f"RCIP · {datetime.now():%Y-%m-%d %H:%M}"))
    return (_pdf if fmt == "pdf" else _docx)(title, blocks), MEDIA[fmt]
