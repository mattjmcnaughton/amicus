// The Amicus API, mapped to the screens' types. Amounts stay integer cents.
import type { Actions } from "./actions";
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
  const res = await fetch(path, {
    ...init,
    headers: init?.body ? { "Content-Type": "application/json" } : undefined,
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
