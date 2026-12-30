import { describe, expect, it } from "vitest";
import { pathTemplate, recordCall, reportContext, startDiagnostics } from "./diagnostics";

const ID = "3f2a9c10-1111-4222-8333-944455556666";

describe("pathTemplate", () => {
  it("replaces IDs and every value after a collection, keeping route words", () => {
    expect(pathTemplate(`/api/entities/${ID}/expenses/${ID}/claim`)).toBe(
      "/api/entities/:id/expenses/:id/claim",
    );
    expect(pathTemplate(`/api/entities/${ID}/people/Robin%20Example`)).toBe(
      "/api/entities/:id/people/:value",
    );
    // A person whose name is a route word is still a value.
    expect(pathTemplate(`/api/entities/${ID}/people/claim`)).toBe(
      "/api/entities/:id/people/:value",
    );
    expect(pathTemplate(`/api/entities/${ID}/people/people`)).toBe(
      "/api/entities/:id/people/:value",
    );
  });

  it("drops query strings and refuses paths it can't make safe", () => {
    expect(pathTemplate("/api/session?code=SYN-0042")).toBe("/api/session");
    expect(pathTemplate("/api/willowbrook-dermatology")).toBeNull();
    expect(pathTemplate("/elsewhere/entities")).toBeNull();
  });
});

describe("reportContext", () => {
  it("carries only templates, statuses and error class names", () => {
    startDiagnostics();
    recordCall("put", `/api/entities/${ID}/people/Casey%20Example?x=8765431`, 422, 41.6);
    recordCall("GET", "/api/willowbrook", 404, 5);
    const error = new TypeError("Invalid amount 8765431 for Willowbrook Dermatology");
    window.dispatchEvent(new ErrorEvent("error", { error }));

    const context = reportContext("log");
    expect(context.api).toEqual([
      { method: "PUT", path: "/api/entities/:id/people/:value", status: 422, ms: 42 },
    ]);
    expect(context.errors).toEqual([{ name: "TypeError" }]);
    const sent = JSON.stringify(context);
    for (const leak of ["8765431", "Willowbrook", "Casey", ID]) expect(sent).not.toContain(leak);
  });
});
