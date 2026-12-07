import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localChatActions } from "../../features/actions";
import { Chat } from "../../features/chat/Chat";
import type { Conversation } from "../../features/chat/types";
import { Frame } from "../../ui";
import { conversations } from "../mocks/fixtures";

type Args = Omit<
  ComponentProps<typeof Chat>,
  "actions" | "conversation" | "conversations" | "onSelect"
> & { conversations: Conversation[] };

/** Chat with in-memory writes: confirm or discard the EOB proposal, or ask a question. */
function Stateful(args: Args) {
  const [list, setList] = useState(args.conversations);
  const [current, setCurrent] = useState(list[0]?.id);
  return (
    <Chat
      {...args}
      conversations={list}
      conversation={list.find((c) => c.id === current)}
      onSelect={setCurrent}
      actions={localChatActions(setList)}
    />
  );
}

const meta = {
  title: "Screens/Chat",
  component: Stateful,
  decorators: [
    (Story, { args }) => (
      <Frame highlightSoon={args.attachOpen}>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: {
    conversations,
    modelLabel: "openai/gpt-6-luna through OpenRouter, zero data retention, your key",
  },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

export const ProposalPending: Story = {};
export const ProposalConfirmed: Story = {
  args: {
    conversations: conversations.map((c) => ({
      ...c,
      messages: c.messages.map((m) =>
        m.proposal ? { ...m, proposal: { ...m.proposal, status: "confirmed" as const } } : m,
      ),
    })),
  },
};
export const Empty: Story = { args: { conversations: [] } };
/** The attach menu: documents and plans are live; email forwarding is coming soon. */
export const AttachMenu: Story = { args: { attachOpen: true } };
