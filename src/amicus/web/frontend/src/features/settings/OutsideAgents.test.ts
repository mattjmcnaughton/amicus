import { expect, it, describe as suite } from "vitest";
import { KEY_PLACEHOLDER, connectSteps, describe } from "./OutsideAgents";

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

suite("connectSteps", () => {
  const url = "https://amicus.example.test/mcp";
  const key = "amk_SYN-example-key";

  it("puts the new key into the command for clients that take one", () => {
    const code = connectSteps("claude_code", url, key);
    expect(code.snippet).toBe(
      `claude mcp add --transport http amicus ${url} --header "Authorization: Bearer ${key}"`,
    );
    const amp = connectSteps("amp", url, key);
    expect(amp.snippet).toBe(
      `printf %s '${key}' | amp mcp remote --personal add Amicus ${url} --auth bearer --bearer-token-file -`,
    );
    expect([code.usesKey, amp.usesKey]).toEqual([true, true]);
  });

  it("shows a placeholder until a key exists, and the Claude app signs in with the address only", () => {
    expect(connectSteps("claude_code", url).snippet).toContain(`Bearer ${KEY_PLACEHOLDER}`);
    const app = connectSteps("claude", url, key);
    expect(app).toMatchObject({ usesKey: false, snippet: url });
  });
});
