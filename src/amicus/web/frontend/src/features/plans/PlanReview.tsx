import { type ReactNode, useState } from "react";
import { Button, Card, Notice, Pill, inputClass, rowClass, rowsClass } from "../../kit";
import { Source } from "../chat/Chat";
import { CATEGORY_LABELS, type Plan, type PlanActions, type PlanEdit } from "../chat/types";
import { money, parseMoney } from "../domain";
import { Term } from "../glossary/Term";
import type { TermId } from "../glossary/terms";

interface Props {
  plan: Plan;
  /** People on the Entity; a plan covers some of them. */
  people: string[];
  actions: PlanActions;
}

const TIER = (t: string) => (t === "in" ? "In-network" : t === "out" ? "Out-of-network" : t);
const KIND = { deductible: "Deductible", oop_limit: "Out-of-pocket limit" } as const;
const KIND_TERM = { deductible: "deductible", oop_limit: "out_of_pocket_limit" } as const;
// [before, glossary term, its words, after]
const DEADLINE: Record<string, [string, TermId, string, string]> = {
  claim_filing_limit: ["File a ", "claim", "claim", " within"],
  internal_appeal: ["", "appeal", "Appeal", " a denial within"],
  external_review: ["Ask for ", "external_review", "external review", " within"],
};

function DeadlineLabel({
  parts: [before, id, words, after],
}: { parts: [string, TermId, string, string] }) {
  return (
    <>
      {before}
      <Term id={id}>{words}</Term>
      {after}
    </>
  );
}

function cost(c: Plan["cost_shares"][number]) {
  if (c.excluded) return <Term id="excluded_services">Not covered</Term>;
  const parts = [];
  if (c.copayment !== null)
    parts.push(
      <>
        {money(c.copayment)} <Term id="copayment">copayment</Term>
      </>,
    );
  if (c.coinsurance_pct !== null)
    parts.push(
      <>
        {c.coinsurance_pct}% <Term id="coinsurance">coinsurance</Term>
      </>,
    );
  if (!parts.length) return "unknown";
  if (c.deductible_applies === false)
    parts.push(
      <>
        <Term id="deductible">deductible</Term> does not apply
      </>,
    );
  return parts.map((part, i) => (
    // biome-ignore lint/suspicious/noArrayIndexKey: a fixed order that never changes
    <span key={i}>
      {i > 0 && ", "}
      {part}
    </span>
  ));
}

/** One fact about the plan: its name, its value, and the line it was read from. */
function Fact({ label, children }: { label: ReactNode; children: ReactNode }) {
  return (
    <div className={rowClass}>
      <dt className="w-40 shrink-0 text-sm text-muted">{label}</dt>
      <dd className="min-w-0 flex-1 basis-56">{children}</dd>
    </div>
  );
}

const heading = "pt-2 text-sm font-semibold";

/**
 * Every proposed plan value next to the quote and page it came from; a person
 * confirms. A confirmed plan folds to its name until someone opens it.
 */
export function PlanReview({ plan, people, actions }: Props) {
  const [error, setError] = useState("");
  const proposed = plan.status === "proposed";
  const [open, setOpen] = useState(proposed);
  const run = async (write: () => Promise<void>) => {
    setError("");
    try {
      await write();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
  };
  const edit = (e: PlanEdit) => run(() => actions.edit(plan.id, e));
  const year = (field: "coverage_period_start" | "coverage_period_end") => (
    <input
      type="date"
      aria-label={
        field === "coverage_period_start" ? "Coverage period starts" : "Coverage period ends"
      }
      className={`${inputClass} !w-auto`}
      defaultValue={plan[field] ?? ""}
      disabled={!proposed}
      onBlur={(e) =>
        e.target.value !== (plan[field] ?? "") &&
        edit({ target: "plan", field, value: e.target.value || null })
      }
    />
  );

  return (
    <Card tone={proposed ? "plum" : "plain"} className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold">
            {plan.payer} {plan.name}
          </h3>
          <p className="text-sm text-muted">
            Covers {plan.covered_members.join(", ") || "no one yet"}
          </p>
        </div>
        {proposed ? (
          <Pill tone="plum" dashed>
            Proposed
          </Pill>
        ) : (
          <Pill tone="pine" icon="check">
            Confirmed
          </Pill>
        )}
      </div>
      {!proposed && (
        <Button
          variant="ghost"
          className="-ml-2.5"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          {open ? "Hide the plan's details" : "Show the plan's details"}
        </Button>
      )}
      {open && (
        <>
          <dl className={rowsClass}>
            <Fact label="Plan type">
              {plan.plan_type.toUpperCase()}
              {plan.hdhp && (
                <>
                  {" · HSA-qualified "}
                  <Term id="hdhp">HDHP</Term>
                </>
              )}
              <Source p={plan.provenance.plan_type} />
            </Fact>
            <Fact label={<Term id="coverage_period" />}>
              <span className="flex flex-wrap items-center gap-2">
                {year("coverage_period_start")} to {year("coverage_period_end")}
              </span>
            </Fact>
            <Fact label="Covered members">
              <span className="flex flex-wrap gap-x-4 gap-y-1">
                {people.map((p) => (
                  <label key={p} className="flex min-h-8 items-center gap-2">
                    <input
                      type="checkbox"
                      className="size-4 accent-[var(--color-pine)]"
                      disabled={!proposed}
                      checked={plan.covered_members.includes(p)}
                      onChange={(e) =>
                        edit({
                          target: "plan",
                          field: "covered_members",
                          value: e.target.checked
                            ? [...plan.covered_members, p]
                            : plan.covered_members.filter((x) => x !== p),
                        })
                      }
                    />
                    {p}
                  </label>
                ))}
              </span>
              <Source p={plan.provenance.covered_members} />
            </Fact>
            <Fact label="Group number">
              {plan.group_number ?? "unknown"}
              <Source p={plan.provenance.group_number} />
            </Fact>
            <Fact label={<Term id="ucr">Out-of-network allowed amount</Term>}>
              {plan.oon_basis === "medicare_pct" && plan.oon_basis_pct
                ? `${plan.oon_basis_pct}% of Medicare`
                : plan.oon_basis.replace(/_/g, " ")}
              <Source p={plan.provenance.oon_basis} />
            </Fact>
          </dl>

          <h4 className={heading}>Deductibles and out-of-pocket limits</h4>
          <ul className={rowsClass}>
            {plan.accumulators.map((a) => {
              const label = `${TIER(a.tier)} ${KIND[a.kind]} ${a.scope}`;
              return (
                <li key={a.id} className={rowClass}>
                  <span className="min-w-0 flex-1 basis-48">
                    {TIER(a.tier)} <Term id={KIND_TERM[a.kind]}>{KIND[a.kind].toLowerCase()}</Term>,{" "}
                    {a.scope}
                    {a.scope === "family" && a.family_rule && ` (${a.family_rule})`}
                    <Source p={Object.values(a.provenance)[0]} />
                  </span>
                  <input
                    aria-label={label}
                    inputMode="decimal"
                    className={`${inputClass} !w-28 text-right`}
                    disabled={!proposed}
                    defaultValue={a.amount === null ? "" : (a.amount / 100).toFixed(2)}
                    onBlur={(e) => {
                      const value = e.target.value ? parseMoney(e.target.value) : null;
                      if (value !== a.amount)
                        edit({ target: "accumulator", target_id: a.id, field: "amount", value });
                    }}
                  />
                </li>
              );
            })}
          </ul>

          <h4 className={heading}>What you pay</h4>
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-2xs text-muted">
                  <th className="py-2 pr-3 font-semibold">Care</th>
                  <th className="py-2 pr-3 font-semibold">
                    <Term id="network" />
                  </th>
                  <th className="py-2 font-semibold">
                    <Term id="out_of_network" />
                  </th>
                </tr>
              </thead>
              <tbody>
                {[...new Set(plan.cost_shares.map((c) => c.category))].map((category) => {
                  const cell = (tier: string) => {
                    const c = plan.cost_shares.find(
                      (x) => x.category === category && x.tier === tier,
                    );
                    return c ? (
                      <td
                        className="border-t border-line py-2 pr-3 align-top"
                        title={Object.values(c.provenance)[0]?.quote}
                      >
                        {cost(c)}
                        {c.preauthorization && (
                          <span className="mt-1 block">
                            <Pill tone="honey">
                              <Term id="preauthorization" />
                            </Pill>
                          </span>
                        )}
                      </td>
                    ) : (
                      <td className="border-t border-line py-2 pr-3 align-top text-muted">
                        unknown
                      </td>
                    );
                  };
                  return (
                    <tr key={category}>
                      <td className="border-t border-line py-2 pr-3 align-top font-semibold">
                        {CATEGORY_LABELS[category] ?? category}
                      </td>
                      {cell("in")}
                      {cell("out")}
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>

          {plan.deadlines.length > 0 && (
            <>
              <h4 className={heading}>Deadlines</h4>
              <dl className={rowsClass}>
                {plan.deadlines.map((d) => (
                  <Fact
                    key={d.id}
                    label={DEADLINE[d.kind] ? <DeadlineLabel parts={DEADLINE[d.kind]} /> : d.kind}
                  >
                    {d.window_days === null ? "unknown" : `${d.window_days} days`}
                    <Source p={Object.values(d.provenance)[0]} />
                  </Fact>
                ))}
              </dl>
            </>
          )}
        </>
      )}

      {error && <Notice>{error}</Notice>}
      {proposed && (
        <div className="space-y-2 pt-1">
          <p className="text-sm text-muted">
            Nothing counts toward deductibles or estimates until you confirm.
          </p>
          <div className="-mx-1.5 flex flex-wrap items-center gap-1">
            <Button
              variant="primary"
              className="mx-1.5"
              onClick={() => run(() => actions.confirm(plan.id))}
            >
              Confirm plan
            </Button>
            <Button variant="ghost" onClick={() => run(() => actions.discard(plan.id))}>
              Dismiss
            </Button>
          </div>
        </div>
      )}
    </Card>
  );
}
