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

/** One billing code in plain language, as the API explains it. */
export interface CodeExplanation {
  code: string;
  kind: "cpt" | "hcpcs" | "dental" | "modifier" | "revenue" | "icd10cm" | "pos";
  /** "CPT", "Modifier", "ICD-10-CM" and so on. */
  label: string;
  title: string;
  detail: string;
  /** What the code can mean for the charge and what to ask; may be empty. */
  implication: string;
  source: string;
}

/** A billable service inside a claim, with the codes its bill or EOB printed. */
export interface ServiceLine {
  /** The procedure code: CPT or HCPCS. */
  code: string;
  modifiers: string[];
  /** A facility's UB-04 revenue code, such as 0450. */
  revenueCode: string;
  /** ICD-10-CM, such as Z00.00. */
  diagnosisCodes: string[];
  /** CMS place of service, such as 11 (office). */
  placeOfService: string;
  explanations: CodeExplanation[];
  /** What the line's codes say together. */
  flags: string[];
  description: string;
  date: string | null;
  units: number;
  billedAmount: number | null;
  allowedAmount: number | null;
  planPaid: number | null;
  patientResponsibility: number | null;
}

/** The part of a recorded payment that paid this expense. */
export interface Allocation {
  paymentId: string;
  date: string;
  amount: number;
  paymentMethod: PaymentMethod;
  /** The payment has a receipt or a confirmation ID. */
  proven: boolean;
}

/**
 * One expense is one provider's claim. `visitId` null means it needs a visit;
 * `suggestedVisitIds` lists the visits it may belong to, best match first.
 */
export interface Expense {
  id: string;
  visitId: string | null;
  providerId?: string;
  serviceLines: ServiceLine[];
  /** What the codes across the claim say together, such as a duplicate line. */
  codeFlags?: string[];
  payments: Allocation[];
  suggestedVisitIds: string[];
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
  /** Part of the allowed amount applied to the deductible, from an EOB. */
  deductibleApplied?: number | null;
  /** What the plan says the patient owes, from an EOB or bill. */
  patientResponsibility?: number | null;
  /** What actually left your pocket. */
  amountPaid: number;
  paymentMethod: PaymentMethod;
  /** A qualified medical expense (IRS 502) that an HSA or FSA may reimburse. */
  qualifiedMedicalExpense?: boolean;
  documents: ExpenseDocument[];
  reimbursements: Reimbursement[];
  claim: Claim | null;
  /** Where the expense stands, computed by the server. */
  lifecycle: Lifecycle;
  source?: string;
  note?: string;
}

/** The request to the plan for an expense (CMS "Claim"). */
export interface Claim {
  status: "not_submitted" | "submitted" | "processed" | "denied" | "appealed";
  claimNumber: string;
  filedBy: "provider" | "member";
  submittedOn: string | null;
  processedOn: string | null;
  denialReason: string;
}

export type ClaimStatus = "no_claim" | Claim["status"];
export type PaymentStatus =
  | "wait_for_eob"
  | "balance_due"
  | "check_before_paying"
  | "paid"
  | "nothing_owed"
  | "overpaid"
  | "on_hold";
export type ReimbursementStatus =
  | "not_eligible"
  | "insurance_first"
  | "eligible_once_paid"
  | "missing_document"
  | "ready"
  | "submitted"
  | "partly_received"
  | "received";

export interface Lifecycle {
  claim: ClaimStatus;
  payment: PaymentStatus;
  reimbursement: ReimbursementStatus;
  /** What the patient owes in total, when known. */
  owed: number | null;
  /** The balance due, overpayment or amount left to reimburse, for the status shown. */
  amount: number | null;
  nextStep: string;
  due: string | null;
  /** Paid, confirmed: a receipt, or payments with proof, cover what was paid. */
  proof: "not_needed" | "missing" | "confirmed";
}

/**
 * What a person enters for an expense; documents and reimbursements are separate
 * records. `visitId` left out keeps the claim's visit (a new one starts a visit).
 */
export type ExpenseInput = Omit<
  Expense,
  | "id"
  | "visitId"
  | "providerId"
  | "serviceLines"
  | "payments"
  | "suggestedVisitIds"
  | "documents"
  | "reimbursements"
  | "source"
  | "allowedAmount"
  | "deductibleApplied"
  | "patientResponsibility"
  | "claim"
  | "lifecycle"
> & { visitId?: string | null };

export type VisitStatus =
  | "upcoming"
  | "no_claim_expected"
  | "no_eob_yet"
  | "waiting_for_eobs"
  | "complete";

/** One patient's care on one occasion; it rolls up the claims each provider sent. */
export interface Visit {
  id: string;
  date: string;
  patient: string;
  summary: string;
  note: string;
  /** Every claim for the visit has arrived. */
  allClaimsIn: boolean;
  /** Nothing will be billed to the plan, such as a self-pay visit. */
  noClaimExpected: boolean;
  /** Who the care is with and what kind it is, when known. */
  providerId?: string | null;
  provider?: string | null;
  category?: string | null;
  claimIds: string[];
  status: VisitStatus;
  nextStep: string;
  /** Claims without a visit that may belong to this one, best match first. */
  suggestedClaimIds: string[];
}

export type VisitInput = Pick<
  Visit,
  "date" | "patient" | "summary" | "note" | "allClaimsIn" | "noClaimExpected"
> &
  Partial<Pick<Visit, "providerId" | "category">>;

export type ProviderKind = "facility" | "professional" | "lab" | "pharmacy" | "other";

/** A care provider, shared by every claim from it. */
export interface Provider {
  id: string;
  name: string;
  kind: ProviderKind;
  /** National Provider Identifier: 10 digits, or empty. */
  npi: string;
  /** As a bill or EOB prints it. */
  address?: string;
  note: string;
  claimCount: number;
}

export type ProviderInput = Omit<Provider, "id" | "claimCount">;

export const PROVIDER_KIND_LABELS: Record<ProviderKind, string> = {
  facility: "Facility",
  professional: "Professional",
  lab: "Lab",
  pharmacy: "Pharmacy",
  other: "Other",
};

/** Money that left your pocket, split across the claims it paid. */
export interface PaymentInput {
  date: string;
  amount: number;
  paymentMethod: PaymentMethod;
  /** A transaction or confirmation ID from the card statement or HSA portal. */
  confirmationId: string;
  allocations: { expenseId: string; amount: number }[];
}

export interface Member {
  userId: string;
  email: string;
  role: "owner" | "member";
}

export type Filter = "all" | "insurance" | "owe" | "reimburse" | "missing";
export type Tone = "ok" | "wait" | "miss" | "info" | "grey";

export const reimbursed = (v: Expense) => v.reimbursements.reduce((s, r) => s + r.amount, 0);
export const remaining = (v: Expense) => Math.max(0, v.amountPaid - reimbursed(v));

/** Chip text and tone for each status, in CMS and IRS terms. */
export const CLAIM_LABELS: Record<ClaimStatus, [string, Tone]> = {
  no_claim: ["No claim", "grey"],
  not_submitted: ["Not submitted", "miss"],
  submitted: ["Submitted", "wait"],
  processed: ["Processed", "ok"],
  denied: ["Denied", "miss"],
  appealed: ["Appealed", "wait"],
};

export function paymentLabel(v: Expense): [string, Tone] {
  const { payment, amount } = v.lifecycle;
  const cents = money(amount ?? 0);
  switch (payment) {
    case "wait_for_eob":
      return ["Wait for EOB", "grey"];
    case "balance_due":
      return [`Balance due ${cents}`, "miss"];
    case "check_before_paying":
      return ["Check before paying", "wait"];
    case "nothing_owed":
      return ["Nothing owed", "ok"];
    case "overpaid":
      return [`Overpaid ${cents}`, "info"];
    case "on_hold":
      return ["On hold", "grey"];
    default:
      if (v.lifecycle.proof === "missing") return ["Paid, no proof yet", "wait"];
      if (v.lifecycle.proof === "confirmed") return ["Paid, confirmed", "ok"];
      return [
        v.paymentMethod === "HSA" || v.paymentMethod === "FSA"
          ? `Paid from ${v.paymentMethod}`
          : "Paid",
        "ok",
      ];
  }
}

export const REIMBURSEMENT_LABELS: Record<ReimbursementStatus, [string, Tone]> = {
  not_eligible: ["Not eligible", "grey"],
  insurance_first: ["Insurance first", "info"],
  eligible_once_paid: ["Eligible once paid", "info"],
  missing_document: ["Missing document", "miss"],
  ready: ["Ready to reimburse", "ok"],
  submitted: ["Submitted", "wait"],
  partly_received: ["Partly received", "info"],
  received: ["Received", "ok"],
};

const WAITING_ON_INSURANCE: ClaimStatus[] = ["not_submitted", "submitted", "denied", "appealed"];

export function matches(v: Expense, f: Filter): boolean {
  const l = v.lifecycle;
  switch (f) {
    case "insurance":
      return WAITING_ON_INSURANCE.includes(l.claim);
    case "owe":
      return l.payment === "balance_due" || l.payment === "check_before_paying";
    case "reimburse":
      return l.reimbursement === "ready" || l.reimbursement === "partly_received";
    case "missing":
      return l.reimbursement === "missing_document";
    default:
      return true;
  }
}

export function totals(expenses: Expense[]) {
  const sum = (f: Filter, by: (v: Expense) => number) =>
    expenses.filter((v) => matches(v, f)).reduce((s, v) => s + by(v), 0);
  return {
    paid: sum("all", (v) => v.amountPaid),
    reimbursed: sum("all", reimbursed),
    owe: sum("owe", (v) => v.lifecycle.amount ?? 0),
    reimburse: sum("reimburse", (v) => v.lifecycle.amount ?? 0),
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
