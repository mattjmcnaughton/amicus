// Synthetic data only. Every person, provider, insurer, amount and ID here is invented.
import type {
  ActivityEntry,
  AgentKey,
  AgentWrite,
  BugReport,
  EntitySummary,
  OAuthRequest,
} from "../../features/api";
import type { Conversation, Coverage, Plan, Provenance } from "../../features/chat/types";
import type {
  Claim,
  Expense,
  Lifecycle,
  Member,
  Provider,
  ServiceLine,
  Visit,
} from "../../features/domain";
import { CHECKUP_FLAGS, CODES } from "./codes";

export const entities = ["Example Household", "Jordan's own"];
export const people = ["Jordan", "Casey", "Robin"];
export const members: Member[] = [
  { userId: "u-jordan", email: "jordan@example.test", role: "owner" },
  { userId: "u-casey", email: "casey@example.test", role: "member" },
];

const doc = (id: string, type: "Bill" | "Receipt" | "EOB" = "Bill") => ({ id, type });

/** What the server works out for each seeded expense (see services/lifecycle.py). */
const stage = (
  claim: Lifecycle["claim"],
  payment: Lifecycle["payment"],
  reimbursement: Lifecycle["reimbursement"],
  amount: number | null,
  nextStep: string,
  due: string | null = null,
  proof: Lifecycle["proof"] = "not_needed",
): Pick<Expense, "claim" | "lifecycle"> => ({
  claim: null,
  lifecycle: { claim, payment, reimbursement, owed: null, amount, nextStep, due, proof },
});
const REIMBURSE = (amount: string) =>
  `Reimburse ${amount}: an HSA distribution can be now or later, while an FSA reimbursement must be filed before the plan's deadline.`;
const STAGES: Record<string, Pick<Expense, "claim" | "lifecycle">> = {
  v01: stage("processed", "paid", "ready", 10500, REIMBURSE("$105.00"), null, "confirmed"),
  v02: stage("processed", "balance_due", "eligible_once_paid", 6000, "Pay the $60.00 balance."),
  v03: stage("processed", "paid", "partly_received", 11500, REIMBURSE("$115.00"), null, "missing"),
  v04: stage("processed", "paid", "not_eligible", null, "Nothing to do."),
  v05: stage("no_claim", "paid", "ready", 21230, REIMBURSE("$212.30")),
  v06: stage(
    "not_submitted",
    "paid",
    "insurance_first",
    null,
    "Submit a claim to the plan with the itemized bill or superbill by Mar 02, 2027 (claim filing limit).",
    "2027-03-02",
  ),
  v07: stage("processed", "paid", "not_eligible", null, "Nothing to do."),
  v08: stage("processed", "paid", "received", 27200, "Nothing to do."),
  v09: stage(
    "processed",
    "paid",
    "missing_document",
    8000,
    "Upload an itemized receipt, bill or EOB; a card slip doesn't show the service.",
  ),
  v10: stage("no_claim", "paid", "ready", 9500, REIMBURSE("$95.00")),
  v11: stage(
    "processed",
    "balance_due",
    "eligible_once_paid",
    4400,
    "Pay Example Regional Anesthesia Group the $44.00 balance.",
  ),
  v12: stage("processed", "balance_due", "eligible_once_paid", 3000, "Pay the $30.00 balance."),
};

type Seeded = Omit<
  Expense,
  "claim" | "lifecycle" | "visitId" | "serviceLines" | "payments" | "suggestedVisitIds"
>;
const seeded: Seeded[] = [
  {
    id: "v01",
    date: "2026-11-24",
    patient: "Robin",
    provider: "Willowbrook Dermatology",
    type: "Specialist",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 37500,
    planPaid: 12200,
    amountPaid: 10500,
    paymentMethod: "Card",
    documents: [doc("doc-9TXB")],
    reimbursements: [],
    source: "Extracted from a bill in chat, confirmed by Jordan",
  },
  {
    id: "v02",
    date: "2026-11-18",
    patient: "Casey",
    provider: "Lakeview Pediatric Dental",
    type: "Dental",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 31000,
    planPaid: 12400,
    patientResponsibility: 18600,
    amountPaid: 12600,
    paymentMethod: "Card",
    documents: [doc("doc-7Q2K")],
    reimbursements: [],
  },
  {
    id: "v03",
    date: "2026-10-30",
    patient: "Jordan",
    provider: "Fernwood Physical Therapy",
    type: "Physical therapy",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 42000,
    planPaid: 16500,
    amountPaid: 25500,
    paymentMethod: "Card",
    documents: [doc("doc-3MZP"), doc("doc-8WQA", "EOB")],
    reimbursements: [{ id: "r1", date: "2026-11-20", source: "HSA", amount: 14000 }],
  },
  {
    id: "v04",
    date: "2026-10-12",
    patient: "Robin",
    provider: "Northgate Urgent Care",
    type: "Urgent care",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 24000,
    planPaid: 16500,
    amountPaid: 7500,
    paymentMethod: "HSA",
    documents: [doc("doc-4LDN")],
    reimbursements: [],
  },
  {
    id: "v05",
    date: "2026-09-22",
    patient: "Jordan",
    provider: "Cobalt Vision Center",
    type: "Vision",
    networkStatus: null,
    coverage: "Excluded",
    billedAmount: 21230,
    planPaid: 0,
    amountPaid: 21230,
    paymentMethod: "Cash",
    documents: [doc("doc-2VEX", "Receipt")],
    reimbursements: [],
  },
  {
    id: "v06",
    date: "2026-09-03",
    patient: "Casey",
    provider: "Harborline Counseling",
    type: "Therapy",
    networkStatus: "Out-of-network",
    coverage: "Covered",
    billedAmount: 18000,
    planPaid: null,
    amountPaid: 18000,
    paymentMethod: "Card",
    documents: [doc("doc-6HCS", "Receipt")],
    reimbursements: [],
  },
  {
    id: "v07",
    date: "2026-08-14",
    patient: "Robin",
    provider: "Pinecrest Pharmacy",
    type: "Prescription",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 6120,
    planPaid: 3700,
    amountPaid: 2420,
    paymentMethod: "FSA",
    documents: [doc("doc-5PRX", "Receipt")],
    reimbursements: [],
  },
  {
    id: "v08",
    date: "2026-07-09",
    patient: "Jordan",
    provider: "Maple Grove Family Medicine",
    type: "Primary care · labs",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 49800,
    planPaid: 22600,
    amountPaid: 27200,
    paymentMethod: "Card",
    documents: [doc("doc-1MGF"), doc("doc-1MGE", "EOB")],
    reimbursements: [{ id: "r2", date: "2026-08-02", source: "HSA", amount: 27200 }],
  },
  {
    id: "v09",
    date: "2026-06-02",
    patient: "Casey",
    provider: "Sunrise Allergy Clinic",
    type: "Specialist",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 21000,
    planPaid: 13000,
    amountPaid: 8000,
    paymentMethod: "Card",
    documents: [],
    reimbursements: [],
  },
  {
    id: "v10",
    date: "2026-05-15",
    patient: "Jordan",
    provider: "Brightwater Acupuncture",
    type: "Acupuncture",
    networkStatus: null,
    coverage: "Self-pay",
    billedAmount: 9500,
    planPaid: null,
    amountPaid: 9500,
    paymentMethod: "Cash",
    documents: [doc("doc-0BWA", "Receipt")],
    reimbursements: [],
  },
  {
    id: "v11",
    date: "2026-11-20",
    patient: "Casey",
    provider: "Example Regional Anesthesia Group",
    type: "Anesthesia",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 46000,
    allowedAmount: 46000,
    planPaid: 41600,
    patientResponsibility: 4400,
    amountPaid: 0,
    paymentMethod: "Card",
    documents: [doc("doc-EOB7", "EOB")],
    reimbursements: [],
    source: "Read from an EOB in chat, confirmed by Jordan",
  },
  {
    id: "v12",
    date: "2026-10-12",
    patient: "Robin",
    provider: "Northgate Diagnostic Lab",
    type: "Lab work",
    networkStatus: "In-network",
    coverage: "Covered",
    billedAmount: 15000,
    allowedAmount: 15000,
    planPaid: 12000,
    patientResponsibility: 3000,
    amountPaid: 0,
    paymentMethod: "Card",
    documents: [doc("doc-EOB8", "EOB")],
    reimbursements: [],
  },
];

const claim = (claimNumber: string, status: Claim["status"] = "processed"): Claim => ({
  status,
  claimNumber,
  filedBy: "provider",
  submittedOn: null,
  processedOn: null,
  denialReason: "",
});

const NO_CODES = {
  modifiers: [],
  revenueCode: "",
  diagnosisCodes: [],
  placeOfService: "",
  explanations: [],
  flags: [],
};

const line = (
  code: string,
  description: string,
  billed: number,
  allowed: number,
  planPaid: number,
): ServiceLine => ({
  ...(CODES[code] ?? NO_CODES),
  code,
  description,
  date: null,
  units: 1,
  billedAmount: billed,
  allowedAmount: allowed,
  planPaid,
  patientResponsibility: allowed - planPaid,
});

/** Which visit each claim belongs to (null: Needs a visit), its claim number, lines and payments. */
const ROLLUP: Record<string, Partial<Expense>> = {
  v01: {
    visitId: "visit-derm",
    claim: claim("SYN-CLM-64410"),
    serviceLines: [line("99213", "Office visit, established patient", 37500, 22700, 12200)],
    payments: [
      {
        paymentId: "pay-1",
        date: "2026-12-02",
        amount: 10500,
        paymentMethod: "Card",
        proven: true,
      },
    ],
  },
  v02: { visitId: "visit-dental", claim: claim("SYN-CLM-58120") },
  v03: {
    visitId: "visit-pt",
    claim: claim("SYN-CLM-55302"),
    serviceLines: [
      line("97110", "Therapeutic exercise", 24000, 14000, 9000),
      line("97140", "Manual therapy", 18000, 12000, 7500),
    ],
    payments: [
      {
        paymentId: "pay-2",
        date: "2026-11-05",
        amount: 25500,
        paymentMethod: "Card",
        proven: false,
      },
    ],
  },
  v04: { visitId: "visit-urgent", claim: claim("SYN-CLM-71001") },
  v05: { visitId: "visit-vision" },
  v06: { visitId: "visit-therapy" },
  v07: { visitId: "visit-rx" },
  v08: {
    visitId: "visit-primary",
    serviceLines: [
      line("99396", "Preventive visit, est. patient", 26000, 21000, 21000),
      line("99214", "Office visit, est. patient", 18800, 15400, 1600),
      line("36415", "Blood draw", 5000, 3000, 0),
    ],
    codeFlags: CHECKUP_FLAGS,
  },
  v09: { visitId: "visit-allergy-june" },
  v10: { visitId: "visit-acupuncture" },
  v11: { visitId: null, claim: claim("SYN-CLM-71044"), suggestedVisitIds: ["visit-dental"] },
  v12: {
    visitId: "visit-urgent",
    claim: claim("SYN-CLM-71002"),
    serviceLines: [line("80053", "Comprehensive metabolic panel", 15000, 15000, 12000)],
  },
};

export const expenses: Expense[] = seeded.map((v) => ({
  ...v,
  ...STAGES[v.id],
  visitId: null,
  serviceLines: [],
  payments: [],
  suggestedVisitIds: [],
  ...ROLLUP[v.id],
}));

const visit = (
  id: string,
  date: string,
  patient: string,
  summary: string,
  status: Visit["status"],
  nextStep = "Nothing to do.",
  suggestedClaimIds: string[] = [],
): Visit => ({
  id,
  date,
  patient,
  summary,
  note: "",
  allClaimsIn: status === "complete",
  noClaimExpected: status === "no_claim_expected",
  claimIds: expenses.filter((v) => v.visitId === id).map((v) => v.id),
  status,
  nextStep,
  suggestedClaimIds,
});
const MORE_MAY_BILL =
  "Another provider from this visit, such as a lab or anesthesiologist, may still bill. Mark All claims in when nothing more is coming.";

/** The visits the claims above roll up into, newest first (as the server lists them). */
export const visits: Visit[] = [
  visit(
    "visit-allergy",
    "2026-12-08",
    "Robin",
    "Allergy follow-up at Sunrise Allergy Clinic",
    "no_eob_yet",
    "Upload the EOB when the plan sends it, usually within 30 days.",
  ),
  visit(
    "visit-derm",
    "2026-11-24",
    "Robin",
    "Specialist at Willowbrook Dermatology",
    "waiting_for_eobs",
    MORE_MAY_BILL,
  ),
  visit(
    "visit-dental",
    "2026-11-18",
    "Casey",
    "Dental at Lakeview Pediatric Dental",
    "waiting_for_eobs",
    MORE_MAY_BILL,
    ["v11"],
  ),
  visit(
    "visit-pt",
    "2026-10-30",
    "Jordan",
    "Physical therapy at Fernwood Physical Therapy",
    "complete",
  ),
  visit("visit-urgent", "2026-10-12", "Robin", "Urgent care at Northgate Urgent Care", "complete"),
  visit(
    "visit-vision",
    "2026-09-22",
    "Jordan",
    "Vision at Cobalt Vision Center",
    "no_claim_expected",
  ),
  visit(
    "visit-therapy",
    "2026-09-03",
    "Casey",
    "Therapy at Harborline Counseling",
    "no_eob_yet",
    "File the claim with the plan; it sends an EOB once it decides.",
  ),
  visit("visit-rx", "2026-08-14", "Robin", "Prescription at Pinecrest Pharmacy", "complete"),
  visit(
    "visit-primary",
    "2026-07-09",
    "Jordan",
    "Primary care at Maple Grove Family Medicine",
    "complete",
  ),
  visit(
    "visit-allergy-june",
    "2026-06-02",
    "Casey",
    "Specialist at Sunrise Allergy Clinic",
    "complete",
  ),
  visit(
    "visit-acupuncture",
    "2026-05-15",
    "Jordan",
    "Acupuncture at Brightwater Acupuncture",
    "no_claim_expected",
  ),
];

const KINDS: Record<string, Provider["kind"]> = {
  "Northgate Diagnostic Lab": "lab",
  "Pinecrest Pharmacy": "pharmacy",
};

/** Every provider the claims name, plus one no claim names yet, so it can be deleted. */
export const providers: Provider[] = [
  ...new Set(expenses.map((v) => v.provider)),
  "Example Parkway Imaging",
]
  .sort((a, b) => a.localeCompare(b))
  .map((name, i) => ({
    id: `SYN-PRV-${String(i + 1).padStart(2, "0")}`,
    name,
    kind: name === "Example Parkway Imaging" ? "facility" : (KINDS[name] ?? "professional"),
    npi: name === "Willowbrook Dermatology" ? "0123456789" : "",
    note: name === "Example Parkway Imaging" ? "Imaging centre on Example Parkway." : "",
    claimCount: expenses.filter((v) => v.provider === name).length,
  }));

const prov = (page: number, quote: string, status: Provenance["status"] = "proposed") => ({
  document_id: "doc-EOB1",
  page,
  quote,
  confidence: 0.95,
  status,
});

export const conversations: Conversation[] = [
  {
    id: "c-eob",
    title: "Casey's counseling EOB",
    messages: [
      {
        id: "m1",
        role: "user",
        text: "This came in for Casey's counseling session in September.",
        document: { id: "doc-EOB1", type: "eob", label: "eob-EOB1", pages: 1 },
        proposal: null,
      },
      {
        id: "m2",
        role: "assistant",
        text: "This is an Explanation of Benefits, not a bill. For Casey's visit to Harborline Counseling on Sep 03, the plan allowed $150.00 of the $180.00 charged and paid $90.00. It matches the Sep 03 Harborline Counseling expense in your Log.",
        document: null,
        proposal: {
          id: "p-eob",
          kind: "expense_update",
          status: "proposed",
          expense_id: "v06",
          plan_id: null,
          document_id: "doc-EOB1",
          payload: {
            date: "2026-09-03",
            patient: "Casey",
            provider: "Harborline Counseling",
            network_status: "out",
            billed_amount: 18000,
            allowed_amount: 15000,
            plan_paid: 9000,
            reimbursement: { source: "insurance", amount: 9000, pending: true },
          },
          provenance: {
            billed_amount: prov(1, "Amount billed: $180.00"),
            allowed_amount: prov(1, "Plan allowed amount: $150.00"),
            plan_paid: prov(1, "Plan paid: $90.00"),
          },
        },
      },
    ],
  },
  { id: "c-q", title: "How close am I to my deductible?", messages: [] },
];

export const plans: Plan[] = [
  {
    id: "plan-1",
    status: "confirmed",
    document_id: "doc-SBC1",
    payer: "Example Mutual Health",
    name: "Example Choice PPO 2000",
    plan_type: "ppo",
    hdhp: true,
    coverage_tier: "family",
    coverage_period_start: "2026-01-01",
    coverage_period_end: "2026-12-31",
    covered_members: ["Jordan", "Casey", "Robin"],
    group_number: "EX-GRP-0042",
    oon_basis: "medicare_pct",
    oon_basis_pct: 140,
    provenance: { plan_type: prov(1, "Plan type: PPO", "confirmed") },
    tiers: [
      { key: "in", label: "In-network" },
      { key: "out", label: "Out-of-network" },
    ],
    accumulators: [
      {
        id: "a1",
        tier: "in",
        kind: "deductible",
        scope: "individual",
        amount: 200000,
        family_rule: null,
        provenance: { amount: prov(1, "In-network deductible: $2,000 individual", "confirmed") },
      },
      {
        id: "a2",
        tier: "in",
        kind: "deductible",
        scope: "family",
        amount: 400000,
        family_rule: "embedded",
        provenance: { amount: prov(1, "$4,000 family", "confirmed") },
      },
      {
        id: "a3",
        tier: "in",
        kind: "oop_limit",
        scope: "individual",
        amount: 500000,
        family_rule: null,
        provenance: { amount: prov(1, "Out-of-pocket limit: $5,000 individual", "confirmed") },
      },
    ],
    cost_shares: [
      {
        id: "s1",
        tier: "in",
        category: "specialist",
        copayment: 5000,
        coinsurance_pct: null,
        deductible_applies: false,
        preauthorization: null,
        excluded: false,
        note: "",
        provenance: {},
      },
      {
        id: "s2",
        tier: "out",
        category: "specialist",
        copayment: null,
        coinsurance_pct: 40,
        deductible_applies: true,
        preauthorization: null,
        excluded: false,
        note: "",
        provenance: {},
      },
      {
        id: "s3",
        tier: "in",
        category: "imaging",
        copayment: null,
        coinsurance_pct: 20,
        deductible_applies: true,
        preauthorization: true,
        excluded: false,
        note: "",
        provenance: {},
      },
    ],
    deadlines: [
      { id: "d1", kind: "claim_filing_limit", window_days: 365, note: "", provenance: {} },
    ],
  },
];

const person = (applied: number, limit: number) => ({
  applied,
  unknown_visits: 0,
  remaining: limit - applied,
  met: applied >= limit,
});

export const coverage: Coverage[] = [
  {
    plan_id: "plan-1",
    name: "Example Choice PPO 2000",
    payer: "Example Mutual Health",
    coverage_period_start: "2026-01-01",
    coverage_period_end: "2026-12-31",
    covered_members: ["Jordan", "Casey", "Robin"],
    progress: [
      {
        tier: "in",
        kind: "deductible",
        individual: 200000,
        family: 400000,
        family_rule: "embedded",
        family_applied: 98000,
        family_remaining: 302000,
        family_unknown_visits: 0,
        people: {
          Jordan: person(62000, 200000),
          Casey: person(28000, 200000),
          Robin: person(8000, 200000),
        },
      },
      {
        tier: "in",
        kind: "oop_limit",
        individual: 500000,
        family: 1000000,
        family_rule: "embedded",
        family_applied: 121000,
        family_remaining: 879000,
        family_unknown_visits: 1,
        people: {
          Jordan: person(74000, 500000),
          Casey: { ...person(36600, 500000), unknown_visits: 1 },
          Robin: person(10500, 500000),
        },
      },
    ],
  },
];

/** A phone-camera photo of a receipt (JPEG) turned into a proposed new expense. */
export const photoReceiptConversation: Conversation = {
  id: "c-photo",
  title: "Robin's pharmacy receipt",
  messages: [
    {
      id: "m-photo-1",
      role: "user",
      text: "Receipt from the pharmacy for Robin, paid with the FSA card.",
      document: { id: "doc-RX7K", type: "receipt", label: "receipt-RX7K", pages: 1 },
      proposal: null,
    },
    {
      id: "m-photo-2",
      role: "assistant",
      text: "This is a receipt from Example Parkway Pharmacy for Robin's prescription on Dec 18. The retail price was $64.20, insurance paid $46.20, and the $18.00 copay was paid by FSA card. Check the proposed expense before saving it.",
      document: null,
      proposal: {
        id: "p-photo",
        kind: "expense_new",
        status: "proposed",
        expense_id: null,
        plan_id: null,
        document_id: "doc-RX7K",
        payload: {
          date: "2026-12-18",
          patient: "Robin",
          provider: "Example Parkway Pharmacy",
          type: "Prescription",
          category: "rx_generic",
          coverage: "covered",
          network_status: "in",
          billed_amount: 6420,
          plan_paid: 4620,
          patient_responsibility: 1800,
          amount_paid: 1800,
          payment_method: "fsa",
        },
        provenance: {
          date: { ...prov(1, "12/18/2026 14:02"), document_id: "doc-RX7K" },
          provider: { ...prov(1, "EXAMPLE PARKWAY PHARMACY"), document_id: "doc-RX7K" },
          billed_amount: { ...prov(1, "Retail price $64.20"), document_id: "doc-RX7K" },
          plan_paid: { ...prov(1, "Insurance paid $46.20"), document_id: "doc-RX7K" },
          patient_responsibility: { ...prov(1, "Copay $18.00"), document_id: "doc-RX7K" },
          amount_paid: {
            ...prov(1, "FSA CARD ****0000 $18.00"),
            confidence: 0.6,
            document_id: "doc-RX7K",
          },
        },
      },
    },
  ],
};

/** One clean expense for `severalDocumentsConversation`, read from an invented EOB. */
const eobClaim = (id: string, type: string, code: string, billed: number, allowed: number) => ({
  id,
  kind: "expense_new" as const,
  status: "proposed" as const,
  expense_id: null,
  plan_id: null,
  document_id: "doc-EOB3",
  payload: {
    date: "2026-11-18",
    patient: "Casey",
    provider: "Example Coast Oral Surgery",
    type,
    network_status: "in",
    billed_amount: billed,
    allowed_amount: allowed,
    plan_paid: allowed * 0.8,
    patient_responsibility: allowed * 0.2,
    service_lines: [
      {
        code,
        description: `${type} (synthetic code)`,
        date: "2026-11-18",
        billed_amount: billed,
        allowed_amount: allowed,
        plan_paid: allowed * 0.8,
        patient_responsibility: allowed * 0.2,
      },
    ],
  },
  provenance: {
    provider: { ...prov(1, "Provider: Example Coast Oral Surgery"), document_id: "doc-EOB3" },
    patient_responsibility: { ...prov(1, `${code} ${type}`), document_id: "doc-EOB3" },
    "service_lines.0.code": { ...prov(1, `${code} ${type}`), document_id: "doc-EOB3" },
  },
});

/**
 * A screenshot of an EOB and a photo of a receipt sent in one message. The EOB
 * lists two claims, so its reply carries two proposals; the receipt's has a value
 * to check, which keeps it out of "Confirm the other 2".
 */
export const severalDocumentsConversation: Conversation = {
  id: "c-several",
  title: "From this week",
  messages: [
    {
      id: "m-several-1",
      role: "user",
      text: "From this week",
      document: { id: "doc-EOB3", type: "eob", label: "eob-EOB3", pages: 1 },
      proposal: null,
    },
    {
      id: "m-several-2",
      role: "assistant",
      text: "This is an Explanation of Benefits, not a bill, and it lists two claims for Casey at Example Coast Oral Surgery on Nov 18.",
      document: null,
      proposal: eobClaim("p-several-1", "Surgical tooth removal", "EX101", 64000, 52000),
      proposals: [
        eobClaim("p-several-1", "Surgical tooth removal", "EX101", 64000, 52000),
        eobClaim("p-several-2", "IV sedation", "EX102", 18000, 15000),
      ],
    },
    { ...photoReceiptConversation.messages[0], id: "m-several-3", text: "" },
    {
      ...photoReceiptConversation.messages[1],
      id: "m-several-4",
      proposal: photoReceiptConversation.messages[1].proposal && {
        ...photoReceiptConversation.messages[1].proposal,
        id: "p-several-3",
      },
    },
  ],
};

/** Target behavior: a question across every logged expense. Chat cannot answer this yet. */
export const askAcrossExpensesConversation: Conversation = {
  id: "c-ask",
  title: "What can I still reimburse?",
  messages: [
    {
      id: "m-ask-1",
      role: "user",
      text: "What did we spend on care this year, and what can I still reimburse from the HSA?",
      document: null,
      proposal: null,
    },
    {
      id: "m-ask-2",
      role: "assistant",
      text: [
        "Across 10 expenses this year you paid **$1,484.50**, and **$412.00** has been reimbursed so far.",
        "",
        "Still reimbursable from the HSA: **$713.30**.",
        "",
        "| Provider | Date | Left to reimburse |",
        "| --- | --- | ---: |",
        "| Cobalt Vision Center | Sep 22 | $212.30 |",
        "| Lakeview Pediatric Dental | Nov 18 | $186.00 |",
        "| Fernwood Physical Therapy | Oct 30 | $115.00 |",
        "",
        "Two need something first:",
        "",
        "- Harborline Counseling ($180.00, Sep 03) is waiting for its EOB.",
        "- Sunrise Allergy Clinic ($80.00, Jun 02) has no receipt yet, so add one before you reimburse it.",
      ].join("\n"),
      document: null,
      proposal: null,
    },
  ],
};

/** The assistant explains a claim from its records, cites them and names the next step. */
export const explainClaimConversation: Conversation = {
  id: "c-explain",
  title: "Why do I owe $30 for Robin's lab work?",
  messages: [
    {
      id: "m-explain-1",
      role: "user",
      text: "Why do I owe $30 for Robin's lab work?",
      document: null,
      proposal: null,
    },
    {
      id: "m-explain-2",
      role: "assistant",
      text: [
        "Northgate Diagnostic Lab billed **$180.00** for Robin's lab work on Oct 12 [1].",
        "",
        "- Your plan's **allowed amount** is $150.00, so the other $30.00 is the in-network discount: the lab can't bill you for it [2].",
        "- The plan paid **$120.00**.",
        "- That leaves **$30.00**, your share after the plan paid. You haven't paid it yet.",
        "",
        "Pay the lab the $30.00 balance. Because you'd pay by card, you can then reimburse it from your HSA.",
      ].join("\n"),
      document: null,
      proposal: null,
      citations: [
        {
          n: 1,
          kind: "claim",
          id: "00000000-0000-4000-8000-000000000011",
          label: "Robin · Northgate Diagnostic Lab · Oct 12, 2026",
          href: null,
        },
        {
          n: 2,
          kind: "term",
          id: "allowed_amount",
          label: "Allowed amount",
          href: "/glossary#allowed_amount",
        },
      ],
      actions: [
        {
          kind: "next_step",
          label: "Pay the $30.00 balance.",
          due: null,
          record: {
            kind: "claim",
            id: "00000000-0000-4000-8000-000000000011",
            label: "Robin · Northgate Diagnostic Lab · Oct 12, 2026",
          },
        },
      ],
    },
  ],
};

/** With Summaries access the assistant answers from figures and says how to see more. */
export const needsFullAccessConversation: Conversation = {
  id: "c-summaries",
  title: "Why do I owe $30 for Robin's lab work?",
  messages: [
    { ...explainClaimConversation.messages[0], id: "m-sum-1" },
    {
      id: "m-sum-2",
      role: "assistant",
      text: "I can only read totals, plan progress and cost estimates here, so I can't open that claim. The Entity's owner can turn on Full access for chat in Settings.",
      document: null,
      proposal: null,
      citations: [],
      actions: [{ kind: "chat_access", label: "Turn on Full access for chat", owner_only: true }],
    },
  ],
};

/** An answer that searched the web: the query sent is shown and each page is cited. */
export const webAnswerConversation: Conversation = {
  id: "c-web",
  title: "Can a ground ambulance balance bill me?",
  messages: [
    {
      id: "m-web-1",
      role: "user",
      text: "Can a ground ambulance balance bill me?",
      document: null,
      proposal: null,
    },
    {
      id: "m-web-2",
      role: "assistant",
      text: "Yes, often. The federal No Surprises Act covers air ambulances but not ground ambulances, so an out-of-network ground ambulance can bill you the difference [1]. Some states have their own protections, so check your state's rules [2].",
      document: null,
      proposal: null,
      web_searches: ["No Surprises Act ground ambulance balance billing"],
      citations: [
        {
          n: 1,
          kind: "web",
          id: "1",
          label: "Know your rights: surprise medical bills (synthetic page)",
          href: "https://www.rights.example.test/surprise-bills",
        },
        {
          n: 2,
          kind: "web",
          id: "2",
          label: "State ground ambulance laws (synthetic page)",
          href: "https://ambulance-laws.example.test/states",
        },
      ],
      actions: [],
    },
  ],
};

/** Web search is off: the answer says so and offers the setting to the owner. */
export const webSearchOffConversation: Conversation = {
  id: "c-web-off",
  title: "Can a ground ambulance balance bill me?",
  messages: [
    { ...webAnswerConversation.messages[0], id: "m-off-1" },
    {
      id: "m-off-2",
      role: "assistant",
      text: "I didn't search the web, because web search is off for this household. You can turn it on in Settings, under Chat.",
      document: null,
      proposal: null,
      citations: [],
      actions: [{ kind: "web_search", label: "Turn on web search for chat", owner_only: true }],
    },
  ],
};

/** Outside agents' keys and connected apps (MCP). */
export const agentKeys: AgentKey[] = [
  {
    id: "k1",
    name: "Amp on my laptop",
    hint: "Q7xz",
    kind: "key",
    client_host: null,
    created_at: "2026-12-20T15:00:00Z",
    last_used_at: "2026-12-28T15:00:00Z",
  },
  {
    id: "k2",
    name: "Claude",
    hint: "mN2p",
    kind: "connection",
    client_host: "claude.example.test",
    created_at: "2026-12-21T15:00:00Z",
    last_used_at: null,
  },
];

/** The Entities a signed-in User reaches, as /api/session lists them. */
export const entitySummaries: EntitySummary[] = [
  { id: "e1", name: "Example Household", role: "owner", people: ["Jordan", "Casey", "Robin"] },
  { id: "e2", name: "Jordan's own", role: "owner", people: ["Jordan"] },
];

/** An app's request to connect through OAuth. */
export const oauthRequest: OAuthRequest = {
  client_name: "Claude",
  client_host: "claude.example.test",
  redirect_host: "claude.example.test",
  loopback: false,
  email: "jordan@example.test",
};

/** Changes an outside agent asked for that wait in Ask first. */
export const agentWrites: AgentWrite[] = [
  {
    id: "w1",
    tool: "add_claim",
    label: "Add a claim",
    agent: "Claude",
    arguments: {
      request_id: "SYN-0001",
      claim: {
        date: "2026-12-18",
        patient: "Robin",
        provider: "Willowbrook Dermatology",
        type: "Specialist",
        billed_amount: 24000,
        amount_paid: 4000,
        payment_method: "card",
      },
    },
    status: "open",
    created_at: "2026-12-29T15:00:00Z",
  },
  {
    id: "w2",
    tool: "add_reimbursement",
    label: "Add a reimbursement",
    agent: "Amp on my laptop",
    arguments: {
      request_id: "SYN-0002",
      claim_id: "v02",
      reimbursement: { date: "2026-12-20", source: "hsa", amount: 18600 },
    },
    status: "open",
    created_at: "2026-12-29T16:00:00Z",
  },
];

const reportContext = {
  build: "dev",
  viewport: { width: 390, height: 844, pixel_ratio: 3 },
  user_agent: "Mozilla/5.0 (synthetic Storybook browser)",
  api: [],
  errors: [],
};

/** An admin's bug reports, newest first. Invented, like everything here. */
export const bugReports: BugReport[] = [
  {
    id: "br3",
    kind: "bug",
    note: "The Save button on the reimbursement form sits under the keyboard on a phone.",
    context: { ...reportContext, screen: "log" },
    status: "open",
    created_at: "2026-12-29T21:10:00Z",
    resolved_at: null,
  },
  {
    id: "br2",
    kind: "fix",
    note: "Settings says 'Remove person' where the glossary term is patient.",
    context: { ...reportContext, screen: "settings" },
    status: "done",
    created_at: "2026-12-27T14:00:00Z",
    resolved_at: "2026-12-28T09:00:00Z",
  },
  {
    id: "br1",
    kind: "idea",
    note: "Let Chat suggest which plan year an old receipt belongs to.",
    context: { ...reportContext, screen: "chat" },
    status: "wont_do",
    created_at: "2026-12-20T18:30:00Z",
    resolved_at: "2026-12-21T10:00:00Z",
  },
];

const byPerson = (email: string) => ({
  type: "user" as const,
  name: email,
  on_behalf_of: null,
  connection_host: null,
});
const logEntry = (
  id: number,
  group: string,
  at: string,
  action: string,
  actor: ActivityEntry["actor"],
  target: [string, string | null, string | null],
  fields: string[] = [],
): ActivityEntry => ({
  id,
  occurred_at: at,
  action,
  actor,
  target: { type: target[0], id: target[1], label: target[2] },
  fields,
  group_id: group,
});
const BY_JORDAN = byPerson("jordan@example.test");
const BY_CASEY = byPerson("casey@example.test");
const BY_CLAUDE = {
  type: "agent_key" as const,
  name: "Claude",
  on_behalf_of: null,
  connection_host: "claude.example.test",
};
const BY_AMP = {
  type: "agent_key" as const,
  name: "Amp on my laptop",
  on_behalf_of: null,
  connection_host: null,
};
const BY_CHAT = {
  type: "chat" as const,
  name: "Chat",
  on_behalf_of: "jordan@example.test",
  connection_host: null,
};

/** The audit log, newest first, as GET /activity lists it. */
export const activity: ActivityEntry[] = [
  logEntry(14, "g9", "2026-12-29T19:40:00Z", "agent_write.requested", BY_CLAUDE, [
    "agent_write",
    "w1",
    "Add a reimbursement",
  ]),
  logEntry(
    13,
    "g8",
    "2026-12-29T18:05:00Z",
    "provider.updated",
    BY_CASEY,
    ["provider", "p1", "Willowbrook Skin Clinic"],
    ["name"],
  ),
  logEntry(
    12,
    "g7",
    "2026-12-29T17:30:00Z",
    "expense.updated",
    BY_JORDAN,
    ["expense", "v06", "Harborline Counseling · Casey · Sep 3, 2026"],
    ["allowed_amount", "claim.status", "patient_responsibility", "plan_paid"],
  ),
  logEntry(
    11,
    "g7",
    "2026-12-29T17:30:00Z",
    "proposal.confirmed",
    BY_JORDAN,
    ["proposal", "pr1", "A claim update"],
    ["status"],
  ),
  logEntry(10, "g6", "2026-12-29T17:28:00Z", "proposal.proposed", BY_CHAT, [
    "proposal",
    "pr1",
    "A claim update",
  ]),
  logEntry(
    9,
    "g6",
    "2026-12-29T17:28:00Z",
    "document.updated",
    BY_CHAT,
    ["document", "d1", "eob-7Q2C"],
    ["label", "type"],
  ),
  logEntry(8, "g6", "2026-12-29T17:28:00Z", "document.created", BY_JORDAN, [
    "document",
    "d1",
    "eob-7Q2C",
  ]),
  logEntry(
    7,
    "g5",
    "2026-12-28T15:12:00Z",
    "agent_write.applied",
    BY_AMP,
    ["agent_write", "w0", "Add a visit"],
    ["status"],
  ),
  logEntry(6, "g5b", "2026-12-28T15:12:00Z", "visit.created", BY_AMP, [
    "visit",
    "vx",
    "Annual checkup · Robin · Dec 2, 2026",
  ]),
  logEntry(5, "g5a", "2026-12-28T15:12:00Z", "agent_write.requested", BY_AMP, [
    "agent_write",
    "w0",
    "Add a visit",
  ]),
  logEntry(4, "g4", "2026-12-20T15:00:00Z", "agent_key.created", BY_JORDAN, [
    "agent_key",
    "k1",
    "Amp on my laptop",
  ]),
  logEntry(
    3,
    "g3",
    "2026-12-20T14:58:00Z",
    "entity.updated",
    BY_JORDAN,
    ["entity", "e1", "Example Household"],
    ["outside_mode"],
  ),
  logEntry(2, "g2", "2026-12-19T21:10:00Z", "visit.deleted", BY_CASEY, ["visit", "vy", null]),
  logEntry(1, "g1", "2026-12-19T21:00:00Z", "user.signed_in", BY_CASEY, [
    "user",
    "u2",
    "casey@example.test",
  ]),
];
