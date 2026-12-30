import type { ChatActions, Conversation, Message, Proposal } from "./chat/types";
import type {
  Claim,
  Expense,
  ExpenseInput,
  Lifecycle,
  Member,
  PaymentInput,
  Provider,
  ProviderInput,
  Reimbursement,
  Visit,
  VisitInput,
} from "./domain";
import type { VisitPrep } from "./log/VisitPrep";

/** Writes the screens make. Each rejects with an Error whose message is safe to show. */
export interface Actions {
  addExpense(v: ExpenseInput): Promise<void>;
  updateExpense(id: string, v: ExpenseInput): Promise<void>;
  deleteExpense(id: string): Promise<void>;
  addReimbursement(expenseId: string, r: Omit<Reimbursement, "id">): Promise<void>;
  /** Records or updates the expense's claim; null removes it. */
  setClaim(expenseId: string, claim: Claim | null): Promise<void>;
  addPerson(name: string): Promise<void>;
  renamePerson(name: string, to: string): Promise<void>;
  removePerson(name: string): Promise<void>;
  addMember(email: string): Promise<void>;
  removeMember(userId: string): Promise<void>;
  listVisits(): Promise<Visit[]>;
  createVisit(v: VisitInput): Promise<Visit>;
  updateVisit(id: string, v: VisitInput): Promise<void>;
  /** The visit's claims stay, without a visit. */
  deleteVisit(id: string): Promise<void>;
  /** Links the claim to a visit, or unlinks it with null. */
  linkClaim(expense: Expense, visitId: string | null): Promise<void>;
  /** Ids of expenses whose claim number contains `claimNumber`, ignoring case, spaces and dashes. */
  findClaims(claimNumber: string): Promise<string[]>;
  listProviders(): Promise<Provider[]>;
  addProvider(p: ProviderInput): Promise<void>;
  updateProvider(id: string, p: ProviderInput): Promise<void>;
  deleteProvider(id: string): Promise<void>;
  recordPayment(p: PaymentInput): Promise<void>;
  /** What to sort out before an upcoming visit. */
  getVisitPrep(visitId: string): Promise<VisitPrep>;
}

/** Visits and providers for Storybook, changed in place so a reload sees each write. */
export interface LocalLedger {
  visits: Visit[];
  providers: Provider[];
  /** Storybook has no server to work out a visit's prep, so every visit shows this one. */
  prep?: VisitPrep;
}

let next = 0;
const newId = (prefix: string) => `${prefix}-local-${++next}`;

/** Storybook has no server to work out statuses, so a new or changed expense shows this. */
const UNKNOWN_STAGE: Lifecycle = {
  claim: "submitted",
  payment: "wait_for_eob",
  reimbursement: "insurance_first",
  owed: null,
  amount: null,
  nextStep: "(Storybook) The server works out this expense's statuses.",
  due: null,
  proof: "not_needed",
};

const visitStage = (v: VisitInput, was?: Visit): Pick<Visit, "status" | "nextStep"> => ({
  status: v.noClaimExpected
    ? "no_claim_expected"
    : !was?.claimIds.length && v.date > new Date().toISOString().slice(0, 10)
      ? "upcoming"
      : v.allClaimsIn
        ? "complete"
        : was && was.claimIds.length > 0
          ? "waiting_for_eobs"
          : "no_eob_yet",
  nextStep: "(Storybook) The server works out this visit's next step.",
});

const normalize = (s: string) => s.replace(/[\s-]/g, "").toLowerCase();

/** In-memory writes for Storybook, with the same rules the API enforces. */
export function localActions(
  setExpenses: (f: (vs: Expense[]) => Expense[]) => void,
  setMembers: (f: (ms: Member[]) => Member[]) => void = () => {},
  setPeople: (f: (ps: string[]) => string[]) => void = () => {},
  ledger: LocalLedger = { visits: [], providers: [] },
  expenses: Expense[] = [],
): Actions {
  const refuse = (message: string) => Promise.reject(new Error(message));
  return {
    async addExpense(v) {
      setExpenses((vs) => [
        {
          ...v,
          id: newId("v"),
          visitId: v.visitId ?? null,
          serviceLines: [],
          payments: [],
          suggestedVisitIds: [],
          documents: [],
          reimbursements: [],
          claim: null,
          lifecycle: UNKNOWN_STAGE,
        },
        ...vs,
      ]);
    },
    async updateExpense(id, v) {
      setExpenses((vs) => vs.map((x) => (x.id === id ? { ...x, ...v } : x)));
    },
    async deleteExpense(id) {
      setExpenses((vs) => vs.filter((x) => x.id !== id));
    },
    async addReimbursement(expenseId, r) {
      setExpenses((vs) =>
        vs.map((x) =>
          x.id === expenseId
            ? { ...x, reimbursements: [...x.reimbursements, { ...r, id: newId("r") }] }
            : x,
        ),
      );
    },
    async setClaim(expenseId, claim) {
      setExpenses((vs) =>
        vs.map((x) => (x.id === expenseId ? { ...x, claim, lifecycle: UNKNOWN_STAGE } : x)),
      );
    },
    async addPerson(name) {
      setPeople((ps) => [...ps, name]);
    },
    async renamePerson(name, to) {
      setPeople((ps) => ps.map((p) => (p === name ? to : p)));
      setExpenses((vs) => vs.map((x) => (x.patient === name ? { ...x, patient: to } : x)));
    },
    async removePerson(name) {
      setPeople((ps) => ps.filter((p) => p !== name));
    },
    async addMember(email) {
      setMembers((ms) => [...ms, { userId: newId("u"), email, role: "member" }]);
    },
    async removeMember(userId) {
      setMembers((ms) => ms.filter((m) => m.userId !== userId));
    },
    async listVisits() {
      return ledger.visits.map((v) => ({ ...v }));
    },
    async createVisit(input) {
      const visit: Visit = {
        ...input,
        ...visitStage(input),
        id: newId("visit"),
        claimIds: [],
        suggestedClaimIds: [],
      };
      ledger.visits = [visit, ...ledger.visits];
      return visit;
    },
    async updateVisit(id, input) {
      ledger.visits = ledger.visits.map((v) =>
        v.id === id ? { ...v, ...input, ...visitStage(input, v) } : v,
      );
    },
    async deleteVisit(id) {
      ledger.visits = ledger.visits.filter((v) => v.id !== id);
      setExpenses((vs) => vs.map((x) => (x.visitId === id ? { ...x, visitId: null } : x)));
    },
    async linkClaim(expense, visitId) {
      const visit = ledger.visits.find((v) => v.id === visitId);
      if (visit && visit.patient !== expense.patient) {
        return refuse("This claim is for a different patient than the visit.");
      }
      ledger.visits = ledger.visits.map((v) => ({
        ...v,
        claimIds:
          v.id === visitId
            ? [...v.claimIds, expense.id]
            : v.claimIds.filter((c) => c !== expense.id),
        suggestedClaimIds: v.suggestedClaimIds.filter((c) => c !== expense.id || !visitId),
        status: v.id === visitId && v.status === "no_eob_yet" ? "waiting_for_eobs" : v.status,
      }));
      setExpenses((vs) =>
        vs.map((x) => (x.id === expense.id ? { ...x, visitId, suggestedVisitIds: [] } : x)),
      );
    },
    async findClaims(claimNumber) {
      const q = normalize(claimNumber);
      return expenses
        .filter((x) => x.claim && normalize(x.claim.claimNumber).includes(q))
        .map((x) => x.id);
    },
    async listProviders() {
      return ledger.providers.map((p) => ({ ...p }));
    },
    async addProvider(p) {
      if (ledger.providers.some((x) => normalize(x.name) === normalize(p.name))) {
        return refuse("A provider with that name is already listed.");
      }
      ledger.providers = [...ledger.providers, { ...p, id: newId("p"), claimCount: 0 }].sort(
        (a, b) => a.name.localeCompare(b.name),
      );
    },
    async updateProvider(id, p) {
      if (ledger.providers.some((x) => x.id !== id && normalize(x.name) === normalize(p.name))) {
        return refuse("A provider with that name is already listed.");
      }
      ledger.providers = ledger.providers.map((x) => (x.id === id ? { ...x, ...p } : x));
    },
    async deleteProvider(id) {
      if (ledger.providers.find((x) => x.id === id)?.claimCount) {
        return refuse("Claims name this provider. Edit it instead.");
      }
      ledger.providers = ledger.providers.filter((x) => x.id !== id);
    },
    async recordPayment(p) {
      if (p.allocations.reduce((s, a) => s + a.amount, 0) > p.amount) {
        return refuse("The parts can't add up to more than the payment.");
      }
      const paymentId = newId("pay");
      setExpenses((vs) =>
        vs.map((x) => {
          const part = p.allocations.find((a) => a.expenseId === x.id);
          if (!part) return x;
          const allocation = {
            paymentId,
            date: p.date,
            amount: part.amount,
            paymentMethod: p.paymentMethod,
            proven: !!p.confirmationId,
          };
          return { ...x, payments: [...x.payments, allocation] };
        }),
      );
    },
    async getVisitPrep() {
      return ledger.prep ?? refuse("(Storybook) The server works out a visit's prep.");
    },
  };
}

const STUB_REPLY =
  "(Stub model) In the app this reply is phrased from figures Amicus computes from your plan and Log.";

/** In-memory chat for Storybook: confirming an update proposal calls `onConfirmUpdate`. */
export function localChatActions(
  setConversations: (f: (cs: Conversation[]) => Conversation[]) => void,
  onConfirmUpdate: () => void = () => {},
): ChatActions {
  const setProposal = (id: string, status: "confirmed" | "discarded") =>
    setConversations((cs) =>
      cs.map((c) => ({
        ...c,
        messages: c.messages.map((m) => {
          const set = (p: Proposal) => (p.id === id ? { ...p, status } : p);
          return {
            ...m,
            proposal: m.proposal && set(m.proposal),
            ...(m.proposals && { proposals: m.proposals.map(set) }),
          };
        }),
      })),
    );
  return {
    async newConversation() {
      const id = newId("c");
      setConversations((cs) => [{ id, title: "New conversation", messages: [] }, ...cs]);
      return id;
    },
    async send(conversationId, text, files = [], thinkHarder = false) {
      // As the API does it: each file is its own message with its own reply.
      const turn = (words: string, file?: File): Message[] => [
        {
          id: newId("m"),
          role: "user",
          text: words,
          document: file ? { id: newId("d"), type: "other", label: file.name, pages: 1 } : null,
          proposal: null,
        },
        {
          id: newId("m"),
          role: "assistant",
          text: STUB_REPLY,
          document: null,
          proposal: null,
          // Documents are always read by the everyday model.
          thought_harder: thinkHarder && !file,
        },
      ];
      const added =
        files.length > 0 ? files.flatMap((f, i) => turn(i === 0 ? text : "", f)) : turn(text);
      setConversations((cs) =>
        cs.map((c) =>
          c.id === conversationId ? { ...c, messages: [...c.messages, ...added] } : c,
        ),
      );
    },
    async confirm(proposalId) {
      setProposal(proposalId, "confirmed");
      onConfirmUpdate();
    },
    async discard(proposalId) {
      setProposal(proposalId, "discarded");
    },
  };
}
