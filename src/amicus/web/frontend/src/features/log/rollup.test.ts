import { expect, it } from "vitest";
import { expenses, visits } from "../../stories/mocks/fixtures";
import { knownTotal, matchesSearch, moneyToMove, rollUp } from "./rollup";

it("says what a total doesn't know instead of showing a smaller number", () => {
  expect(knownTotal([4400, null])).toBe("$44.00 + not known yet");
  expect(knownTotal([null])).toBe("Not known yet");
  expect(knownTotal([])).toBe("Not known yet");
  expect(knownTotal([4400, 3000])).toBe("$74.00");
});

it("rolls claims up into visits and keeps unlinked claims apart", () => {
  const { rows, unlinked } = rollUp(visits, expenses);
  expect(unlinked.map((e) => e.id)).toEqual(["v11"]);
  const urgent = rows.find((r) => r.visit.id === "visit-urgent");
  expect(urgent?.claims.map((c) => c.provider).sort()).toEqual([
    "Northgate Diagnostic Lab",
    "Northgate Urgent Care",
  ]);
  // The lab's balance is the person's move, whatever the visit's status says.
  expect(urgent?.bucket).toBe("needs_you");
  expect(urgent?.figure).toEqual({ label: "Balance due", text: "$30.00" });
  expect(urgent?.nextStep).toBe("Northgate Diagnostic Lab: Pay the $30.00 balance.");
  const allergy = rows.find((r) => r.visit.id === "visit-allergy");
  expect(allergy?.pill).toEqual(["No EOB yet", "honey"]);
  expect(allergy?.figure.text).toBe("Not known yet");
  // A balance due outranks a claim to link; without one, the link is what's asked.
  expect(rows.find((r) => r.visit.id === "visit-dental")?.pill[0]).toBe("Balance due");
  const paid = expenses.map((e) =>
    e.id === "v02" ? { ...e, lifecycle: { ...e.lifecycle, payment: "paid" as const } } : e,
  );
  const dental = rollUp(visits, paid).rows.find((r) => r.visit.id === "visit-dental");
  expect(dental?.pill).toEqual(["Claim to link", "sky"]);
  expect(dental?.nextStep).toBe(
    "A claim from Example Regional Anesthesia Group may belong to this visit. Link it if it does.",
  );
});

it("sums what there is to pay and to reimburse, over every claim", () => {
  const stage = (e: (typeof expenses)[number], payment: string, reimbursement: string) => ({
    ...e,
    lifecycle: { ...e.lifecycle, payment, reimbursement, amount: 1200 },
  });
  const [a, b, c] = expenses;
  const moved = moneyToMove([
    stage(a, "balance_due", "eligible_once_paid"),
    stage(b, "paid", "ready"),
    stage(c, "paid", "partly_received"),
  ] as typeof expenses);
  expect(moved).toEqual({ toPay: "$12.00 on 1 claim", toReimburse: "$24.00 on 2 claims" });
  expect(moneyToMove([])).toEqual({ toPay: null, toReimburse: null });
});

it("shows a claim whose visit hasn't loaded under a stand-in visit, not as unlinked", () => {
  const { rows, unlinked } = rollUp([], expenses);
  expect(unlinked).toHaveLength(1);
  expect(rows.find((r) => r.visit.id === "visit-urgent")?.claims).toHaveLength(2);
});

it("matches a provider by name, or a claim the server found by claim number", () => {
  const { rows } = rollUp(visits, expenses);
  const urgent = rows.find((r) => r.visit.id === "visit-urgent");
  if (!urgent) throw new Error("missing visit");
  expect(matchesSearch(urgent, "diagnostic", new Set())).toBe(true);
  expect(matchesSearch(urgent, "SYN 71002", new Set(["v12"]))).toBe(true);
  expect(matchesSearch(urgent, "willowbrook", new Set())).toBe(false);
});
