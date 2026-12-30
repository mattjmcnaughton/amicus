import "@testing-library/jest-dom/vitest";
import { cleanup, fireEvent, render, screen, within } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { householdSpending, midYearSpending } from "../../stories/mocks/spending";
import type { Expense } from "../domain";
import { Spending } from "./Spending";
import { script } from "./scripts";

afterEach(cleanup);

const bill: Expense = {
  id: "x1",
  visitId: null,
  serviceLines: [],
  payments: [],
  suggestedVisitIds: [],
  date: "2026-04-07",
  patient: "Robin",
  provider: "Willowbrook Dermatology",
  type: "Specialist",
  networkStatus: null,
  coverage: "Self-pay",
  billedAmount: 25000,
  planPaid: null,
  amountPaid: 0,
  paymentMethod: "Card",
  documents: [],
  reimbursements: [],
  claim: null,
  lifecycle: {
    claim: "no_claim",
    payment: "balance_due",
    reimbursement: "not_eligible",
    owed: 25000,
    amount: 25000,
    nextStep: "",
    due: null,
    proof: "not_needed",
  },
};

it("averages over the months that have started, not all twelve", () => {
  render(<Spending summary={midYearSpending} onYear={() => {}} expenses={[]} />);
  // $1,484.50 over nine months.
  expect(screen.getByText("Average month").nextSibling).toHaveTextContent("$164.94");
  expect(screen.getByText("So far; the year isn't over.")).toBeInTheDocument();
});

it("shows one person's spending and rank against US people, not families", () => {
  render(<Spending summary={householdSpending} onYear={() => {}} expenses={[]} />);
  fireEvent.click(screen.getByRole("radio", { name: "Robin" }));
  expect(screen.getByText("$204.20", { selector: "p" })).toBeInTheDocument();
  expect(
    screen.getAllByText("More than about 51% of US people spend in a year").length,
  ).toBeGreaterThan(0);
});

it("offers a script only for a bill with a balance, asking 20% off what is owed", () => {
  const paid = { ...bill, id: "x2", lifecycle: { ...bill.lifecycle, payment: "paid" as const } };
  render(<Spending summary={householdSpending} onYear={() => {}} expenses={[bill, paid]} />);
  const rows = screen.getByRole("heading", { name: "Lower a bill" }).parentElement?.parentElement;
  expect(within(rows as HTMLElement).getAllByRole("button", { name: "Get a script" })).toHaveLength(
    1,
  );

  const email = script("discount", "email", bill);
  expect(email).toContain("the balance is $250.00");
  expect(email).toContain("would you accept $200.00");
  expect(email).toContain("Good Faith Estimate");
  expect(script("discount", "phone", { ...bill, coverage: "Covered" })).not.toContain(
    "Good Faith Estimate",
  );
});
