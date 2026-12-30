// The Log's roll-up: a visit gathers the claims each provider sent for it
// (docs/product/design.md, Log). Everything here is worked out from what the
// server returns; nothing is saved.
import type { Tone } from "../../kit";
import type { Expense, Tone as DomainTone, Visit } from "../domain";
import { money } from "../domain";

/** The Log's filter: whose move it is. */
export type Bucket = "needs_you" | "waiting" | "settled";
export type Shown = "all" | Bucket;

/** The kit's tone for each status tone in domain.ts. */
export const KIT_TONE: Record<DomainTone, Tone> = {
  ok: "pine",
  wait: "honey",
  miss: "danger",
  info: "sky",
  grey: "stone",
};

/** Whether the plan has decided (an EOB), or no plan applies to the claim. */
export const decided = (e: Expense) => e.coverage !== "Covered" || e.planPaid !== null;

/** What the patient owes for a claim, or null while it is not known yet (never zero). */
export function patientShare(e: Expense): number | null {
  if (e.patientResponsibility != null) return e.patientResponsibility;
  const lines = e.serviceLines;
  if (lines.length && lines.every((l) => l.patientResponsibility !== null)) {
    return lines.reduce((s, l) => s + (l.patientResponsibility ?? 0), 0);
  }
  if (e.lifecycle.owed !== null) return e.lifecycle.owed;
  return decided(e) ? e.amountPaid : null;
}

/** A sum that says how much of it is not known yet, never a smaller number. */
export function knownTotal(values: (number | null)[]): string {
  const known = values.filter((v): v is number => v !== null);
  if (values.length === 0 || known.length === 0) return "Not known yet";
  const sum = money(known.reduce((s, v) => s + v, 0));
  return known.length < values.length ? `${sum} + not known yet` : sum;
}

export interface VisitRow {
  visit: Visit;
  /** Its claims, by date. */
  claims: Expense[];
  /** One pill, in the tone of whose move it is. */
  pill: [string, Tone];
  bucket: Bucket;
  nextStep: string;
  /** The amount that matters now, with its glossary name. */
  figure: { label: string; text: string };
}

type Finding = {
  pill: [string, Tone];
  bucket: Bucket;
  claim?: Expense;
};

const sumOf = (claims: Expense[]) =>
  money(claims.reduce((s, c) => s + (c.lifecycle.amount ?? 0), 0));

type Rule = (visit: Visit, claims: Expense[]) => Finding | undefined;
const lc = (c: Expense) => c.lifecycle;
const claimRule =
  (pill: [string, Tone], bucket: Bucket, test: (c: Expense) => boolean): Rule =>
  (_, claims) => {
    const claim = claims.find(test);
    return claim && { pill, bucket, claim };
  };
const visitRule =
  (pill: [string, Tone], bucket: Bucket, test: (v: Visit) => boolean): Rule =>
  (visit) =>
    test(visit) ? { pill, bucket } : undefined;

/** The one thing to say about a visit: the person's move first, then others', then settled. */
const RULES: Rule[] = [
  claimRule(["Balance due", "danger"], "needs_you", (c) => lc(c).payment === "balance_due"),
  claimRule(
    ["Check before paying", "honey"],
    "needs_you",
    (c) => lc(c).payment === "check_before_paying",
  ),
  claimRule(["Denied", "danger"], "needs_you", (c) => lc(c).claim === "denied"),
  claimRule(["Not submitted", "danger"], "needs_you", (c) => lc(c).claim === "not_submitted"),
  claimRule(
    ["Missing document", "danger"],
    "needs_you",
    (c) => lc(c).reimbursement === "missing_document",
  ),
  visitRule(["Claim to link", "sky"], "needs_you", (v) => v.suggestedClaimIds.length > 0),
  claimRule(["Ready to reimburse", "pine"], "needs_you", (c) =>
    ["ready", "partly_received"].includes(lc(c).reimbursement),
  ),
  // An appointment ahead waits on time, not on anyone: no EOB can exist yet.
  visitRule(["Upcoming", "sky"], "waiting", (v) => v.status === "upcoming"),
  visitRule(["No EOB yet", "honey"], "waiting", (v) => v.status === "no_eob_yet"),
  claimRule(
    ["Waiting on the plan", "honey"],
    "waiting",
    (c) => ["submitted", "appealed"].includes(lc(c).claim) || !decided(c),
  ),
  visitRule(["Waiting for EOBs", "honey"], "waiting", (v) => v.status === "waiting_for_eobs"),
  visitRule(["No claim expected", "stone"], "settled", (v) => v.status === "no_claim_expected"),
];

function finding(visit: Visit, claims: Expense[]): Finding {
  for (const rule of RULES) {
    const found = rule(visit, claims);
    if (found) return found;
  }
  return { pill: ["Settled", "pine"], bucket: "settled" };
}

function figure(visit: Visit, claims: Expense[], f: Finding): VisitRow["figure"] {
  const due = claims.filter((c) => c.lifecycle.payment === "balance_due");
  if (due.length) return { label: "Balance due", text: sumOf(due) };
  if (f.pill[0] === "Ready to reimburse") {
    const ready = claims.filter((c) =>
      ["ready", "partly_received"].includes(c.lifecycle.reimbursement),
    );
    return { label: "To reimburse", text: sumOf(ready) };
  }
  if (!claims.length && visit.noClaimExpected)
    return { label: "Your share", text: "Nothing billed" };
  return { label: "Your share", text: knownTotal(claims.map(patientShare)) };
}

/** A visit the list doesn't have yet (still loading): shown from its first claim. */
const placeholder = (id: string, claims: Expense[]): Visit => ({
  id,
  date: claims[0].date,
  patient: claims[0].patient,
  summary: `${claims[0].type} at ${claims[0].provider}`,
  note: "",
  allClaimsIn: false,
  noClaimExpected: false,
  claimIds: claims.map((c) => c.id),
  status: claims.every(decided) ? "complete" : "waiting_for_eobs",
  nextStep: "",
  suggestedClaimIds: [],
});

/** Each visit with its claims, newest first, and the claims that need a visit. */
export function rollUp(visits: Visit[], expenses: Expense[]) {
  const byVisit = new Map<string, Expense[]>();
  const unlinked: Expense[] = [];
  for (const e of [...expenses].sort((a, b) => a.date.localeCompare(b.date))) {
    if (e.visitId === null) unlinked.push(e);
    else byVisit.set(e.visitId, [...(byVisit.get(e.visitId) ?? []), e]);
  }
  const known = new Set(visits.map((v) => v.id));
  const all = [
    ...visits,
    ...[...byVisit].filter(([id]) => !known.has(id)).map(([id, cs]) => placeholder(id, cs)),
  ].sort((a, b) => b.date.localeCompare(a.date));
  const rows: VisitRow[] = all.map((visit) => {
    const claims = byVisit.get(visit.id) ?? [];
    const f = finding(visit, claims);
    const linkable = visit.suggestedClaimIds
      .map((id) => expenses.find((e) => e.id === id))
      .find((e) => e && e.visitId === null);
    const nextStep = f.claim
      ? `${claims.length > 1 ? `${f.claim.provider}: ` : ""}${f.claim.lifecycle.nextStep}`
      : f.pill[0] === "Claim to link" && linkable
        ? `A claim from ${linkable.provider} may belong to this visit. Link it if it does.`
        : visit.nextStep;
    return {
      visit,
      claims,
      pill: f.pill,
      bucket: f.bucket,
      nextStep,
      figure: figure(visit, claims, f),
    };
  });
  return { rows, unlinked: unlinked.reverse() };
}

/** What there is to pay and to reimburse now, each summed over its claims. */
export function moneyToMove(expenses: Expense[]) {
  const due = expenses.filter((c) => lc(c).payment === "balance_due");
  const ready = expenses.filter((c) => ["ready", "partly_received"].includes(lc(c).reimbursement));
  return {
    toPay: due.length ? `${sumOf(due)} on ${claimsText(due.length)}` : null,
    toReimburse: ready.length ? `${sumOf(ready)} on ${claimsText(ready.length)}` : null,
  };
}

const claimsText = (n: number) => `${n} claim${n === 1 ? "" : "s"}`;

/** A claim number is searched on the server once it has a digit in it. */
export const looksLikeClaimNumber = (q: string) =>
  /\d/.test(q) && q.replace(/[\s-]/g, "").length >= 3;

/** Whether a row matches the search: a provider or summary, or a claim the server found. */
export function matchesSearch(
  row: Pick<VisitRow, "visit" | "claims">,
  q: string,
  found: Set<string>,
) {
  const needle = q.trim().toLowerCase();
  if (!needle) return true;
  return (
    row.visit.summary.toLowerCase().includes(needle) ||
    row.claims.some((c) => c.provider.toLowerCase().includes(needle) || found.has(c.id))
  );
}
