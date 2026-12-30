import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Avatar,
  Button,
  Card,
  buttonClass,
  Empty,
  Icon,
  Notice,
  Pill,
  Segmented,
  Skeleton,
  inputClass,
  screenTitle,
  sectionLabel,
} from "../../kit";
import type { Actions } from "../actions";
import type { Coverage } from "../chat/types";
import { type Expense, type Visit, type VisitInput, shortDate } from "../domain";
import { Providers } from "../providers/Providers";
import { ClaimSheet } from "./ClaimSheet";
import { CoverageMeters } from "./CoverageMeters";
import { ExpenseSheet } from "./ExpenseSheet";
import { PaymentSheet } from "./PaymentSheet";
import { VisitDetail, share } from "./VisitDetail";
import { VisitSheet } from "./VisitSheet";
import { ClaimNumber, Failed, KitRoot, useSubmit } from "./parts";
import {
  type Shown,
  type VisitRow,
  looksLikeClaimNumber,
  matchesSearch,
  moneyToMove,
  rollUp,
} from "./rollup";

/** What is open, as in the address: /?visit=<id> or /?claim=<id> (a claim is an expense). */
export interface Opened {
  visit?: string;
  claim?: string;
}

interface Props {
  expenses: Expense[];
  people: string[];
  actions: Actions;
  filter?: Shown;
  /** Opens this visit's detail, such as from a citation in Chat. */
  visitId?: string;
  /** Opens this claim's detail. */
  claimId?: string;
  /**
   * Called when a visit or claim is opened by hand, or closed (with neither),
   * so the address can follow and Back closes the sheet. Without it the Log
   * keeps what is open itself.
   */
  onOpen?: (opened: Opened) => void;
  /** Starts on the Providers screen. */
  view?: "log" | "providers";
  /** Omitted while Chat is not built: the button is left out. */
  onAddFromDocument?: () => void;
  /** Deductible and out-of-pocket progress under each confirmed plan. */
  coverage?: Coverage[];
  /** Where a zip of every record and file downloads from; without it the link is left out. */
  exportUrl?: string;
}

/** A sheet opened over the Log that the address doesn't name. */
type SheetState =
  | { kind: "visit"; id: string }
  | { kind: "payment"; visitId: string }
  | { kind: "add"; visit?: Visit };

const visitInput = (v: Visit): VisitInput => ({
  date: v.date,
  patient: v.patient,
  summary: v.summary,
  note: v.note,
  allClaimsIn: v.allClaimsIn,
  noClaimExpected: v.noClaimExpected,
  providerId: v.providerId,
  category: v.category,
});

/**
 * The visits, reloaded whenever the expenses change (any write refetches them)
 * and after the Log's own visit writes.
 */
function useVisits(actions: Actions, expenses: Expense[]) {
  const [visits, setVisits] = useState<Visit[]>();
  const [failed, setFailed] = useState(false);
  const latest = useRef(actions);
  latest.current = actions;
  const seq = useRef(0);
  const load = useCallback(async () => {
    const n = ++seq.current;
    try {
      const loaded = await latest.current.listVisits();
      if (n === seq.current) {
        setVisits(loaded);
        setFailed(false);
      }
    } catch {
      if (n === seq.current) setFailed(true);
    }
  }, []);
  // biome-ignore lint/correctness/useExhaustiveDependencies: a new expenses list means a write landed
  useEffect(() => {
    load();
  }, [load, expenses]);
  return { visits, failed, load };
}

export function Log({
  expenses,
  people,
  actions,
  filter = "all",
  visitId,
  claimId,
  onOpen,
  view: v0 = "log",
  onAddFromDocument,
  coverage = [],
  exportUrl,
}: Props) {
  const [view, setView] = useState(v0);
  const [shown, setShown] = useState<Shown>(filter);
  const [person, setPerson] = useState("all");
  const [query, setQuery] = useState("");
  const [found, setFound] = useState<Set<string>>(new Set());
  const [opened, setOpened] = useState<Opened>({ visit: visitId, claim: claimId });
  useEffect(() => setOpened({ visit: visitId, claim: claimId }), [visitId, claimId]);
  const open = (next: Opened) => {
    setOpened(next);
    onOpen?.(next);
  };
  const [sheet, setSheet] = useState<SheetState>();
  const { visits, failed, load } = useVisits(actions, expenses);
  const linking = useSubmit();

  // A claim number is looked up on the server, which ignores case, spaces and dashes.
  const latest = useRef(actions);
  latest.current = actions;
  useEffect(() => {
    const q = query.trim();
    if (!looksLikeClaimNumber(q)) {
      setFound(new Set());
      return;
    }
    let live = true;
    const timer = setTimeout(() => {
      latest.current
        .findClaims(q)
        .then((ids) => live && setFound(new Set(ids)))
        .catch(() => live && setFound(new Set()));
    }, 250);
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [query]);

  const { rows, unlinked } = useMemo(() => rollUp(visits ?? [], expenses), [visits, expenses]);
  const q = query.trim();
  const byPerson = (patient: string) => person === "all" || patient === person;
  const shownRows = rows.filter(
    (r) =>
      (shown === "all" || r.bucket === shown) &&
      byPerson(r.visit.patient) &&
      matchesSearch(r, q, found),
  );
  const shownUnlinked = unlinked.filter(
    (e) =>
      (shown === "all" || shown === "needs_you") &&
      byPerson(e.patient) &&
      (!q || e.provider.toLowerCase().includes(q.toLowerCase()) || found.has(e.id)),
  );
  const moves = moneyToMove(expenses.filter((e) => byPerson(e.patient)));
  const count = (b: Shown) =>
    !visits
      ? 0
      : rows.filter((r) => r.bucket === b && byPerson(r.visit.patient)).length +
        (b === "needs_you" ? unlinked.filter((e) => byPerson(e.patient)).length : 0);

  const reloadAfter = async (write: () => Promise<unknown>) => {
    await write();
    await load();
  };
  const link = (claim: Expense, visitId: string | null) =>
    reloadAfter(() => actions.linkClaim(claim, visitId));
  const newVisitFor = (claim: Expense) =>
    reloadAfter(async () => {
      const visit = await actions.createVisit({
        date: claim.date,
        patient: claim.patient,
        summary: `${claim.type} at ${claim.provider}`,
        note: "",
        allClaimsIn: false,
        noClaimExpected: false,
      });
      await actions.linkClaim(claim, visit.id);
    });
  if (view === "providers") {
    return (
      <KitRoot>
        <Providers actions={actions} onBack={() => setView("log")} />
      </KitRoot>
    );
  }

  const claim = opened.claim ? expenses.find((e) => e.id === opened.claim) : undefined;
  const openRow = opened.visit ? rows.find((r) => r.visit.id === opened.visit) : undefined;
  const sheetVisit =
    sheet?.kind === "visit" || sheet?.kind === "payment"
      ? rows.find((r) => r.visit.id === (sheet.kind === "visit" ? sheet.id : sheet.visitId))
      : undefined;
  const nothingYet = expenses.length === 0 && visits?.length === 0;

  return (
    <KitRoot>
      <header className="space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-2">
          <h1 className={screenTitle}>Log</h1>
          <Button variant="primary" icon="plus" onClick={() => setSheet({ kind: "add" })}>
            Add expense
          </Button>
        </div>
        <div className="-ml-2.5 flex flex-wrap items-center gap-x-1">
          <Button variant="ghost" icon="person" onClick={() => setView("providers")}>
            Providers
          </Button>
          {onAddFromDocument && (
            <Button variant="ghost" icon="attach" onClick={onAddFromDocument}>
              Add from a document
            </Button>
          )}
        </div>
      </header>

      {nothingYet ? (
        <Empty
          icon="log"
          title="Nothing in the Log yet"
          action={
            <Button variant="primary" icon="plus" onClick={() => setSheet({ kind: "add" })}>
              Add expense
            </Button>
          }
        >
          Every medical expense goes here, grouped by visit, including self-paid ones. Add one by
          hand, or attach a bill or EOB in Chat and confirm what Amicus reads from it.
        </Empty>
      ) : (
        <>
          {coverage.length > 0 && (
            <CoverageMeters
              coverage={coverage}
              expenses={expenses}
              person={person}
              onPerson={setPerson}
            />
          )}

          {(moves.toPay || moves.toReimburse) && (
            <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {moves.toPay && (
                <span>
                  <span className="text-muted">To pay </span>
                  <span className="font-semibold">{moves.toPay}</span>
                </span>
              )}
              {moves.toReimburse && (
                <span>
                  <span className="text-muted">Ready to reimburse </span>
                  <span className="font-semibold">{moves.toReimburse}</span>
                </span>
              )}
            </p>
          )}

          <div className="space-y-2">
            <Segmented
              legend="Show"
              hideLegend
              value={shown}
              onChange={setShown}
              options={[
                ["all", "All"],
                ["needs_you", `Needs you${count("needs_you") ? ` ${count("needs_you")}` : ""}`],
                ["waiting", "Waiting"],
                ["settled", "Settled"],
              ]}
            />
            <div className="flex gap-2">
              <div className="relative min-w-0 flex-1">
                <Icon
                  name="search"
                  className="pointer-events-none absolute top-1/2 left-3 size-5 -translate-y-1/2 text-faint"
                />
                <input
                  type="search"
                  aria-label="Search by claim number or provider"
                  placeholder="Claim or provider"
                  className={`${inputClass} pl-10`}
                  value={query}
                  onChange={(e) => setQuery(e.target.value)}
                />
              </div>
              <select
                aria-label="Patient"
                className={`${inputClass} !w-auto max-w-[45%] shrink-0`}
                value={person}
                onChange={(e) => setPerson(e.target.value)}
              >
                <option value="all">All patients</option>
                {people.map((p) => (
                  <option key={p}>{p}</option>
                ))}
              </select>
            </div>
          </div>

          {failed ? (
            <div className="space-y-3">
              <Notice>Amicus could not load the visits.</Notice>
              <Button onClick={load}>Try again</Button>
            </div>
          ) : !visits ? (
            <Skeleton rows={5} />
          ) : (
            <>
              {shownUnlinked.length > 0 && (
                <Card className="space-y-2">
                  <div className="space-y-0.5">
                    <h2 className={sectionLabel}>Needs a visit</h2>
                    <p className="text-sm text-muted">
                      Claims not linked to a visit yet. Link each to its visit so the visit's total
                      is complete.
                    </p>
                  </div>
                  <ul className="divide-y divide-line">
                    {shownUnlinked.map((e) => (
                      <Unlinked
                        key={e.id}
                        claim={e}
                        visits={visits}
                        busy={linking.busy}
                        onOpen={() => open({ claim: e.id })}
                        onLink={(visitId) => linking.run(() => link(e, visitId))}
                        onNewVisit={() => linking.run(() => newVisitFor(e))}
                      />
                    ))}
                  </ul>
                  <Failed error={linking.error} />
                </Card>
              )}

              {shownRows.length > 0 ? (
                <ul className="space-y-2" aria-label="Visits">
                  {shownRows.map((r) => (
                    <VisitItem
                      key={r.visit.id}
                      row={r}
                      person={people.indexOf(r.visit.patient)}
                      found={r.claims.filter((c) => found.has(c.id))}
                      onOpen={() => open({ visit: r.visit.id })}
                    />
                  ))}
                </ul>
              ) : (
                shownUnlinked.length === 0 && (
                  <div className="flex flex-wrap items-center gap-2 py-4 text-sm text-muted">
                    <span>{q ? `Nothing matches “${q}”.` : "No visits here."}</span>
                    <Button
                      variant="ghost"
                      onClick={() => {
                        setShown("all");
                        setPerson("all");
                        setQuery("");
                      }}
                    >
                      Show all visits
                    </Button>
                  </div>
                )
              )}
            </>
          )}
          {exportUrl && (
            // Rarely wanted, so it sits under the visits and the header stays one row on a phone.
            <a href={exportUrl} download className={`${buttonClass("ghost")} -ml-2.5`}>
              Download everything
            </a>
          )}
        </>
      )}

      {claim ? (
        <ClaimSheet
          key={claim.id}
          expense={claim}
          visits={visits ?? []}
          people={people}
          actions={actions}
          onLink={(visitId) => link(claim, visitId)}
          onClose={() => open(opened.visit ? { visit: opened.visit } : {})}
        />
      ) : (
        openRow &&
        !sheet && (
          <VisitDetail
            key={openRow.visit.id}
            row={openRow}
            expenses={expenses}
            onOpenClaim={(id) => open({ visit: openRow.visit.id, claim: id })}
            onLink={(c) => link(c, openRow.visit.id)}
            onMark={(change) =>
              reloadAfter(() =>
                actions.updateVisit(openRow.visit.id, { ...visitInput(openRow.visit), ...change }),
              )
            }
            onPayment={() => setSheet({ kind: "payment", visitId: openRow.visit.id })}
            onAddClaim={() => setSheet({ kind: "add", visit: openRow.visit })}
            onEdit={() => setSheet({ kind: "visit", id: openRow.visit.id })}
            onPrep={() => actions.getVisitPrep(openRow.visit.id)}
            onClose={() => open({})}
          />
        )
      )}
      {sheet?.kind === "visit" && sheetVisit && (
        <VisitSheet
          visit={sheetVisit.visit}
          people={people}
          loadProviders={() => actions.listProviders()}
          onSave={(input) => reloadAfter(() => actions.updateVisit(sheetVisit.visit.id, input))}
          onDelete={async () => {
            await reloadAfter(() => actions.deleteVisit(sheetVisit.visit.id));
            open({});
          }}
          onClose={() => setSheet(undefined)}
        />
      )}
      {sheet?.kind === "payment" && sheetVisit && (
        <PaymentSheet
          claims={sheetVisit.claims}
          actions={actions}
          onDone={load}
          onClose={() => setSheet(undefined)}
        />
      )}
      {sheet?.kind === "add" && (
        <ExpenseSheet
          title={sheet.visit ? `Add a claim to ${sheet.visit.summary}` : "Add an expense"}
          people={people}
          visitId={sheet.visit?.id}
          initial={sheet.visit && { date: sheet.visit.date, patient: sheet.visit.patient }}
          onSave={(input) => reloadAfter(() => actions.addExpense(input))}
          onClose={() => setSheet(undefined)}
        />
      )}
    </KitRoot>
  );
}

/** A claim without a visit, with the visits it may belong to and one-tap Link. */
function Unlinked({
  claim: e,
  visits,
  busy,
  onOpen,
  onLink,
  onNewVisit,
}: {
  claim: Expense;
  visits: Visit[];
  busy: boolean;
  onOpen: () => void;
  onLink: (visitId: string) => void;
  onNewVisit: () => void;
}) {
  const suggested = e.suggestedVisitIds
    .map((id) => visits.find((v) => v.id === id))
    .filter((v): v is Visit => !!v);
  return (
    <li className="space-y-2 py-3">
      <button
        type="button"
        onClick={onOpen}
        className="flex w-full flex-wrap items-start justify-between gap-x-3 gap-y-1 text-left"
      >
        <span className="min-w-0 flex-1">
          <span className="block font-semibold">{e.provider}</span>
          <span className="block text-xs text-muted">
            {shortDate(e.date)} · {e.patient} · {e.type}
          </span>
        </span>
        <span className="text-sm font-semibold">{share(e)}</span>
      </button>
      <ClaimNumber value={e.claim?.claimNumber} />
      {suggested.length > 0 && (
        <p className="text-xs text-muted">
          May belong to {suggested.length === 1 ? "this visit" : "one of these visits"}:
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {suggested.map((v) => (
          <Button
            key={v.id}
            variant="secondary"
            icon="plus"
            disabled={busy}
            className="max-w-full py-2 text-left"
            onClick={() => onLink(v.id)}
          >
            <span className="min-w-0">
              Link to {shortDate(v.date)} · {v.summary}
            </span>
          </Button>
        ))}
        <Button variant="ghost" icon="plus" disabled={busy} onClick={onNewVisit}>
          New visit
        </Button>
      </div>
    </li>
  );
}

/**
 * A visit: its own card, led by the patient's initial, that opens its detail.
 * Claims a claim-number search found show under it.
 */
function VisitItem({
  row: { visit, claims, pill, nextStep, figure },
  person,
  found,
  onOpen,
}: {
  row: VisitRow;
  /** The patient's place among the Entity's people, which picks the initial's colour. */
  person: number;
  found: Expense[];
  onOpen: () => void;
}) {
  return (
    <li className="rounded-3xl bg-card shadow-soft transition-colors duration-150 has-[>button:hover]:bg-ground-deep/60">
      <button
        type="button"
        onClick={onOpen}
        className="flex w-full flex-wrap items-start gap-x-3 gap-y-2 rounded-3xl px-3.5 py-3 text-left"
      >
        <Avatar name={visit.patient} index={person} className="mt-0.5" />
        <span className="min-w-[min(100%,12rem)] flex-[1_1_12rem] space-y-0.5">
          <span className="block font-semibold">{visit.summary}</span>
          <span className="block text-xs text-muted">
            {shortDate(visit.date)} · {visit.patient} ·{" "}
            {claims.length
              ? `${claims.length} claim${claims.length === 1 ? "" : "s"}`
              : "no claims yet"}
          </span>
          <span className="block text-sm">{nextStep}</span>
        </span>
        <span className="ml-auto flex shrink-0 flex-col items-end gap-1 text-right">
          <span className="text-xs text-muted">{figure.label}</span>
          <span className={`font-semibold ${figure.text === "Not known yet" ? "text-faint" : ""}`}>
            {figure.text}
          </span>
          <Pill tone={pill[1]} dashed={pill[0] === "No EOB yet"}>
            {pill[0]}
          </Pill>
        </span>
      </button>
      {found.map((c) => (
        <p key={c.id} className="flex flex-wrap items-center gap-x-2 px-3.5 pb-3 text-sm">
          <span className="font-semibold">{c.provider}</span>
          <ClaimNumber value={c.claim?.claimNumber} />
        </p>
      ))}
    </li>
  );
}
