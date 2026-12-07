import { useState } from "react";
import { Chip } from "../../ui";
import { Source } from "../chat/Chat";
import { CATEGORY_LABELS, type Plan, type PlanActions, type PlanEdit } from "../chat/types";
import { money, parseMoney } from "../domain";

interface Props {
  plan: Plan;
  /** People on the Entity; a plan covers some of them. */
  people: string[];
  actions: PlanActions;
}

const TIER = (t: string) => (t === "in" ? "In-network" : t === "out" ? "Out-of-network" : t);
const KIND = { deductible: "Deductible", oop_limit: "Out-of-pocket limit" } as const;
const DEADLINE: Record<string, string> = {
  claim_filing_limit: "File a claim within",
  internal_appeal: "Appeal a denial within",
  external_review: "Ask for external review within",
};

function cost(c: Plan["cost_shares"][number]) {
  if (c.excluded) return "Not covered";
  const parts = [];
  if (c.copayment !== null) parts.push(`${money(c.copayment)} copayment`);
  if (c.coinsurance_pct !== null) parts.push(`${c.coinsurance_pct}% coinsurance`);
  if (!parts.length) return "unknown";
  if (c.deductible_applies === false) parts.push("deductible does not apply");
  return parts.join(", ");
}

/** Every proposed plan value next to the quote and page it came from; a person confirms. */
export function PlanReview({ plan, people, actions }: Props) {
  const [error, setError] = useState("");
  const proposed = plan.status === "proposed";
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
      defaultValue={plan[field] ?? ""}
      disabled={!proposed}
      onBlur={(e) =>
        e.target.value !== (plan[field] ?? "") &&
        edit({ target: "plan", field, value: e.target.value || null })
      }
    />
  );

  return (
    <div className="card plan">
      <div className="toolbar">
        <h2 className="grow">
          {plan.payer} {plan.name}
        </h2>
        <Chip tone={proposed ? "wait" : "ok"}>{proposed ? "proposed" : "confirmed"}</Chip>
      </div>
      <div className="kv">
        <div>Plan type</div>
        <div>
          {plan.plan_type.toUpperCase()}
          {plan.hdhp && " · HSA-qualified HDHP"} <Source p={plan.provenance.plan_type} />
        </div>
        <div>Coverage period</div>
        <div className="toolbar">
          {year("coverage_period_start")} to {year("coverage_period_end")}
        </div>
        <div>Covered members</div>
        <div className="toolbar">
          {people.map((p) => (
            <label key={p} className="toolbar" style={{ gap: 4 }}>
              <input
                type="checkbox"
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
          <Source p={plan.provenance.covered_members} />
        </div>
        <div>Group number</div>
        <div>
          {plan.group_number ?? "unknown"} <Source p={plan.provenance.group_number} />
        </div>
        <div>Out-of-network allowed amount</div>
        <div>
          {plan.oon_basis === "medicare_pct" && plan.oon_basis_pct
            ? `${plan.oon_basis_pct}% of Medicare`
            : plan.oon_basis.replace(/_/g, " ")}{" "}
          <Source p={plan.provenance.oon_basis} />
        </div>
      </div>

      <h3 style={{ marginTop: 14 }}>Deductibles and out-of-pocket limits</h3>
      <table className="compact">
        <thead>
          <tr>
            <th>Network</th>
            <th>Limit</th>
            <th>Applies to</th>
            <th className="num">Amount</th>
            <th>Source</th>
          </tr>
        </thead>
        <tbody>
          {plan.accumulators.map((a) => (
            <tr key={a.id}>
              <td>{TIER(a.tier)}</td>
              <td>{KIND[a.kind]}</td>
              <td>
                {a.scope}
                {a.scope === "family" && a.family_rule && ` (${a.family_rule})`}
              </td>
              <td className="num">
                <input
                  aria-label={`${TIER(a.tier)} ${KIND[a.kind]} ${a.scope}`}
                  className="money"
                  disabled={!proposed}
                  defaultValue={a.amount === null ? "" : (a.amount / 100).toFixed(2)}
                  onBlur={(e) => {
                    const value = e.target.value ? parseMoney(e.target.value) : null;
                    if (value !== a.amount)
                      edit({ target: "accumulator", target_id: a.id, field: "amount", value });
                  }}
                />
              </td>
              <td className="wrap">
                <Source p={Object.values(a.provenance)[0]} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      <h3 style={{ marginTop: 14 }}>What you pay</h3>
      <table className="compact">
        <thead>
          <tr>
            <th>Care</th>
            <th>In-network</th>
            <th>Out-of-network</th>
          </tr>
        </thead>
        <tbody>
          {[...new Set(plan.cost_shares.map((c) => c.category))].map((category) => {
            const cell = (tier: string) => {
              const c = plan.cost_shares.find((x) => x.category === category && x.tier === tier);
              return c ? (
                <td className="wrap" title={Object.values(c.provenance)[0]?.quote}>
                  {cost(c)}
                  {c.preauthorization && (
                    <>
                      {" "}
                      <Chip tone="wait">preauthorization</Chip>
                    </>
                  )}
                </td>
              ) : (
                <td className="muted">unknown</td>
              );
            };
            return (
              <tr key={category}>
                <td>{CATEGORY_LABELS[category] ?? category}</td>
                {cell("in")}
                {cell("out")}
              </tr>
            );
          })}
        </tbody>
      </table>

      {plan.deadlines.length > 0 && (
        <>
          <h3 style={{ marginTop: 14 }}>Deadlines</h3>
          <div className="kv">
            {plan.deadlines.map((d) => (
              <div key={d.id} style={{ display: "contents" }}>
                <div>{DEADLINE[d.kind] ?? d.kind}</div>
                <div>
                  {d.window_days === null ? "unknown" : `${d.window_days} days`}{" "}
                  <Source p={Object.values(d.provenance)[0]} />
                </div>
              </div>
            ))}
          </div>
        </>
      )}

      {error && <p className="err">{error}</p>}
      {proposed && (
        <div className="toolbar" style={{ marginTop: 12 }}>
          <span className="grow muted" style={{ fontSize: 12 }}>
            Nothing counts toward deductibles or estimates until you confirm.
          </span>
          <button
            type="button"
            className="btn ghost"
            onClick={() => run(() => actions.discard(plan.id))}
          >
            Discard
          </button>
          <button type="button" className="btn" onClick={() => run(() => actions.confirm(plan.id))}>
            Confirm plan
          </button>
        </div>
      )}
    </div>
  );
}
