import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localChatActions } from "../../features/actions";
import { Chat } from "../../features/chat/Chat";
import type { Conversation } from "../../features/chat/types";
import { Kit } from "../../kit";
import {
  askAcrossExpensesConversation,
  conversations,
  explainClaimConversation,
  needsFullAccessConversation,
  photoReceiptConversation,
  severalDocumentsConversation,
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
/** The same claim number is already in the Log: the card warns, and Confirm still works. */
export const ImportedBefore: Story = {
  args: {
    conversations: conversations.map((c) => ({
      ...c,
      messages: c.messages.map((m) =>
        m.proposal
          ? {
              ...m,
              proposal: {
                ...m.proposal,
                duplicate: {
                  reason: "same_claim_number" as const,
                  date: "2026-09-03",
                  expense_id: "v06",
                },
              },
            }
          : m,
      ),
    })),
  },
};
export const Empty: Story = { args: { conversations: [] } };
/** The conversations have arrived and the chosen one has not yet. */
export const Loading: Story = {
  render: (args) => (
    <Chat
      {...args}
      conversation={undefined}
      loading
      onSelect={() => {}}
      actions={localChatActions(() => {})}
    />
  ),
};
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
 * Several documents sent in one message, each read into its own proposal, and an
 * EOB with two claims into two. The clean ones can be confirmed together; the one
 * with a value to check waits for a person.
 */
export const SeveralDocuments: Story = {
  args: { conversations: [severalDocumentsConversation, ...conversations], onOpen() {} },
};
/**
 * A reply in Markdown: bold figures, a table and a list. The assistant answers
 * this from spending totals and, with Full access, the claims themselves.
 */
export const AskAcrossExpenses: Story = {
  args: { conversations: [askAcrossExpensesConversation, ...conversations] },
};
/** An answer from the records: it cites them as [1], [2] and names the next steps. */
export const CitedAnswer: Story = {
  args: { conversations: [explainClaimConversation, ...conversations], onOpen() {} },
};
/** The same answer in the panel beside the Log. */
export const CitedAnswerPanel: Story = {
  args: { ...Panel.args, conversations: [explainClaimConversation], onOpen() {} },
  decorators: Panel.decorators,
};
/** With Summaries access, a record-level question points to the setting. */
export const NeedsFullAccess: Story = {
  args: { conversations: [needsFullAccessConversation], onOpen() {} },
};
