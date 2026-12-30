import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localActions } from "../../features/actions";
import { Log } from "../../features/log/Log";
import { Frame } from "../../ui";
import { people, expenses } from "../mocks/fixtures";

/** The Log with in-memory writes, so adding, editing and reimbursing all work. */
function Stateful(args: Omit<ComponentProps<typeof Log>, "actions">) {
  const [rows, setRows] = useState(args.expenses);
  return <Log {...args} expenses={rows} actions={localActions(setRows)} />;
}

const meta = {
  title: "Screens/Log",
  component: Stateful,
  decorators: [
    (Story) => (
      <Frame>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: { expenses, people },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

export const AllExpenses: Story = {};
export const WaitingOnInsurance: Story = { args: { filter: "insurance" } };
export const YouOwe: Story = { args: { filter: "owe" } };
export const ReadyToReimburse: Story = { args: { filter: "reimburse" } };
export const MissingDocuments: Story = { args: { filter: "missing" } };
/** A partly reimbursed expense: record another reimbursement, capped at what was paid. */
export const ExpenseDetail: Story = { args: { selectedId: "v03" } };
export const Empty: Story = { args: { expenses: [] } };
/** An expense with its EOB figures: "Read this EOB step by step" walks from billed amount to what's owed. */
export const ReadAnEob: Story = {
  args: {
    selectedId: "v03",
    expenses: expenses.map((v) =>
      v.id === "v03"
        ? { ...v, allowedAmount: 30000, deductibleApplied: 9375, patientResponsibility: 13500 }
        : v,
    ),
  },
};
