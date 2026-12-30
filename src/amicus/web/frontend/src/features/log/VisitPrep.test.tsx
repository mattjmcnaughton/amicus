import { cleanup, render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it } from "vitest";
import { mriPrep } from "../../stories/mocks/visitPrep";
import { VisitPrepPanel, withTerms } from "./VisitPrep";

afterEach(cleanup);

describe("VisitPrepPanel", () => {
  it("shows each part's status and the questions to ask", async () => {
    render(<VisitPrepPanel load={async () => mriPrep} />);
    // Only prior authorization needs doing before this visit.
    const todo = (await screen.findByText("Do before")).closest("li") as HTMLElement;
    expect(within(todo).getByRole("button", { name: "Prior authorization" })).toBeTruthy();
    expect(screen.getAllByText("Do before")).toHaveLength(1);
    expect(screen.getByRole("heading", { name: "Ask Example Parkway Imaging" })).toBeTruthy();
    expect(screen.getByRole("heading", { name: "Ask your insurer" })).toBeTruthy();
    expect(screen.getByText("What Amicus can't know")).toBeTruthy();
  });

  it("says so when the prep can't load", async () => {
    render(<VisitPrepPanel load={() => Promise.reject(new Error("offline"))} />);
    expect((await screen.findByRole("alert")).textContent).toContain("Couldn't load the prep");
  });
});

describe("withTerms", () => {
  it("tips each glossary word once, keeping the sentence's text", () => {
    const text = "Ask for a Good Faith Estimate. A Good Faith Estimate isn't a referral.";
    const { container } = render(<p>{withTerms(text)}</p>);
    const tips = [...container.querySelectorAll("button")];
    expect(tips.map((b) => b.textContent)).toEqual(["Good Faith Estimate", "referral"]);
    // Without the tips' popovers, the sentence reads as it came.
    for (const tip of container.querySelectorAll("[popover]")) tip.remove();
    expect(container.textContent).toBe(text);
  });
});
