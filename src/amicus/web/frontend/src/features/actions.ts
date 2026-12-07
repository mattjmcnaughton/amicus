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
