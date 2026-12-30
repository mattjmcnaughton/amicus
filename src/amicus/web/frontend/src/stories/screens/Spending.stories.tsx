import type { Meta, StoryObj } from "@storybook/react-vite";
import { Spending } from "../../features/spending/Spending";
import { Kit } from "../../kit";
import { expenses } from "../mocks/fixtures";
import { emptySpending, householdSpending, midYearSpending } from "../mocks/spending";

const meta = {
  title: "Screens/Spending",
  component: Spending,
  decorators: [
    (Story) => (
      <Kit theme="light" className="min-h-dvh bg-ground">
        <Story />
      </Kit>
    ),
  ],
  args: { summary: householdSpending, expenses, onYear: () => {} },
} satisfies Meta<typeof Spending>;
export default meta;
type Story = StoryObj<typeof meta>;

/** Example Household: by month and person, beside US families of 3, with bills to negotiate. */
export const Household: Story = {};
/** September: the average month leaves out October to December. */
export const MidYear: Story = { args: { summary: midYearSpending } };
/** One person and nothing spent, and no bill with a balance. */
export const NothingYet: Story = { args: { summary: emptySpending, expenses: [] } };
/** A bill with coded lines that disagrees with the EOB: Codes replaces Itemized. */
export const CodedBillToCheck: Story = {
  args: {
    expenses: expenses
      .filter((e) => e.id === "v08")
      .map((e) => ({
        ...e,
        lifecycle: { ...e.lifecycle, payment: "check_before_paying" as const, owed: 13800 },
      })),
  },
};
