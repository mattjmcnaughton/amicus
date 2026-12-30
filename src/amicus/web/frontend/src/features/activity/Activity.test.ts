import { describe, expect, it } from "vitest";
import type { ActivityEntry } from "../api";
import { fieldsSaid, grouped, said } from "./Activity";

const entry = (id: number, action: string, group = `g${id}`, actor = "user"): ActivityEntry => ({
  id,
  occurred_at: "2026-12-29T17:30:00Z",
  action,
  actor: {
    type: actor as ActivityEntry["actor"]["type"],
    name: actor === "agent_key" ? "Claude" : "jordan@example.test",
    on_behalf_of: null,
    connection_host: null,
  },
  target: { type: action.split(".")[0], id: "x", label: "Add a visit" },
  fields: [],
  group_id: group,
});

describe("said", () => {
  it("names records in the screens' words and tells a direct write from an applied one", () => {
    expect(said(entry(1, "expense.updated"))).toBe("changed a claim");
    expect(said(entry(1, "visit.deleted"))).toBe("deleted a visit");
    expect(said(entry(1, "agent_write.requested", "g", "agent_key"))).toBe("asked to add a visit");
    expect(said(entry(1, "agent_write.applied", "g", "agent_key"))).toBe("applied its change");
    expect(said(entry(1, "agent_write.applied"))).toBe("applied an agent's change");
  });
});

describe("fieldsSaid", () => {
  it("names a record's parts once, keeps the claim's own fields, and stops at three", () => {
    expect(fieldsSaid(["service_lines.code", "service_lines.units", "claim.status"])).toBe(
      "service lines, claim status",
    );
    expect(fieldsSaid(["a", "b", "c", "d", "e"])).toBe("a, b, c and 2 more");
  });
});

describe("grouped", () => {
  it("leads a direct write with the record it made, and a person's answer with the answer", () => {
    const direct = grouped([
      entry(3, "agent_write.applied", "call", "agent_key"),
      entry(2, "visit.created", "call", "agent_key"),
      entry(1, "agent_write.requested", "call", "agent_key"),
    ]);
    expect(direct[0].map((e) => e.action)).toEqual([
      "visit.created",
      "agent_write.applied",
      "agent_write.requested",
    ]);
    const answered = grouped([
      entry(5, "visit.created", "a"),
      entry(4, "agent_write.applied", "a"),
    ]);
    expect(answered[0][0].action).toBe("agent_write.applied");
  });

  it("folds one request's entries under its decision, keeping requests apart", () => {
    const groups = grouped([
      entry(3, "expense.updated", "confirm"),
      entry(2, "proposal.confirmed", "confirm"),
      entry(1, "proposal.proposed", "upload"),
    ]);
    expect(groups.map((g) => g.map((e) => e.action))).toEqual([
      ["proposal.confirmed", "expense.updated"],
      ["proposal.proposed"],
    ]);
  });
});
