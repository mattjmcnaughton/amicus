// The Amicus API, mapped to the screens' types. Amounts stay integer cents.
import type { Actions } from "./actions";
import type {
  ChatActions,
  Conversation,
  ConversationSummary,
  Coverage,
  ModelKey,
  Plan,
  PlanActions,
} from "./chat/types";
import type {
  DocumentType,
  Member,
  Network,
  PaidWith,
  ReimbursementSource,
  Visit,
  VisitInput,
} from "./domain";

export interface EntitySummary {
  id: string;
  name: string;
  role: "owner" | "member";
  people: string[];
}

export interface SessionInfo {
  email: string;
  entities: EntitySummary[];
}

/** A refused request. `message` is the server's fixed text, safe to show. */
export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const json = typeof init?.body === "string";
  const res = await fetch(path, {
    ...init,
    headers: json ? { "Content-Type": "application/json" } : undefined,
  });
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new ApiError(res.status, body.message ?? "Something went wrong. Try again.");
  }
  return (res.status === 204 ? undefined : res.json()) as T;
}

const NETWORK: Record<string, Network> = {
  in: "In",
  out: "Out",
  self_pay: "Self-pay",
  not_covered: "Not covered",
};
const PAID_WITH: Record<string, PaidWith> = {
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

interface ApiVisit {
  id: string;
  date: string;
  person: string;
  provider: string;
  type: string;
  network: string;
  billed: number;
  insurance_paid: number | null;
  you_paid: number;
  paid_with: string;
  note: string;
  documents: { id: string; type: string; label: string }[];
  reimbursements: { id: string; date: string; source: string; amount: number; pending: boolean }[];
}

const toVisit = (v: ApiVisit): Visit => ({
  id: v.id,
  date: v.date,
  person: v.person,
  provider: v.provider,
  type: v.type,
  network: NETWORK[v.network],
  billed: v.billed,
  insurancePaid: v.insurance_paid,
  youPaid: v.you_paid,
  paidWith: PAID_WITH[v.paid_with],
  note: v.note,
  documents: v.documents.map((d) => ({ id: d.label, type: DOCUMENT[d.type] })),
  reimbursements: v.reimbursements.map((r) => ({ ...r, source: SOURCE[r.source] })),
});

const fromVisit = (v: VisitInput) =>
  JSON.stringify({
    date: v.date,
    person: v.person,
    provider: v.provider,
    type: v.type,
    network: key(NETWORK, v.network),
    billed: v.billed,
    insurance_paid: v.insurancePaid,
    you_paid: v.youPaid,
    paid_with: key(PAID_WITH, v.paidWith),
    note: v.note ?? "",
  });

export const getSession = () => call<SessionInfo>("/api/session");

export const getVisits = async (entityId: string) =>
  (await call<ApiVisit[]>(`/api/entities/${entityId}/visits`)).map(toVisit);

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

export const getPlans = (entityId: string) => call<Plan[]>(`/api/entities/${entityId}/plans`);

export const getCoverage = (entityId: string) =>
  call<Coverage[]>(`/api/entities/${entityId}/coverage`);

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
    send: async (conversationId, text, file) => {
      const form = new FormData();
      form.append("text", text);
      if (file) form.append("file", file);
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
    addVisit: (v) => write("/visits", "POST", fromVisit(v)),
    updateVisit: (id, v) => write(`/visits/${id}`, "PUT", fromVisit(v)),
    deleteVisit: (id) => write(`/visits/${id}`, "DELETE"),
    addReimbursement: (visitId, r) =>
      write(
        `/visits/${visitId}/reimbursements`,
        "POST",
        JSON.stringify({ ...r, source: key(SOURCE, r.source) }),
      ),
    addMember: (email) => write("/members", "POST", JSON.stringify({ email })),
    removeMember: (userId) => write(`/members/${userId}`, "DELETE"),
  };
}
