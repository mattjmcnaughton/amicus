// Chat, proposals and plans as the API returns them. Amounts are integer cents.

/** Where a proposed value came from, and whether a person has checked it. */
export interface Provenance {
  document_id: string | null;
  page: number | null;
  quote: string;
  confidence: number;
  status: "proposed" | "confirmed" | "edited";
}

export interface Proposal {
  id: string;
  kind: "expense_new" | "expense_update" | "plan" | "visit_new";
  status: "proposed" | "confirmed" | "discarded";
  expense_id: string | null;
  plan_id: string | null;
  /** The visit a confirmed visit_new proposal made. */
  visit_id?: string | null;
  document_id: string | null;
  payload: Record<string, unknown>;
  provenance: Record<string, Provenance>;
  /** An earlier import this may repeat: the card warns, and Confirm still works. */
  duplicate?: Duplicate | null;
}

/** Which of the Entity's providers the document's provider is; null for a new one. */
export interface ProviderMatch {
  provider_id: string;
  name: string;
  by: "npi" | "name";
}

export interface Duplicate {
  reason: "same_file" | "same_claim_number";
  /** When the file was first uploaded, or the logged claim's date of service. */
  date: string;
  expense_id: string | null;
}

/** A proposal still waiting for a yes or no, and the conversation it is in. */
export interface WaitingProposal {
  id: string;
  kind: Proposal["kind"];
  conversation_id: string;
}

/** A record an answer cites as [n]; read from the record when the conversation loads. */
export interface Citation {
  n: number;
  kind: "claim" | "visit" | "plan" | "provider" | "term" | "document" | "web";
  id: string;
  label: string;
  /** Set for glossary terms (/glossary#<id>) and web pages (their http(s) address). */
  href: string | null;
}

/** Something to open from an answer: a cited record, or the chat access setting. */
export interface SourceTarget {
  kind: Citation["kind"] | "settings";
  id: string;
}

/** What the person can do next, from the cited records' current status. */
export type ChatAction =
  | {
      kind: "next_step";
      label: string;
      due: string | null;
      record: { kind: Citation["kind"]; id: string; label: string };
    }
  | { kind: "chat_access"; label: string; owner_only: true }
  | { kind: "web_search"; label: string; owner_only: true };

export interface Message {
  id: string;
  role: "user" | "assistant";
  text: string;
  document: { id: string; type: string; label: string; pages: number | null } | null;
  /** The first of `proposals`; kept for replies written before one document could yield several. */
  proposal: Proposal | null;
  /** One per claim read from the document, so an EOB listing three claims has three. */
  proposals?: Proposal[];
  citations?: Citation[];
  actions?: ChatAction[];
  /** The answer came from the stronger, costlier model ("Think harder"). */
  thought_harder?: boolean;
  /** What the answer searched on the web, exactly as sent. */
  web_searches?: string[];
}

/** Every proposal a reply carries, in the order they were read. */
export const proposalsOf = (m: Message): Proposal[] =>
  m.proposals ?? (m.proposal ? [m.proposal] : []);

export interface ConversationSummary {
  id: string;
  title: string;
}

export interface Conversation extends ConversationSummary {
  messages: Message[];
}

/** What the Chat screen does; the live app calls the API, Storybook keeps it in memory. */
export interface ChatActions {
  newConversation(): Promise<string>;
  /** Each file becomes its own message, read into its own proposal; the first carries the text. */
  send(conversationId: string, text: string, files?: File[], thinkHarder?: boolean): Promise<void>;
  confirm(proposalId: string, edits: Record<string, unknown>): Promise<void>;
  discard(proposalId: string): Promise<void>;
}

type Row<T> = T & { id: string; provenance: Record<string, Provenance> };

export interface Plan {
  id: string;
  status: "proposed" | "confirmed";
  document_id: string | null;
  payer: string;
  name: string;
  plan_type: string;
  hdhp: boolean | null;
  coverage_tier: string | null;
  coverage_period_start: string | null;
  coverage_period_end: string | null;
  covered_members: string[];
  group_number: string | null;
  oon_basis: string;
  oon_basis_pct: number | null;
  provenance: Record<string, Provenance>;
  tiers: { key: string; label: string }[];
  accumulators: Row<{
    tier: string;
    kind: "deductible" | "oop_limit";
    scope: "individual" | "family";
    amount: number | null;
    family_rule: "embedded" | "aggregate" | null;
  }>[];
  cost_shares: Row<{
    tier: string;
    category: string;
    copayment: number | null;
    coinsurance_pct: number | null;
    deductible_applies: boolean | null;
    preauthorization: boolean | null;
    excluded: boolean;
    note: string;
  }>[];
  deadlines: Row<{ kind: string; window_days: number | null; note: string }>[];
}

export interface PlanEdit {
  target: "plan" | "accumulator" | "cost_share" | "deadline";
  target_id?: string;
  field: string;
  value: unknown;
}

export interface PlanActions {
  edit(planId: string, edit: PlanEdit): Promise<void>;
  confirm(planId: string): Promise<void>;
  discard(planId: string): Promise<void>;
}

export interface PersonProgress {
  applied: number;
  unknown_visits: number;
  remaining: number | null;
  met: boolean;
}

/** Deductible and out-of-pocket progress under one confirmed plan, derived from the Log. */
export interface Coverage {
  plan_id: string;
  name: string;
  payer: string;
  coverage_period_start: string | null;
  coverage_period_end: string | null;
  covered_members: string[];
  progress: {
    tier: string;
    kind: "deductible" | "oop_limit";
    individual: number | null;
    family: number | null;
    family_rule: string | null;
    family_applied: number;
    family_remaining: number | null;
    family_unknown_visits: number;
    people: Record<string, PersonProgress>;
  }[];
}

export interface ModelKey {
  hint: string | null;
  model: string;
  provider: string;
  /** The OpenRouter model "Think harder" asks instead. */
  think_harder_model?: string;
}

export const CATEGORY_LABELS: Record<string, string> = {
  preventive: "Preventive care",
  primary_care: "Primary care visit",
  specialist: "Specialist visit",
  mental_health_outpatient: "Mental health, outpatient",
  mental_health_inpatient: "Mental health, inpatient",
  urgent_care: "Urgent care",
  emergency_room: "Emergency room",
  ambulance: "Ambulance",
  diagnostic_test: "Diagnostic test (x-ray, lab)",
  imaging: "Imaging (CT, MRI, PET)",
  outpatient_surgery: "Outpatient surgery",
  hospital_stay: "Hospital stay",
  rx_generic: "Generic drugs",
  rx_preferred_brand: "Preferred brand drugs",
  rx_nonpreferred_brand: "Non-preferred brand drugs",
  rx_specialty: "Specialty drugs",
  other: "Other",
};
