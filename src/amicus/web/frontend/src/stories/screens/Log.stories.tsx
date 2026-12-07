import type { Meta, StoryObj } from "@storybook/react-vite";
import { fn } from "storybook/test";
import { Log } from "../../features/log/Log";
import { Frame } from "../../ui";
import { people, visits } from "../mocks/fixtures";

const meta = {
  title: "Screens/Log",
  component: Log,
  decorators: [
    (Story) => (
      <Frame>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: { visits, people, onAddFromDocument: fn().mockName("addFromDocument") },
} satisfies Meta<typeof Log>;
export default meta;
type Story = StoryObj<typeof meta>;

export const AllVisits: Story = {};
export const HsaReimbursable: Story = { args: { filter: "hsa" } };
export const WaitingForEob: Story = { args: { filter: "eob" } };
export const MissingReceipt: Story = { args: { filter: "missing" } };
/** A partly reimbursed visit: record another reimbursement, capped at what was paid. */
export const VisitDetail: Story = { args: { selectedId: "v03" } };
export const Empty: Story = { args: { visits: [] } };
