import { act, fireEvent, render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { EobWalkthrough, eobSteps } from "./EobWalkthrough";
import { Glossary } from "./Glossary";
import { Term } from "./Term";
import { GROUPS, SOURCES, TERMS, termIds } from "./terms";

const text = (node: unknown) => {
  const { container } = render(<span>{node as React.ReactNode}</span>);
  const s = container.textContent ?? "";
  container.remove();
  return s;
};

describe("terms", () => {
  it("names only groups, sources and terms that exist", () => {
    for (const id of termIds) {
      const t = TERMS[id];
      expect(GROUPS[t.group], `${id}.group`).toBeDefined();
      expect(SOURCES[t.source], `${id}.source`).toBeDefined();
      for (const r of t.related ?? []) expect(TERMS[r], `${id} related ${r}`).toBeDefined();
    }
  });
});

describe("Term", () => {
  it("opens its definition on click and closes on a second click", () => {
    render(
      <p>
        Your <Term id="coinsurance" /> is 20%.
      </p>,
    );
    const term = screen.getByRole("button", { name: "Coinsurance" });
    expect(term).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(term);
    expect(term).toHaveAttribute("aria-expanded", "true");
    const tip = document.getElementById(term.getAttribute("aria-controls") ?? "");
    expect(tip).toHaveTextContent(TERMS.coinsurance.short);
    expect(
      within(tip as HTMLElement).getByRole("link", { name: "More in the glossary" }),
    ).toHaveAttribute("href", "/glossary#coinsurance");
    fireEvent.click(term);
    expect(term).toHaveAttribute("aria-expanded", "false");
  });

  it("follows a close from outside, such as Escape or a tap elsewhere", () => {
    render(<Term id="deductible">deductible</Term>);
    const term = screen.getByRole("button", { name: "deductible" });
    fireEvent.click(term);
    const tip = document.getElementById(term.getAttribute("aria-controls") ?? "") as HTMLElement;
    act(() => tip.hidePopover());
    expect(term).toHaveAttribute("aria-expanded", "false");
    fireEvent.click(term);
    expect(term).toHaveAttribute("aria-expanded", "true");
  });
});

describe("eobSteps", () => {
  const rows = (s: ReturnType<typeof eobSteps>) =>
    s.map((step) => step.rows.map((r) => [r.key, r.cents]));

  it("adds balance billing to what you owe out of network", () => {
    const steps = eobSteps({
      network: "Out-of-network",
      billed: 18000,
      allowed: 15000,
      deductibleApplied: 0,
      planPaid: 9000,
      patientResponsibility: 9000,
    });
    expect(rows(steps)).toEqual([
      [["billed", 18000]],
      [
        ["above", 3000],
        ["allowed", 15000],
      ],
      [["deductible", 0]],
      [["paid", 9000]],
      [["share", 6000]],
      [
        ["cost-share", 6000],
        ["balance", 3000],
        ["owed", 9000],
      ],
    ]);
    expect(text(steps[3].why)).toContain("60% of the $150.00 left after the deductible");
    expect(text(steps[5].why)).toContain("matches the $90.00 your EOB says you owe");
  });

  it("writes off the network discount and takes the deductible first in network", () => {
    const steps = eobSteps({
      network: "In-network",
      billed: 25000,
      allowed: 12000,
      deductibleApplied: 5000,
      planPaid: 5600,
      patientResponsibility: 6400,
    });
    expect(rows(steps)).toEqual([
      [["billed", 25000]],
      [
        ["above", 13000],
        ["allowed", 12000],
      ],
      [["deductible", 5000]],
      [["paid", 5600]],
      [["share", 1400]],
      [["owed", 6400]],
    ]);
    expect(text(steps[1].why)).toContain("write off $130.00");
    expect(text(steps[4].why)).toContain("$14.00, 20% of $70.00");
  });

  it("warns that the provider may bill more when the EOB leaves balance billing out", () => {
    const steps = eobSteps({
      network: "Out-of-network",
      billed: 20000,
      allowed: 10000,
      deductibleApplied: null,
      planPaid: 7000,
      patientResponsibility: 3000,
    });
    expect(steps.map((s) => s.title)).not.toContain("Your deductible");
    expect(steps[steps.length - 1].rows[steps[steps.length - 1].rows.length - 1].cents).toBe(13000);
    expect(text(steps[steps.length - 1].why)).toContain("you could owe up to $130.00");
  });

  it("says by how much the EOB differs from the steps", () => {
    const steps = eobSteps({
      network: "In-network",
      billed: 10000,
      allowed: 8000,
      deductibleApplied: 0,
      planPaid: 6400,
      patientResponsibility: 2500,
    });
    expect(text(steps[steps.length - 1].why)).toContain(
      "$25.00, $9.00 more than these steps add up to",
    );
  });
});

describe("EobWalkthrough", () => {
  it("reveals one step at a time and starts over at the end", () => {
    render(
      <EobWalkthrough
        figures={{
          network: "In-network",
          billed: 10000,
          allowed: 8000,
          deductibleApplied: null,
          planPaid: 6400,
          patientResponsibility: 1600,
        }}
      />,
    );
    expect(screen.getByText("Step 1 of 5")).toBeInTheDocument();
    expect(screen.queryByText(/What the plan allows/)).toBeNull();
    fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText(/What the plan allows/)).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Back" }));
    expect(screen.queryByText(/What the plan allows/)).toBeNull();
    for (let i = 0; i < 4; i++) fireEvent.click(screen.getByRole("button", { name: "Next" }));
    expect(screen.getByText("Step 5 of 5")).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: "Start over" }));
    expect(screen.getByText("Step 1 of 5")).toBeInTheDocument();
  });
});

describe("Glossary", () => {
  it("finds a term by another name and says when nothing matches", () => {
    render(<Glossary />);
    const search = screen.getByRole("searchbox", { name: "Search terms" });
    fireEvent.change(search, { target: { value: "copay" } });
    expect(screen.getByRole("heading", { name: "Copayment" })).toBeInTheDocument();
    expect(screen.queryByRole("heading", { name: "Premium" })).toBeNull();
    fireEvent.change(search, { target: { value: "zzz" } });
    expect(screen.getByText("No term matches “zzz”.")).toBeInTheDocument();
  });
});
