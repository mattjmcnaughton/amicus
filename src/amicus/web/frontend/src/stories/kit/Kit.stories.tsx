import type { Meta, StoryObj } from "@storybook/react-vite";
import type { Status } from "../../features/domain";
import { Frame, Soon, StatusChip } from "../../ui";

const meta = { title: "Kit", parameters: { layout: "padded" } } satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

const statuses: Status[] = [
  "HSA eligible",
  "Partly reimbursed",
  "Reimbursed",
  "Waiting for EOB",
  "Missing receipt",
  "Paid from HSA",
  "Paid from FSA",
];

export const StatusChips: Story = {
  render: () => (
    <Frame>
      <div className="toolbar" style={{ padding: 16 }}>
        {statuses.map((s) => (
          <StatusChip key={s} status={s} />
        ))}
      </div>
    </Frame>
  ),
};
export const ComingSoonBadges: Story = {
  render: () => (
    <Frame highlightSoon>
      <div className="toolbar" style={{ padding: 16 }}>
        <span className="soon-item">
          Plans <Soon />
        </span>
        <button type="button" className="btn soon-item" disabled>
          Upload plan PDF <Soon />
        </button>
        <span className="soon-item">
          Email forwarding <Soon label="coming soon" />
        </span>
      </div>
    </Frame>
  ),
};
