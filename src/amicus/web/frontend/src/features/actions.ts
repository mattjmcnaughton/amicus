import type { ChatActions, Conversation } from "./chat/types";
import type { Member, Reimbursement, Visit, VisitInput } from "./domain";

/** Writes the screens make. Each rejects with an Error whose message is safe to show. */
export interface Actions {
  addVisit(v: VisitInput): Promise<void>;
  updateVisit(id: string, v: VisitInput): Promise<void>;
  deleteVisit(id: string): Promise<void>;
  addReimbursement(visitId: string, r: Omit<Reimbursement, "id">): Promise<void>;
  addMember(email: string): Promise<void>;
  removeMember(userId: string): Promise<void>;
}

let next = 0;
const newId = (prefix: string) => `${prefix}-local-${++next}`;

/** In-memory writes for Storybook, with the same rules the API enforces. */
export function localActions(
  setVisits: (f: (vs: Visit[]) => Visit[]) => void,
  setMembers: (f: (ms: Member[]) => Member[]) => void = () => {},
): Actions {
  return {
    async addVisit(v) {
      setVisits((vs) => [{ ...v, id: newId("v"), documents: [], reimbursements: [] }, ...vs]);
    },
    async updateVisit(id, v) {
      setVisits((vs) => vs.map((x) => (x.id === id ? { ...x, ...v } : x)));
    },
    async deleteVisit(id) {
      setVisits((vs) => vs.filter((x) => x.id !== id));
    },
    async addReimbursement(visitId, r) {
      setVisits((vs) =>
        vs.map((x) =>
          x.id === visitId
            ? { ...x, reimbursements: [...x.reimbursements, { ...r, id: newId("r") }] }
            : x,
        ),
      );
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
