import { type ReactNode, useState } from "react";
import { Button } from "../../kit";
import { type NetworkStatus, money } from "../domain";
import { Term } from "./Term";

/** An EOB's figures for one claim, in cents. */
export interface EobFigures {
  provider?: string;
  network: NetworkStatus | null;
  billed: number;
  allowed: number;
  /** null when the EOB doesn't say. */
  deductibleApplied: number | null;
  planPaid: number;
  /** What the EOB says you owe; null when it doesn't say. */
  patientResponsibility: number | null;
}

export interface EobRow {
  key: string;
  label: ReactNode;
  /** Signed cents: a minus row takes away from the line above. */
  cents: number;
  minus?: boolean;
  total?: boolean;
}

export interface EobStep {
  title: string;
  rows: EobRow[];
  why: ReactNode;
}

const pct = (part: number, whole: number) => Math.round((part / whole) * 100);

/** How the billed amount becomes what you owe, one step at a time, from the EOB's own figures. */
export function eobSteps(f: EobFigures): EobStep[] {
  const out = f.network === "Out-of-network";
  const above = Math.max(0, f.billed - f.allowed);
  const deductible = f.deductibleApplied ?? 0;
  const rest = f.allowed - deductible;
  const share = Math.max(0, rest - f.planPaid);
  const costShare = deductible + share;
  const owed = costShare + (out ? above : 0);
  const steps: EobStep[] = [
    {
      title: "What was billed",
      rows: [{ key: "billed", label: <Term id="billed_amount" />, cents: f.billed }],
      why: `${f.provider ?? "The provider"} charged ${money(f.billed)}. That's the list price; with a plan, few people pay it.`,
    },
    {
      title: "What the plan allows",
      rows: [
        ...(above > 0
          ? [
              {
                key: "above",
                label: out ? (
                  <>
                    Above the allowed amount (<Term id="balance_billing">balance billing</Term>)
                  </>
                ) : (
                  <>
                    <Term id="network">Network</Term> discount
                  </>
                ),
                cents: above,
                minus: true,
              },
            ]
          : []),
        { key: "allowed", label: <Term id="allowed_amount" />, cents: f.allowed, total: true },
      ],
      why:
        above === 0
          ? `The plan allowed the full ${money(f.billed)}, so everything below is worked out from it.`
          : out
            ? `The plan only counts ${money(f.allowed)}. Out of network, the provider doesn't have to write off the other ${money(above)} and may bill you for it.`
            : `In network, the provider agreed to take the plan's rate, so they write off ${money(above)}. You never owe that part.`,
    },
  ];
  if (f.deductibleApplied !== null) {
    steps.push({
      title: "Your deductible",
      rows: [{ key: "deductible", label: <Term id="deductible_applied" />, cents: deductible }],
      why:
        deductible > 0
          ? `Your deductible wasn't met yet, so you pay the first ${money(deductible)} of the allowed amount yourself.`
          : "Nothing went to your deductible: it was already met, or this care doesn't need it.",
    });
  }
  steps.push(
    {
      title: "What the plan paid",
      rows: [{ key: "paid", label: <Term id="plan_paid" />, cents: f.planPaid, minus: true }],
      why:
        rest > 0
          ? `The plan paid ${money(f.planPaid)}, ${pct(f.planPaid, rest)}% of the ${money(rest)} ${
              f.deductibleApplied === null ? "allowed" : "left after the deductible"
            }.`
          : `The plan paid ${money(f.planPaid)}.`,
    },
    {
      title: "Your share of the rest",
      rows: [
        {
          key: "share",
          label:
            f.deductibleApplied === null ? (
              <>
                <Term id="deductible">Deductible</Term>, <Term id="copayment">copayment</Term> or{" "}
                <Term id="coinsurance">coinsurance</Term>
              </>
            ) : (
              <>
                <Term id="copayment">Copayment</Term> or <Term id="coinsurance">coinsurance</Term>
              </>
            ),
          cents: share,
        },
      ],
      why:
        share === 0
          ? "The plan paid the rest in full."
          : `You pay the other ${money(share)}, ${pct(share, rest)}% of ${money(rest)}. A percentage share is coinsurance; a flat fee, such as $30 a visit, is a copayment.`,
    },
    {
      title: "What you owe",
      rows: [
        ...(out && above > 0
          ? [
              { key: "cost-share", label: "Your share", cents: costShare },
              { key: "balance", label: <Term id="balance_billing" />, cents: above },
            ]
          : []),
        { key: "owed", label: <Term id="patient_responsibility" />, cents: owed, total: true },
      ],
      why: owedWhy(f, costShare, owed, above, out),
    },
  );
  return steps;
}

function owedWhy(f: EobFigures, costShare: number, owed: number, above: number, out: boolean) {
  const eob = f.patientResponsibility;
  const sum =
    out && above > 0
      ? `your ${money(costShare)} share plus the ${money(above)} the provider may bill you`
      : "";
  if (eob === null)
    return sum
      ? `Up to ${money(owed)}: ${sum}.`
      : `You owe ${money(owed)}. Check the bill matches it.`;
  if (eob === owed)
    return `${sum ? `${sum[0].toUpperCase()}${sum.slice(1)}. ` : ""}That matches the ${money(eob)} your EOB says you owe. Check the provider's bill matches it before paying.`;
  if (out && above > 0 && eob === costShare)
    return `Your EOB says you owe ${money(eob)}, your share. The provider may also bill you the ${money(above)} above the allowed amount, so you could owe up to ${money(owed)}.`;
  return `Your EOB says you owe ${money(eob)}, ${money(Math.abs(eob - owed))} ${
    eob > owed ? "more" : "less"
  } than these steps add up to. The difference may be care the plan doesn't cover or another adjustment; the EOB's remark codes say which.`;
}

const signed = (row: EobRow) => `${row.minus ? "−" : ""}${money(row.cents)}`;

/**
 * "Read this EOB": a guided walk from the billed amount to what you owe, one
 * step at a time, with each glossary word explained where it appears.
 */
export function EobWalkthrough({
  figures,
  title = "Read this EOB step by step",
}: {
  figures: EobFigures;
  title?: string;
}) {
  const steps = eobSteps(figures);
  const [at, setAt] = useState(0);
  const last = at === steps.length - 1;
  return (
    <section
      aria-label={title}
      className="space-y-3 rounded-3xl bg-card p-4 text-sm text-ink shadow-soft"
    >
      <div className="flex items-baseline justify-between gap-3">
        <h3 className="text-label font-semibold">{title}</h3>
        <span className="shrink-0 text-2xs text-muted">
          Step {at + 1} of {steps.length}
        </span>
      </div>
      <ol className="space-y-2">
        {steps.slice(0, at + 1).map((step, i) => {
          const current = i === at;
          return (
            <li
              key={step.title}
              className={`rounded-2xl px-3 py-2 transition-colors ${current ? "bg-pine-soft" : ""}`}
            >
              <div
                className={`mb-1 text-2xs font-semibold ${current ? "text-pine-strong" : "text-muted"}`}
              >
                {i + 1}. {step.title}
              </div>
              <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 tabular-nums">
                {step.rows.map((row) => (
                  <div key={row.key} className="contents">
                    <dt className={row.total ? "font-semibold" : ""}>
                      {row.total && "= "}
                      {row.label}
                    </dt>
                    <dd className={`text-right ${row.total ? "font-semibold" : ""}`}>
                      {signed(row)}
                    </dd>
                  </div>
                ))}
              </dl>
              <p
                aria-live={current ? "polite" : undefined}
                className={`mt-1 text-xs ${current ? "text-ink" : "text-muted"}`}
              >
                {step.why}
              </p>
            </li>
          );
        })}
      </ol>
      <div className="flex items-center justify-end gap-2">
        {at > 0 && (
          <Button variant="ghost" onClick={() => setAt(at - 1)}>
            Back
          </Button>
        )}
        <Button variant={last ? "secondary" : "primary"} onClick={() => setAt(last ? 0 : at + 1)}>
          {last ? "Start over" : "Next"}
        </Button>
      </div>
    </section>
  );
}
