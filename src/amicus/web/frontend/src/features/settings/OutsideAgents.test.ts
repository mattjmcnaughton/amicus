import { describe as suite, expect, it } from "vitest";
import { describe } from "./OutsideAgents";

suite("describe", () => {
  it("shows a change's fields in words, amounts in dollars, IDs and blanks left out", () => {
    expect(
      describe({
        request_id: "SYN-1",
        claim_id: "v02",
        reimbursement: { date: "2026-12-20", source: "hsa", amount: 123456, note: "" },
        amount_paid: 4000,
        lines: [{}, {}],
        units: 3,
      }),
    ).toBe(
      "date 2026-12-20 · source hsa · amount $1,234.56 · amount paid $40.00 · 2 lines · units 3",
    );
  });
});
