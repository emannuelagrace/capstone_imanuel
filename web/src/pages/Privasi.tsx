import { PageHead } from "../ui";

const PARTS: [string, string][] = [
  ["What is recorded", "Your username, role, sign-in times, network address, browser type, and the actions you take in the application. The audit trail needs these records, and nobody can edit or delete them."],
  ["What is kept in your browser", "Only your sign-in session. It is removed when you sign out or close the tab. The application sets no advertising or tracking cookies, so there is no cookie choice to make."],
  ["How AI is used", "AI drafts summaries, obligations, and report text from regulatory text. Evidence files and findings stay inside the platform unless the System Administrator allows AI to read them. People make every decision."],
  ["Evidence files", "Upload synthetic data only. Do not upload real customer or personal data."],
  ["Who can see your data", "Each role sees only the records it needs. Roles with audit access can read the audit trail."],
];
export function Privasi() {
  return <><PageHead title="Privacy and data" intro="What this application records, why, and who can see it." /><article className="panel" style={{ gap: 28 }}>{PARTS.map(([t, x]) => <section key={t} className="tight"><h2>{t}</h2><p style={{ maxWidth: "70ch" }}>{x}</p></section>)}</article></>;
}
