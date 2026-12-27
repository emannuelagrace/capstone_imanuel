export type AiReviewData = { relevant: boolean; completeness: "SUFFICIENT" | "PARTIAL" | "INSUFFICIENT"; rationale: string; missing: string[] };

/** AI pre-check of an evidence file. It is only a suggestion; a Compliance Officer decides. */
export function AiReview({ r }: { r?: AiReviewData | null }) {
  if (!r) return null;
  const verdict = !r.relevant || r.completeness === "INSUFFICIENT" ? "does not match" : r.completeness === "PARTIAL" ? "incomplete" : "matches";
  return <div className="ai small"><b>AI pre-check: {verdict}.</b> {r.rationale}{r.missing?.length > 0 && <div>Still missing: {r.missing.join(", ")}</div>}</div>;
}
