import type { ReactNode } from "react";
import type { Coverage } from "../chat/types";
import { type Expense, money } from "../domain";
import { Term } from "../glossary/Term";
import type { TermId } from "../glossary/terms";

type Progress = Coverage["progress"][number];

function Meter({
  label,
  term,
  applied,
  limit,
  met,
}: { label: string; term: TermId; applied: number; limit: number | null; met?: boolean }) {
  const pct = limit ? Math.min(100, (applied / limit) * 100) : 0;
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap justify-between gap-x-2 text-xs">
        {/* Above the card's stretched button, so the tip opens instead of choosing the card. */}
        <span className="relative z-10 text-muted">
          <Term id={term}>{label}</Term>
        </span>
        <span className="whitespace-nowrap font-semibold">
          {met ? "Met" : `${money(applied)} of ${limit === null ? "not known yet" : money(limit)}`}
        </span>
      </div>
      <div
        role="meter"
        aria-label={label}
        aria-valuenow={applied}
        aria-valuemin={0}
        aria-valuemax={limit ?? undefined}
        className="h-1.5 overflow-hidden rounded-full bg-ground-deep"
      >
        <div className="h-full rounded-full bg-pine" style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/**
 * In-network deductible and out-of-pocket progress, one card per person and one
 * for the family. Choosing a card shows only that person's visits.
 */
export function CoverageMeters({
  coverage,
  expenses,
  person,
  onPerson,
}: {
  coverage: Coverage[];
  /** The Log's claims, to say which ones the meters leave out and why. */
  expenses: Expense[];
  person: string;
  onPerson: (person: string) => void;
}) {
  return (
    <>
      {coverage.map((c) => {
        const inNetwork = c.progress.filter((p) => p.tier === "in");
        const ded = inNetwork.find((p) => p.kind === "deductible");
        const oop = inNetwork.find((p) => p.kind === "oop_limit");
        const meters = (who: string | null) =>
          (
            [
              ["Deductible", "deductible", ded],
              ["Out-of-pocket", "out_of_pocket_limit", oop],
            ] as [string, TermId, Progress | undefined][]
          ).map(([label, term, p]) => {
            if (!p) return null;
            if (who === null) {
              return (
                <Meter
                  key={label}
                  label={label}
                  term={term}
                  applied={p.family_applied}
                  limit={p.family}
                />
              );
            }
            const me = p.people[who];
            return me ? (
              <Meter
                key={label}
                label={label}
                term={term}
                applied={me.applied}
                limit={p.individual}
                met={me.met}
              />
            ) : null;
          });
        const unknown = (who: string) =>
          oop?.people[who]?.unknown_visits ?? ded?.people[who]?.unknown_visits ?? 0;
        // A covered claim counts toward a tier only once its network status is known.
        const noNetwork = (who: string) =>
          expenses.filter(
            (e) =>
              e.patient === who &&
              e.coverage === "Covered" &&
              e.networkStatus === null &&
              (!c.coverage_period_start || e.date >= c.coverage_period_start) &&
              (!c.coverage_period_end || e.date <= c.coverage_period_end),
          ).length;
        const note = (who: string) =>
          [
            unknown(who) && `${unknown(who)} claim${unknown(who) === 1 ? "" : "s"} not known yet`,
            noNetwork(who) &&
              `${noNetwork(who)} claim${noNetwork(who) === 1 ? "" : "s"} not counted: network not set`,
          ]
            .filter(Boolean)
            .join(" · ") || undefined;
        const card = (
          key: string,
          title: string,
          chosen: boolean,
          onClick: () => void,
          body: ReactNode,
          note?: string,
        ) => (
          <div
            key={key}
            // In the phone's row the family's card leads: it is the one chosen at first.
            className={`relative w-[17rem] shrink-0 snap-start space-y-2 rounded-3xl bg-card p-3 shadow-soft transition-colors duration-150 sm:w-auto has-[>button:hover]:bg-ground-deep ${
              chosen ? "ring-2 ring-pine" : ""
            } ${key === "family" ? "max-sm:order-first" : ""}`}
          >
            {/* The name is the control; its hit area stretches over the whole card. */}
            <button
              type="button"
              aria-pressed={chosen}
              onClick={onClick}
              className="block text-left text-sm font-semibold after:absolute after:inset-0 after:rounded-3xl"
            >
              {title}
            </button>
            {body}
            {note && <span className="block text-xs text-faint">{note}</span>}
          </div>
        );
        return (
          <section
            key={c.plan_id}
            className="space-y-2"
            aria-label="Deductible and out-of-pocket progress"
          >
            <p className="text-xs text-muted">
              {c.payer} {c.name} · in-network, from confirmed claims in the Log
            </p>
            {/* On a phone the cards are one row to swipe, so the visits stay on the first screen. */}
            <div className="-mx-4 flex snap-x scroll-px-4 gap-2 overflow-x-auto px-4 pt-1 pb-2 sm:mx-0 sm:grid sm:grid-cols-[repeat(auto-fill,minmax(10rem,1fr))] sm:overflow-visible sm:p-0">
              {c.covered_members.map((who) =>
                card(
                  who,
                  who,
                  person === who,
                  () => onPerson(person === who ? "all" : who),
                  meters(who),
                  note(who),
                ),
              )}
              {card("family", "Family", person === "all", () => onPerson("all"), meters(null))}
            </div>
          </section>
        );
      })}
    </>
  );
}
