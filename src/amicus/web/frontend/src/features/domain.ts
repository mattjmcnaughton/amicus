// Mockup domain for the Amicus MVP. Amounts are integer cents.

export type PaidWith = "Card" | "Cash" | "HSA" | "FSA" | "Insurance";
export type Network = "In" | "Out" | "Self-pay" | "Not covered";
export type DocumentType = "Bill" | "Receipt" | "EOB";
export type ReimbursementSource = "HSA" | "FSA" | "Insurance";

export interface VisitDocument {
  id: string;
  type: DocumentType;
}

export interface Reimbursement {
  id: string;
  date: string;
  source: ReimbursementSource;
  amount: number;
  pending?: boolean;
}

export interface Visit {
  id: string;
  date: string;
  person: string;
  provider: string;
  type: string;
  network: Network;
  billed: number;
  /** null means not known yet, never zero. */
  insurancePaid: number | null;
  youPaid: number;
  paidWith: PaidWith;
  documents: VisitDocument[];
  reimbursements: Reimbursement[];
  source?: string;
  note?: string;
}

/** What a person enters for a visit; documents and reimbursements are separate records. */
export type VisitInput = Omit<Visit, "id" | "documents" | "reimbursements" | "source">;

export interface Member {
  userId: string;
  email: string;
  role: "owner" | "member";
}

export type Status =
  | "Paid from HSA"
  | "Paid from FSA"
  | "Missing receipt"
  | "Waiting for EOB"
  | "Reimbursed"
  | "Partly reimbursed"
  | "HSA eligible";

export type Filter = "all" | "hsa" | "eob" | "missing";

export const reimbursed = (v: Visit) => v.reimbursements.reduce((s, r) => s + r.amount, 0);
export const remaining = (v: Visit) => Math.max(0, v.youPaid - reimbursed(v));

export function status(v: Visit): Status {
  if (v.paidWith === "HSA") return "Paid from HSA";
  if (v.paidWith === "FSA") return "Paid from FSA";
  if (v.documents.length === 0) return "Missing receipt";
  if (v.network === "Out" && v.insurancePaid === null) return "Waiting for EOB";
  const r = reimbursed(v);
  if (r >= v.youPaid) return "Reimbursed";
  if (r > 0) return "Partly reimbursed";
  return "HSA eligible";
}

const filterOf: Record<Status, Filter | null> = {
  "HSA eligible": "hsa",
  "Partly reimbursed": "hsa",
  "Waiting for EOB": "eob",
  "Missing receipt": "missing",
  Reimbursed: null,
  "Paid from HSA": null,
  "Paid from FSA": null,
};

export const matches = (v: Visit, f: Filter) => f === "all" || filterOf[status(v)] === f;

export function totals(visits: Visit[]) {
  const sum = (f: Filter, by: (v: Visit) => number) =>
    visits.filter((v) => matches(v, f)).reduce((s, v) => s + by(v), 0);
  return {
    paid: sum("all", (v) => v.youPaid),
    reimbursed: sum("all", reimbursed),
    hsa: sum("hsa", remaining),
    eob: sum("eob", (v) => v.youPaid),
    missing: sum("missing", (v) => v.youPaid),
    count: (f: Filter) => visits.filter((v) => matches(v, f)).length,
  };
}

export const money = (cents: number) =>
  `$${(cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const parseMoney = (s: string) =>
  Math.round(Number.parseFloat(s.replace(/[$,]/g, "")) * 100);

export const shortDate = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "2-digit" });
