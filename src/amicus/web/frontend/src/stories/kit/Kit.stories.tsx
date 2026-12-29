import type { Meta, StoryObj } from "@storybook/react-vite";
import { CLAIM_LABELS, REIMBURSEMENT_LABELS } from "../../features/domain";
import { Chip, Frame, Soon } from "../../ui";

const meta = { title: "Kit", parameters: { layout: "padded" } } satisfies Meta;
export default meta;
type Story = StoryObj<typeof meta>;

/** Claim and reimbursement chips; payment chips carry amounts, so the Log shows them. */
export const StatusChips: Story = {
  render: () => (
    <Frame>
      {[CLAIM_LABELS, REIMBURSEMENT_LABELS].map((labels) => (
        <div key={Object.keys(labels)[0]} className="toolbar" style={{ padding: 16 }}>
          {Object.values(labels).map(([label, tone]) => (
            <Chip key={label} tone={tone}>
              {label}
            </Chip>
          ))}
        </div>
      ))}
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
