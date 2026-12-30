// A service line's billing codes in plain language: what each says, where the
// words come from and what it can mean for the charge. Amicus explains CPT and
// revenue codes by range in its own words, since their official text is licensed.
import { Notice } from "../../kit";
import type { CodeExplanation, Expense, ServiceLine } from "../domain";
import { Term } from "../glossary/Term";
import type { TermId } from "../glossary/terms";

/** The procedure code as a bill prints it, with its modifiers: "99214-25". */
export const codeText = (l: Pick<ServiceLine, "code" | "modifiers" | "revenueCode">) =>
  [l.code || l.revenueCode, ...l.modifiers].filter(Boolean).join("-");

const TERM: Record<CodeExplanation["kind"], TermId | null> = {
  cpt: "cpt",
  hcpcs: "hcpcs",
  dental: null,
  modifier: "modifier",
  revenue: "revenue_code",
  icd10cm: "icd10cm",
  pos: "place_of_service",
};

function Label({ e }: { e: CodeExplanation }) {
  const term = TERM[e.kind];
  return (
    <span className="text-2xs font-semibold uppercase tracking-wide text-muted">
      {term ? <Term id={term}>{e.label}</Term> : e.label}
    </span>
  );
}

/** Each code on a line, with its title; the detail and what to ask open below. */
export function LineCodes({ line }: { line: ServiceLine }) {
  if (!line.explanations.length) return null;
  return (
    <div className="space-y-1.5">
      <ul className="space-y-1.5">
        {line.explanations.map((e, i) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: a line can list one code twice
          <li key={i} className="text-xs">
            <details className="group">
              <summary className="flex cursor-pointer list-none flex-wrap items-baseline gap-x-1.5 [&::-webkit-details-marker]:hidden">
                <code className="font-semibold text-ink">{e.code}</code>
                <Label e={e} />
                <span className="min-w-0 text-ink">{e.title}</span>
                {e.implication && <span className="font-semibold text-honey">Worth asking</span>}
                <span className="text-pine-strong group-open:hidden">More</span>
              </summary>
              <div className="mt-1 space-y-1 border-l-2 border-line pl-2.5">
                {e.detail && <p>{e.detail}</p>}
                {e.implication && <p className="text-honey">{e.implication}</p>}
                <p className="text-muted">Source: {e.source}</p>
              </div>
            </details>
          </li>
        ))}
      </ul>
      {line.flags.map((f) => (
        <Notice key={f} tone="honey">
          {f}
        </Notice>
      ))}
    </div>
  );
}

/** A claim's codes on one line each, for the visit sheet. */
export function ClaimCodes({ claim }: { claim: Expense }) {
  const lines = claim.serviceLines.filter((l) => l.explanations.length);
  if (!lines.length) return null;
  return (
    <ul className="space-y-0.5 text-xs">
      {lines.map((l, i) => {
        const main = l.explanations[0];
        return (
          // biome-ignore lint/suspicious/noArrayIndexKey: lines have no id and are replaced together
          <li key={i} className="flex flex-wrap gap-x-1.5">
            <code className="font-semibold">{codeText(l)}</code>
            <span className="min-w-0 text-muted">{main.title}</span>
          </li>
        );
      })}
      {(claim.codeFlags ?? []).map((f) => (
        <li key={f} className="text-honey">
          {f}
        </li>
      ))}
    </ul>
  );
}
