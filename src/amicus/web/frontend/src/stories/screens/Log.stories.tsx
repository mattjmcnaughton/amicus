import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localActions } from "../../features/actions";
import { Log } from "../../features/log/Log";
import { Frame } from "../../ui";
import { people, visits } from "../mocks/fixtures";

/** The Log with in-memory writes, so adding, editing and reimbursing all work. */
function Stateful(args: Omit<ComponentProps<typeof Log>, "actions">) {
  const [rows, setRows] = useState(args.visits);
  return <Log {...args} visits={rows} actions={localActions(setRows)} />;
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
  args: { visits, people },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

export const AllVisits: Story = {};
export const HsaReimbursable: Story = { args: { filter: "hsa" } };
export const WaitingForEob: Story = { args: { filter: "eob" } };
export const MissingReceipt: Story = { args: { filter: "missing" } };
/** A partly reimbursed visit: record another reimbursement, capped at what was paid. */
export const VisitDetail: Story = { args: { selectedId: "v03" } };
export const Empty: Story = { args: { visits: [] } };
