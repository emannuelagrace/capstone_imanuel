export type AiReviewData = { relevant: boolean; completeness: "SUFFICIENT" | "PARTIAL" | "INSUFFICIENT"; rationale: string; missing: string[] };

export function AiReview({ r }: { r?: AiReviewData | null }) {
  if (!r) return null;
  const verdict = !r.relevant || r.completeness === "INSUFFICIENT" ? "Tidak sesuai"
    : r.completeness === "PARTIAL" ? "Kurang" : "Cocok";
  return <div className="small" style={{ marginTop: 4 }}>
    <b>Saran AI: {verdict}</b>. {r.rationale}
    {r.missing?.length > 0 && <div>Yang perlu dilengkapi: {r.missing.join(", ")}</div>}
  </div>;
}