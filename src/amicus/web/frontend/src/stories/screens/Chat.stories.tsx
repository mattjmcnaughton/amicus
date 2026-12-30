import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localChatActions } from "../../features/actions";
import { Chat } from "../../features/chat/Chat";
import type { Conversation } from "../../features/chat/types";
import { Kit } from "../../kit";
import {
  askAcrossExpensesConversation,
  conversations,
  photoReceiptConversation,
} from "../mocks/fixtures";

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
    (Story) => (
      <Kit className="flex h-dvh">
        <Story />
      </Kit>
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
/** Chat as the panel beside the Log: narrow, with the conversations behind a button. */
export const Panel: Story = {
  args: { place: { compact: true, onExpand() {}, onHide() {}, onDock() {} } },
  decorators: [
    (Story) => (
      <div className="ml-auto flex w-[26rem] border-l border-line">
        <Story />
      </div>
    ),
  ],
};
/** A phone-camera photo of a receipt (JPEG) read into a proposed new expense; confirm or edit it. */
export const ExpenseFromPhoto: Story = {
  args: { conversations: [photoReceiptConversation, ...conversations] },
};
/**
 * A reply in Markdown: bold figures, a table and a list. The question is target
 * behavior, not built yet: Chat on main answers deductible and cost-estimate
 * questions only.
 */
export const AskAcrossExpenses: Story = {
  args: { conversations: [askAcrossExpensesConversation, ...conversations] },
};
