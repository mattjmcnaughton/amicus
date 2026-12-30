// The Amicus API, mapped to the screens' types. Amounts stay integer cents.
import type { Actions } from "./actions";
import { type ReportContext, type ReportKind, recordCall } from "./bugReport/diagnostics";
import type {
  ChatActions,
  Conversation,
  ConversationSummary,
  Coverage,
  ModelKey,
  Plan,
  PlanActions,
  WaitingProposal,
} from "./chat/types";
import type {
  Claim,
  CodeExplanation,
  CoverageKind,
  DocumentType,
  Expense,
  ExpenseInput,
  Lifecycle,
  Member,
  NetworkStatus,
  PaymentMethod,
  Provider,
  ProviderInput,
  ReimbursementSource,
  ServiceLine,
  Visit,
  VisitInput,
} from "./domain";
import type { VisitPrep } from "./log/VisitPrep";
import type { SpendingSummary } from "./spending/types";

export interface EntitySummary {
  id: string;
  name: string;
  role: "owner" | "member";
  people: string[];
  /** When the weekly check-in is asked; Monday is weekday 0. */
  checkin_schedule?: { weekday: number; hour: number; time_zone: string };
}

export interface SessionInfo {
  email: string;
  entities: EntitySummary[];
  /** Sent as X-CSRF-Token on writes; null for the development identity. */
  csrf_token: string | null;
  /** In ADMIN_EMAILS: sees Report bug. */
  admin: boolean;
}

let csrfToken: string | null = null;

/** A refused request. `message` is the server's fixed text, safe to show. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

/** A request to the API: JSON bodies, the CSRF token on writes, and ApiError on a refusal. */
export async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const headers: Record<string, string> = {};
  if (typeof init?.body === "string") headers["Content-Type"] = "application/json";
  if (init?.method && init.method !== "GET" && csrfToken) headers["X-CSRF-Token"] = csrfToken;
  const method = init?.method ?? "GET";
  const start = performance.now();
  let res: Response;
  try {
    res = await fetch(path, { ...init, credentials: "same-origin", headers });
  } catch (error) {
    recordCall(method, path, null, performance.now() - start);
    throw error;
  }
  recordCall(method, path, res.status, performance.now() - start);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.message ?? "Something went wrong. Try again.");
  }
  return (res.status === 204 ? undefined : res.json()) as T;
}

const NETWORK: Record<string, NetworkStatus> = { in: "In-network", out: "Out-of-network" };
const COVERAGE: Record<string, CoverageKind> = {
  covered: "Covered",
  self_pay: "Self-pay",
  excluded: "Excluded",
};
const PAYMENT_METHODS: Record<string, PaymentMethod> = {
  card: "Card",
  cash: "Cash",
  hsa: "HSA",
  fsa: "FSA",
  insurance: "Insurance",
};
const DOCUMENT: Record<string, DocumentType> = { bill: "Bill", receipt: "Receipt", eob: "EOB" };
const SOURCE: Record<string, ReimbursementSource> = {
  hsa: "HSA",
  fsa: "FSA",
  insurance: "Insurance",
};
const key = <T extends string>(map: Record<string, T>, value: T) =>
  Object.keys(map).find((k) => map[k] === value) as string;

interface ApiServiceLine {
  code: string;
  modifiers: string[];
  revenue_code: string;
  diagnosis_codes: string[];
  place_of_service: string;
  explanations: CodeExplanation[];
  flags: string[];
  description: string;
  date: string | null;
  units: number;
  billed_amount: number | null;
  allowed_amount: number | null;
  plan_paid: number | null;
  patient_responsibility: number | null;
}

interface ApiExpense {
  id: string;
  visit_id: string | null;
  provider_id: string;
  service_lines: ApiServiceLine[];
  code_flags: string[];
  payments: {
    payment_id: string;
    date: string;
    amount: number;
    payment_method: string;
    proven: boolean;
  }[];
  suggested_visit_ids: string[];
  date: string;
  patient: string;
  provider: string;
  type: string;
  network_status: string | null;
  coverage: string;
  billed_amount: number;
  allowed_amount: number | null;
  plan_paid: number | null;
  deductible_applied: number | null;
  patient_responsibility: number | null;
  amount_paid: number;
  payment_method: string;
  qualified_medical_expense: boolean;
  note: string;
  claim: {
    status: Claim["status"];
    claim_number: string;
    filed_by: Claim["filedBy"];
    submitted_on: string | null;
    processed_on: string | null;
    denial_reason: string;
  } | null;
  lifecycle: Omit<Lifecycle, "nextStep"> & { next_step: string };
  documents: { id: string; type: string; label: string }[];
  reimbursements: { id: string; date: string; source: string; amount: number; pending: boolean }[];
}

const toServiceLine = (l: ApiServiceLine): ServiceLine => ({
  code: l.code,
  modifiers: l.modifiers,
  revenueCode: l.revenue_code,
  diagnosisCodes: l.diagnosis_codes,
  placeOfService: l.place_of_service,
  explanations: l.explanations,
  flags: l.flags,
  description: l.description,
  date: l.date,
  units: l.units,
  billedAmount: l.billed_amount,
  allowedAmount: l.allowed_amount,
  planPaid: l.plan_paid,
  patientResponsibility: l.patient_responsibility,
});

const toExpense = (v: ApiExpense): Expense => ({
  id: v.id,
  visitId: v.visit_id,
  providerId: v.provider_id,
  serviceLines: v.service_lines.map(toServiceLine),
  codeFlags: v.code_flags,
  payments: v.payments.map((p) => ({
    paymentId: p.payment_id,
    date: p.date,
    amount: p.amount,
    paymentMethod: PAYMENT_METHODS[p.payment_method],
    proven: p.proven,
  })),
  suggestedVisitIds: v.suggested_visit_ids,
  date: v.date,
  patient: v.patient,
  provider: v.provider,
  type: v.type,
  networkStatus: v.network_status ? NETWORK[v.network_status] : null,
  coverage: COVERAGE[v.coverage],
  billedAmount: v.billed_amount,
  allowedAmount: v.allowed_amount,
  planPaid: v.plan_paid,
  deductibleApplied: v.deductible_applied,
  patientResponsibility: v.patient_responsibility,
  amountPaid: v.amount_paid,
  paymentMethod: PAYMENT_METHODS[v.payment_method],
  qualifiedMedicalExpense: v.qualified_medical_expense,
  note: v.note,
  claim: v.claim && {
    status: v.claim.status,
    claimNumber: v.claim.claim_number,
    filedBy: v.claim.filed_by,
    submittedOn: v.claim.submitted_on,
    processedOn: v.claim.processed_on,
    denialReason: v.claim.denial_reason,
  },
  lifecycle: { ...v.lifecycle, nextStep: v.lifecycle.next_step },
  documents: v.documents.map((d) => ({ id: d.label, type: DOCUMENT[d.type] })),
  reimbursements: v.reimbursements.map((r) => ({ ...r, source: SOURCE[r.source] })),
});

const fromExpense = (v: ExpenseInput) =>
  JSON.stringify({
    // Left out, an update keeps the claim's visit; null unlinks it.
    ...("visitId" in v ? { visit_id: v.visitId } : {}),
    date: v.date,
    patient: v.patient,
    provider: v.provider,
    type: v.type,
    network_status: v.networkStatus ? key(NETWORK, v.networkStatus) : null,
    coverage: key(COVERAGE, v.coverage),
    billed_amount: v.billedAmount,
    plan_paid: v.planPaid,
    amount_paid: v.amountPaid,
    payment_method: key(PAYMENT_METHODS, v.paymentMethod),
    qualified_medical_expense: v.qualifiedMedicalExpense ?? true,
    note: v.note ?? "",
  });

export const getSession = async () => {
  const session = await call<SessionInfo>("/api/session");
  csrfToken = session.csrf_token;
  return session;
};

/** Ends the browser session; the page then shows the sign-in screen. */
export const signOut = () => call("/api/auth/logout", { method: "POST" });

export const getExpenses = async (entityId: string) =>
  (await call<ApiExpense[]>(`/api/entities/${entityId}/expenses`)).map(toExpense);

interface ApiVisit {
  id: string;
  date: string;
  patient: string;
  summary: string;
  note: string;
  all_claims_in: boolean;
  no_claim_expected: boolean;
  provider_id: string | null;
  provider: string | null;
  category: string | null;
  claim_ids: string[];
  status: Visit["status"];
  next_step: string;
  suggested_claim_ids: string[];
}

const toVisit = (v: ApiVisit): Visit => ({
  id: v.id,
  date: v.date,
  patient: v.patient,
  summary: v.summary,
  note: v.note,
  allClaimsIn: v.all_claims_in,
  noClaimExpected: v.no_claim_expected,
  providerId: v.provider_id,
  provider: v.provider,
  category: v.category,
  claimIds: v.claim_ids,
  status: v.status,
  nextStep: v.next_step,
  suggestedClaimIds: v.suggested_claim_ids,
});

const fromVisit = (v: VisitInput) =>
  JSON.stringify({
    date: v.date,
    patient: v.patient,
    summary: v.summary,
    note: v.note,
    all_claims_in: v.allClaimsIn,
    no_claim_expected: v.noClaimExpected,
    // Left out when unknown here, so the server keeps what it has.
    provider_id: v.providerId,
    category: v.category,
  });

interface ApiVisitPrep {
  provider: string | null;
  plan: string | null;
  sections: VisitPrep["sections"];
  ask_provider: string[];
  ask_insurer: string[];
  bring: string[];
  cant_know: string[];
}

type ApiProvider = Omit<Provider, "claimCount"> & { claim_count: number };
const toProvider = ({ claim_count, ...p }: ApiProvider): Provider => ({
  ...p,
  claimCount: claim_count,
});
const fromProvider = (p: ProviderInput) =>
  JSON.stringify({ name: p.name, kind: p.kind, npi: p.npi, address: p.address, note: p.note });

export const getMembers = async (entityId: string): Promise<Member[]> =>
  (
    await call<{ user_id: string; email: string; role: "owner" | "member" }[]>(
      `/api/entities/${entityId}/members`,
    )
  ).map((m) => ({ userId: m.user_id, email: m.email, role: m.role }));

export const getConversations = (entityId: string) =>
  call<ConversationSummary[]>(`/api/entities/${entityId}/conversations`);

export const getConversation = (entityId: string, id: string) =>
  call<Conversation>(`/api/entities/${entityId}/conversations/${id}`);

export const getWaitingProposals = (entityId: string) =>
  call<WaitingProposal[]>(`/api/entities/${entityId}/proposals`);

export const getPlans = (entityId: string) => call<Plan[]>(`/api/entities/${entityId}/plans`);

export const getCoverage = (entityId: string) =>
  call<Coverage[]>(`/api/entities/${entityId}/coverage`);

export const getSpending = (entityId: string, year?: number) =>
  call<SpendingSummary>(`/api/entities/${entityId}/spending${year ? `?year=${year}` : ""}`);

export const getModelKey = () => call<ModelKey>("/api/model-key");

export const saveModelKey = (key: string) =>
  call<ModelKey>("/api/model-key", { method: "PUT", body: JSON.stringify({ key }) });

export const removeModelKey = () => call<ModelKey>("/api/model-key", { method: "DELETE" });

const writer = (entityId: string, changed: () => Promise<unknown>) =>
  async function write<T>(path: string, method: string, body?: BodyInit) {
    const result = await call<T>(`/api/entities/${entityId}${path}`, { method, body });
    await changed();
    return result;
  };

/** Chat writes for one Entity; `changed` refetches after each success. */
export function apiChatActions(entityId: string, changed: () => Promise<unknown>): ChatActions {
  const write = writer(entityId, changed);
  return {
    newConversation: async () => (await write<ConversationSummary>("/conversations", "POST")).id,
    send: async (conversationId, text, files = [], thinkHarder = false) => {
      const form = new FormData();
      form.append("text", text);
      if (thinkHarder) form.append("think_harder", "true");
      for (const file of files) form.append("files", file);
      await write(`/conversations/${conversationId}/messages`, "POST", form);
    },
    confirm: async (proposalId, edits) => {
      await write(`/proposals/${proposalId}/confirm`, "POST", JSON.stringify({ edits }));
    },
    discard: async (proposalId) => {
      await write(`/proposals/${proposalId}/discard`, "POST");
    },
  };
}

/** Plan review writes for one Entity. */
export function apiPlanActions(entityId: string, changed: () => Promise<unknown>): PlanActions {
  const write = writer(entityId, changed);
  return {
    edit: async (planId, edit) => {
      await write(`/plans/${planId}`, "PATCH", JSON.stringify(edit));
    },
    confirm: async (planId) => {
      await write(`/plans/${planId}/confirm`, "POST");
    },
    discard: async (planId) => {
      await write(`/plans/${planId}`, "DELETE");
    },
  };
}

/** API writes for one Entity; `changed` refetches after each success. */
export function apiActions(entityId: string, changed: () => Promise<unknown>): Actions {
  const base = `/api/entities/${entityId}`;
  const write = async (path: string, method: string, body?: string) => {
    await call(base + path, { method, body });
    await changed();
  };
  return {
    addExpense: (v) => write("/expenses", "POST", fromExpense(v)),
    updateExpense: (id, v) => write(`/expenses/${id}`, "PUT", fromExpense(v)),
    deleteExpense: (id) => write(`/expenses/${id}`, "DELETE"),
    addReimbursement: (expenseId, r) =>
      write(
        `/expenses/${expenseId}/reimbursements`,
        "POST",
        JSON.stringify({ ...r, source: key(SOURCE, r.source) }),
      ),
    setClaim: (expenseId, c) =>
      c
        ? write(
            `/expenses/${expenseId}/claim`,
            "PUT",
            JSON.stringify({
              status: c.status,
              claim_number: c.claimNumber,
              filed_by: c.filedBy,
              submitted_on: c.submittedOn,
              processed_on: c.processedOn,
              denial_reason: c.denialReason,
            }),
          )
        : write(`/expenses/${expenseId}/claim`, "DELETE"),
    addPerson: (name) => write("/people", "POST", JSON.stringify({ name })),
    renamePerson: (name, to) =>
      write(`/people/${encodeURIComponent(name)}`, "PUT", JSON.stringify({ name: to })),
    removePerson: (name) => write(`/people/${encodeURIComponent(name)}`, "DELETE"),
    addMember: (email) => write("/members", "POST", JSON.stringify({ email })),
    removeMember: (userId) => write(`/members/${userId}`, "DELETE"),
    listVisits: async () => (await call<ApiVisit[]>(`${base}/visits`)).map(toVisit),
    createVisit: async (v) => {
      const visit = toVisit(
        await call<ApiVisit>(`${base}/visits`, { method: "POST", body: fromVisit(v) }),
      );
      await changed();
      return visit;
    },
    updateVisit: (id, v) => write(`/visits/${id}`, "PUT", fromVisit(v)),
    deleteVisit: (id) => write(`/visits/${id}`, "DELETE"),
    linkClaim: (v, visitId) => write(`/expenses/${v.id}`, "PUT", fromExpense({ ...v, visitId })),
    findClaims: async (claimNumber) =>
      (
        await call<ApiExpense[]>(
          `${base}/expenses?claim_number=${encodeURIComponent(claimNumber.slice(0, 50))}`,
        )
      ).map((v) => v.id),
    listProviders: async () => (await call<ApiProvider[]>(`${base}/providers`)).map(toProvider),
    addProvider: (p) => write("/providers", "POST", fromProvider(p)),
    updateProvider: (id, p) => write(`/providers/${id}`, "PUT", fromProvider(p)),
    deleteProvider: (id) => write(`/providers/${id}`, "DELETE"),
    getVisitPrep: async (visitId) => {
      const p = await call<ApiVisitPrep>(`${base}/visits/${visitId}/prep`);
      return {
        provider: p.provider,
        plan: p.plan,
        sections: p.sections,
        askProvider: p.ask_provider,
        askInsurer: p.ask_insurer,
        bring: p.bring,
        cantKnow: p.cant_know,
      };
    },
    recordPayment: (p) =>
      write(
        "/payments",
        "POST",
        JSON.stringify({
          date: p.date,
          amount: p.amount,
          payment_method: key(PAYMENT_METHODS, p.paymentMethod),
          confirmation_id: p.confirmationId,
          allocations: p.allocations.map((a) => ({ expense_id: a.expenseId, amount: a.amount })),
        }),
      ),
  };
}

// --- Outside agents (MCP) -----------------------------------------------------

export type OutsideAccess = "summaries" | "full";
export type OutsideMode = "read_only" | "ask_first" | "apply_directly";

export interface AgentSettings {
  outside_access: OutsideAccess;
  outside_mode: OutsideMode;
}

export interface AgentKey {
  id: string;
  name: string;
  /** The last four characters; the key itself is shown only once. */
  hint: string;
  kind: "key" | "connection";
  client_host: string | null;
  created_at: string;
  last_used_at: string | null;
}

export type ChatAccess = "summaries" | "full";

/** What chat may read, and whether it may search the web (off until the owner turns it on). */
export interface ChatSettings {
  chat_access: ChatAccess;
  web_search: boolean;
}

export const getChatSettings = (entityId: string) =>
  call<ChatSettings>(`/api/entities/${entityId}/chat-settings`);

export const saveChatSettings = (entityId: string, settings: ChatSettings) =>
  call<ChatSettings>(`/api/entities/${entityId}/chat-settings`, {
    method: "PUT",
    body: JSON.stringify(settings),
  });

export const getChatSuggestions = (entityId: string, screen: string) =>
  call<{ suggestions: string[] }>(
    `/api/entities/${entityId}/chat-suggestions?screen=${encodeURIComponent(screen)}`,
  );

export const getAgentSettings = (entityId: string) =>
  call<AgentSettings>(`/api/entities/${entityId}/agent-settings`);

export const saveAgentSettings = (entityId: string, settings: AgentSettings) =>
  call<AgentSettings>(`/api/entities/${entityId}/agent-settings`, {
    method: "PUT",
    body: JSON.stringify(settings),
  });

export const getAgentKeys = (entityId: string) =>
  call<AgentKey[]>(`/api/entities/${entityId}/agent-keys`);

export const createAgentKey = (entityId: string, name: string) =>
  call<AgentKey & { key: string }>(`/api/entities/${entityId}/agent-keys`, {
    method: "POST",
    body: JSON.stringify({ name }),
  });

export const revokeAgentKey = (entityId: string, keyId: string) =>
  call<void>(`/api/entities/${entityId}/agent-keys/${keyId}`, { method: "DELETE" });

/** An app's request to connect through OAuth, for the consent page. */
export interface OAuthRequest {
  client_name: string;
  client_host: string;
  redirect_host: string;
  /** Every redirect URI is loopback: the app runs on a computer. */
  loopback: boolean;
  email: string;
}

export const getOAuthRequest = (id: string) => call<OAuthRequest>(`/api/oauth/requests/${id}`);

/** Approve with a name and an Entity, or deny with null; returns where the browser goes. */
export const answerOAuth = (id: string, answer: { name: string; entityId: string } | null) =>
  call<{ redirect_to: string }>(`/api/oauth/requests/${id}/${answer ? "approve" : "deny"}`, {
    method: "POST",
    body: answer ? JSON.stringify({ name: answer.name, entity_id: answer.entityId }) : undefined,
  });

export type ReportStatus = "open" | "done" | "wont_do";
export interface BugReport {
  id: string;
  kind: ReportKind;
  note: string;
  context: ReportContext;
  status: ReportStatus;
  created_at: string;
  resolved_at: string | null;
}

export const getReports = () => call<BugReport[]>("/api/bug-reports");
export const fileReport = (kind: ReportKind, note: string, context: ReportContext) =>
  call<BugReport>("/api/bug-reports", {
    method: "POST",
    body: JSON.stringify({ kind, note, context }),
  });
export const setReportStatus = (id: string, status: ReportStatus) =>
  call<BugReport>(`/api/bug-reports/${id}`, {
    method: "PATCH",
    body: JSON.stringify({ status }),
  });

/** A change an outside agent asked for that waits for a person (Ask first). */
export interface AgentWrite {
  id: string;
  tool: string;
  /** What it does, such as "Add a claim". */
  label: string;
  /** The key or connected app that asked. */
  agent: string;
  arguments: Record<string, unknown>;
  status: "open" | "applied" | "declined";
  created_at: string;
}

export const getAgentWrites = (entityId: string) =>
  call<AgentWrite[]>(`/api/entities/${entityId}/agent-writes`);

export const answerAgentWrite = (entityId: string, writeId: string, answer: "apply" | "decline") =>
  call<AgentWrite>(`/api/entities/${entityId}/agent-writes/${writeId}/${answer}`, {
    method: "POST",
  });

/** Ask to use Amicus from the landing page; needs no sign-in. `website` is the honeypot. */
export const requestAccess = (body: { email: string; note: string; website: string }) =>
  call<{ requested: true }>("/api/access-requests", {
    method: "POST",
    body: JSON.stringify(body),
  });

/** One audit log entry: IDs and field names only; names are today's. */
export interface ActivityEntry {
  id: number;
  occurred_at: string;
  /** "<record>.<verb>", such as visit.created or proposal.confirmed. */
  action: string;
  actor: {
    type: "user" | "chat" | "agent_key" | "system";
    name: string;
    on_behalf_of: string | null;
    connection_host: string | null;
  };
  /** label is null once the record is deleted. */
  target: { type: string; id: string | null; label: string | null };
  fields: string[];
  /** Shared by everything one request or tool call did. */
  group_id: string;
}

export interface ActivityPage {
  entries: ActivityEntry[];
  next_before: number | null;
}

export const getActivity = (entityId: string, before?: number | null) =>
  call<ActivityPage>(`/api/entities/${entityId}/activity${before ? `?before=${before}` : ""}`);

// --- Onboarding and providers -------------------------------------------------

/** Which setup steps an Entity has done, in the order onboarding asks. */
export interface OnboardingStatus {
  plan: boolean;
  people: boolean;
  providers: boolean;
  model_key: boolean;
}

export const getOnboarding = (entityId: string) =>
  call<OnboardingStatus>(`/api/entities/${entityId}/onboarding`);
