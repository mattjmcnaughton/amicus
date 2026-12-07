// The Amicus domain, in CMS uniform glossary and IRS Pub 969/502 terms. Amounts are integer cents.

export type PaymentMethod = "Card" | "Cash" | "HSA" | "FSA" | "Insurance";
export type NetworkStatus = "In-network" | "Out-of-network";
/** Covered by the plan, paid entirely by the patient, or an excluded service. */
export type CoverageKind = "Covered" | "Self-pay" | "Excluded";
export type DocumentType = "Bill" | "Receipt" | "EOB";
export type ReimbursementSource = "HSA" | "FSA" | "Insurance";

export interface ExpenseDocument {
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

export interface Expense {
  id: string;
  date: string;
  patient: string;
  provider: string;
  type: string;
  /** null when no network applies (self-pay or excluded). */
  networkStatus: NetworkStatus | null;
  coverage: CoverageKind;
  billedAmount: number;
  /** From an EOB; null means not known yet, never zero. */
  allowedAmount?: number | null;
  /** null means not known yet, never zero. */
  planPaid: number | null;
  /** What the plan says the patient owes, from an EOB or bill. */
  patientResponsibility?: number | null;
  /** What actually left your pocket. */
  amountPaid: number;
  paymentMethod: PaymentMethod;
  documents: ExpenseDocument[];
  reimbursements: Reimbursement[];
  source?: string;
  note?: string;
}

/** What a person enters for an expense; documents and reimbursements are separate records. */
export type ExpenseInput = Omit<
  Expense,
  "id" | "documents" | "reimbursements" | "source" | "allowedAmount" | "patientResponsibility"
>;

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

export const reimbursed = (v: Expense) => v.reimbursements.reduce((s, r) => s + r.amount, 0);
export const remaining = (v: Expense) => Math.max(0, v.amountPaid - reimbursed(v));

export function status(v: Expense): Status {
  if (v.paymentMethod === "HSA") return "Paid from HSA";
  if (v.paymentMethod === "FSA") return "Paid from FSA";
  if (v.documents.length === 0) return "Missing receipt";
  if (v.networkStatus === "Out-of-network" && v.coverage === "Covered" && v.planPaid === null)
    return "Waiting for EOB";
  const r = reimbursed(v);
  if (r >= v.amountPaid) return "Reimbursed";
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

export const matches = (v: Expense, f: Filter) => f === "all" || filterOf[status(v)] === f;

export function totals(expenses: Expense[]) {
  const sum = (f: Filter, by: (v: Expense) => number) =>
    expenses.filter((v) => matches(v, f)).reduce((s, v) => s + by(v), 0);
  return {
    paid: sum("all", (v) => v.amountPaid),
    reimbursed: sum("all", reimbursed),
    hsa: sum("hsa", remaining),
    eob: sum("eob", (v) => v.amountPaid),
    missing: sum("missing", (v) => v.amountPaid),
    count: (f: Filter) => expenses.filter((v) => matches(v, f)).length,
  };
}

export const money = (cents: number) =>
  `$${(cents / 100).toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export const parseMoney = (s: string) =>
  Math.round(Number.parseFloat(s.replace(/[$,]/g, "")) * 100);

export const shortDate = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", { month: "short", day: "2-digit" });

/** IRS terms: money out of an HSA is a distribution (Pub 969); FSA and insurance repay you. */
export const SOURCE_LABELS: Record<ReimbursementSource, string> = {
  HSA: "HSA distribution",
  FSA: "FSA reimbursement",
  Insurance: "Insurance reimbursement",
};
