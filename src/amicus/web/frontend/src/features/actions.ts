import type { ChatActions, Conversation } from "./chat/types";
import type { Claim, Expense, ExpenseInput, Lifecycle, Member, Reimbursement } from "./domain";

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
};

/** In-memory writes for Storybook, with the same rules the API enforces. */
export function localActions(
  setExpenses: (f: (vs: Expense[]) => Expense[]) => void,
  setMembers: (f: (ms: Member[]) => Member[]) => void = () => {},
  setPeople: (f: (ps: string[]) => string[]) => void = () => {},
): Actions {
  return {
    async addExpense(v) {
      setExpenses((vs) => [
        {
          ...v,
          id: newId("v"),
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
        messages: c.messages.map((m) =>
          m.proposal?.id === id ? { ...m, proposal: { ...m.proposal, status } } : m,
        ),
      })),
    );
  return {
    async newConversation() {
      const id = newId("c");
      setConversations((cs) => [{ id, title: "New conversation", messages: [] }, ...cs]);
      return id;
    },
    async send(conversationId, text, file) {
      const me = {
        id: newId("m"),
        role: "user" as const,
        text,
        document: file ? { id: newId("d"), type: "other", label: file.name, pages: 1 } : null,
        proposal: null,
      };
      const ai = {
        id: newId("m"),
        role: "assistant" as const,
        text: STUB_REPLY,
        document: null,
        proposal: null,
      };
      setConversations((cs) =>
        cs.map((c) => (c.id === conversationId ? { ...c, messages: [...c.messages, me, ai] } : c)),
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
