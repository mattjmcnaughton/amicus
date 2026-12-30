import { Fragment, type ReactNode, useEffect, useState } from "react";
import { Notice, Pill, Skeleton, type Tone, sectionLabel } from "../../kit";
import { Term } from "../glossary/Term";
import { TERMS, type TermId } from "../glossary/terms";

export type PrepStatus = "ok" | "act" | "unknown" | "info";

/** One part of the prep: network, cost, prior authorization, referral or preventive care. */
export interface PrepSection {
  id: "network" | "cost" | "authorization" | "referral" | "preventive";
  title: string;
  status: PrepStatus;
  headline: string;
  details: string[];
  /** A glossary term shown as a tip beside the title. */
  term: string | null;
}

/** What to sort out before an upcoming visit, worked out by the server (services/visit_prep.py). */
export interface VisitPrep {
  provider: string | null;
  plan: string | null;
  sections: PrepSection[];
  askProvider: string[];
  askInsurer: string[];
  bring: string[];
  cantKnow: string[];
}

const STATUS: Record<PrepStatus, [string, Tone, boolean]> = {
  ok: ["Looks fine", "pine", false],
  act: ["Do before", "honey", false],
  unknown: ["Confirm", "stone", true],
  info: ["Good to know", "sky", false],
};

// Words in the prep's sentences that get a glossary tip, longest first. Billing
// code terms come from the billing-codes glossary entries once they exist.
const PHRASES: [string, TermId][] = (
  [
    ["Good Faith Estimate", "good_faith_estimate"],
    ["prior authorization", "preauthorization"],
    ["allowed amount", "allowed_amount"],
    ["balance billing", "balance_billing"],
    ["out-of-pocket limit", "out_of_pocket_limit"],
    ["coinsurance", "coinsurance"],
    ["copayment", "copayment"],
    ["deductible", "deductible"],
    ["referral", "referral"],
    ["HCPCS", "hcpcs"],
    ["CPT", "cpt"],
  ] as [string, string][]
).filter((p): p is [string, TermId] => p[1] in TERMS);

/** A sentence with each glossary word's first use as a term tip. */
export function withTerms(text: string): ReactNode {
  const used = new Set<string>();
  const pattern = new RegExp(`(${PHRASES.map(([p]) => p).join("|")})`, "i");
  const out: ReactNode[] = [];
  let at = 0; // each part's offset in the sentence keys it
  for (const part of text.split(pattern)) {
    const hit = PHRASES.find(([p]) => p.toLowerCase() === part.toLowerCase());
    if (hit && !used.has(hit[1])) {
      used.add(hit[1]);
      out.push(
        <Term key={at} id={hit[1]}>
          {part}
        </Term>,
      );
    } else {
      out.push(<Fragment key={at}>{part}</Fragment>);
    }
    at += part.length;
  }
  return out;
}

function List({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div className="space-y-1">
      <h4 className="text-sm font-semibold">{title}</h4>
      <ul className="list-disc space-y-1 pl-5 text-sm">
        {items.map((q) => (
          <li key={q}>{withTerms(q)}</li>
        ))}
      </ul>
    </div>
  );
}

/**
 * Before an upcoming visit: network status, what the plan suggests it'll cost,
 * prior authorization and referral, preventive care, then the questions to ask,
 * what to bring and what Amicus can't know. Chat's prepare_for_visit says the same.
 */
export function VisitPrepPanel({ load }: { load: () => Promise<VisitPrep> }) {
  const [prep, setPrep] = useState<VisitPrep>();
  const [failed, setFailed] = useState(false);
  // biome-ignore lint/correctness/useExhaustiveDependencies: loads once per opened visit
  useEffect(() => {
    let live = true;
    load().then(
      (p) => live && setPrep(p),
      () => live && setFailed(true),
    );
    return () => {
      live = false;
    };
  }, []);

  return (
    <section aria-labelledby="visit-prep" className="space-y-3">
      <div className="space-y-0.5">
        <h3 id="visit-prep" className={sectionLabel}>
          Before the visit
        </h3>
        <p className="text-sm text-muted">
          From {prep?.plan ? `${prep.plan}'s SBC` : "your plan's SBC"} and past claims. Confirm with
          the office and your insurer.
        </p>
      </div>
      {failed ? (
        <Notice>Couldn't load the prep. Try again in a moment.</Notice>
      ) : !prep ? (
        <Skeleton rows={4} />
      ) : (
        <>
          <ul className="divide-y divide-line border-y border-line">
            {prep.sections.map((s) => {
              const [label, tone, dashed] = STATUS[s.status];
              return (
                <li key={s.id} className="space-y-1 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <h4 className="font-semibold">
                      {s.term && s.term in TERMS ? (
                        <Term id={s.term as TermId}>{s.title}</Term>
                      ) : (
                        s.title
                      )}
                    </h4>
                    <Pill tone={tone} dashed={dashed}>
                      {label}
                    </Pill>
                  </div>
                  <p className="text-sm">{withTerms(s.headline)}</p>
                  {s.details.length > 0 && (
                    <details className="text-sm text-muted">
                      <summary className="tap-44 cursor-pointer font-semibold text-pine-strong">
                        Why, and what to check
                      </summary>
                      <ul className="mt-1 list-disc space-y-1 pl-5">
                        {s.details.map((d) => (
                          <li key={d}>{withTerms(d)}</li>
                        ))}
                      </ul>
                    </details>
                  )}
                </li>
              );
            })}
          </ul>
          <List title={`Ask ${prep.provider ?? "the office"}`} items={prep.askProvider} />
          <List title="Ask your insurer" items={prep.askInsurer} />
          <List title="Bring" items={prep.bring} />
          <div className="space-y-1 rounded-2xl bg-stone-soft p-3 text-sm text-muted">
            <p className="font-semibold text-ink">What Amicus can't know</p>
            <ul className="list-disc space-y-0.5 pl-5">
              {prep.cantKnow.map((c) => (
                <li key={c}>{withTerms(c)}</li>
              ))}
            </ul>
          </div>
        </>
      )}
    </section>
  );
}
