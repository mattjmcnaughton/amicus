import { describe, expect, it } from "vitest";
import { apiPath, recordCall, reportContext, startDiagnostics } from "./diagnostics";

describe("reportContext", () => {
  it("keeps API paths without query strings, statuses and error class names only", () => {
    startDiagnostics();
    recordCall("put", "/api/entities/e1/people/Casey%20Example?x=8765431", 422, 41.6);
    recordCall("GET", "https://elsewhere.example.test/api/session", 200, 5);
    const error = new TypeError("Invalid amount 8765431 for Willowbrook Dermatology");
    window.dispatchEvent(new ErrorEvent("error", { error }));

    const context = reportContext("log");
    expect(context.api).toEqual([
      { method: "PUT", path: "/api/entities/e1/people/Casey%20Example", status: 422, ms: 42 },
    ]);
    expect(context.errors).toEqual([{ name: "TypeError" }]);
    const sent = JSON.stringify(context);
    for (const leak of ["8765431", "Willowbrook"]) expect(sent).not.toContain(leak);
  });

  it("refuses anything but an API path", () => {
    expect(apiPath("/api/session#top")).toBe("/api/session");
    expect(apiPath("/connect/abc")).toBeNull();
  });
});
