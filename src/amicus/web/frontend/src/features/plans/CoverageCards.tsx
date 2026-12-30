import type { Coverage } from "../chat/types";
import { money } from "../domain";
import { Term } from "../glossary/Term";

const KIND = {
  deductible: ["deductible", "deductible"],
  oop_limit: ["out-of-pocket limit", "out_of_pocket_limit"],
} as const;

function Bar({ applied, limit }: { applied: number; limit: number | null }) {
  const pct = limit ? Math.min(100, (applied / limit) * 100) : 0;
  return (
    <div className="meter" role="meter" aria-valuenow={applied} aria-valuemax={limit ?? undefined}>
      <span style={{ width: `${pct}%` }} />
    </div>
  );
}

/** In-network deductible and out-of-pocket progress per person, derived from the Log. */
export function CoverageCards({ coverage }: { coverage: Coverage[] }) {
  return (
    <>
      {coverage.map((c) => (
        <div key={c.plan_id} className="card coverage">
          <div className="toolbar">
            <b className="grow">
              {c.payer} {c.name}
            </b>
            <span className="lbl">
              {c.coverage_period_start} to {c.coverage_period_end} · from confirmed expenses in the
              Log
            </span>
          </div>
          <div className="coverage-grid">
            {c.progress
              .filter((p) => p.tier === "in")
              .map((p) => (
                <div key={p.kind}>
                  <div className="lbl">
                    <Term id="network">In-network</Term>{" "}
                    <Term id={KIND[p.kind][1]}>{KIND[p.kind][0]}</Term> · family{" "}
                    {money(p.family_applied)} of {p.family === null ? "unknown" : money(p.family)}
                    {p.family_rule && ` (${p.family_rule})`}
                  </div>
                  {c.covered_members.map((name) => {
                    const me = p.people[name];
                    if (!me) return null;
                    return (
                      <div key={name} className="patient">
                        <span className="who">{name}</span>
                        <Bar applied={me.applied} limit={p.individual} />
                        <span className="num">
                          {me.met
                            ? "met"
                            : `${money(me.applied)} of ${p.individual === null ? "unknown" : money(p.individual)}`}
                          {me.unknown_visits > 0 && (
                            <span className="muted"> · {me.unknown_visits} without an EOB</span>
                          )}
                        </span>
                      </div>
                    );
                  })}
                </div>
              ))}
          </div>
        </div>
      ))}
    </>
  );
}
