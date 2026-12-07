import type { Meta, StoryObj } from "@storybook/react-vite";
import { fn } from "storybook/test";
import { Chat } from "../../features/chat/Chat";
import { Frame } from "../../ui";

const meta = {
  title: "Screens/Chat",
  component: Chat,
  decorators: [
    (Story, { args }) => (
      <Frame highlightSoon={args.attachOpen}>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: { onConfirm: fn().mockName("confirm"), onDiscard: fn().mockName("discard") },
} satisfies Meta<typeof Chat>;
export default meta;
type Story = StoryObj<typeof meta>;

export const ProposalPending: Story = {};
export const ProposalConfirmed: Story = { args: { proposal: "confirmed" } };
export const ProposalDiscarded: Story = { args: { proposal: "discarded" } };
/** The attach menu: one live source, three coming soon (outlined). */
export const AttachMenu: Story = { args: { attachOpen: true } };
