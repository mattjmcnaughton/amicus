import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localChatActions } from "../../features/actions";
import { Chat } from "../../features/chat/Chat";
import type { Conversation, Proposal } from "../../features/chat/types";
import { Kit } from "../../kit";
import {
  askAcrossExpensesConversation,
  conversations,
  explainClaimConversation,
  needsFullAccessConversation,
  photoReceiptConversation,
  severalDocumentsConversation,
  webAnswerConversation,
  webSearchOffConversation,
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
    thinkHarderModel: "anthropic/claude-sonnet-5.6",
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
/** Each conversation's proposal replaced, to show other kinds of card. */
const withProposal = (change: (p: Proposal) => Proposal) =>
  conversations.map((c) => ({
    ...c,
    messages: c.messages.map((m) => (m.proposal ? { ...m, proposal: change(m.proposal) } : m)),
  }));

/** An appointment confirmation screenshot: a visit to add, with a provider already on file. */
export const VisitFromAppointment: Story = {
  args: {
    conversations: withProposal((p) => ({
      ...p,
      kind: "visit_new",
      expense_id: null,
      payload: {
        date: "2027-01-12",
        patient: "Robin",
        provider: "Willowbrook Dermatology",
        provider_npi: "0000000042",
        provider_address: "48 Example Parkway, Springfield, ST 00000",
        summary: "Annual skin check",
        category: "specialist",
        note: "9:40 AM (arrive 15 minutes early)",
        provider_match: {
          provider_id: "prov-willowbrook",
          name: "Willowbrook Dermatology",
          by: "name",
        },
      },
    })),
  },
};

/** An EOB from a provider not on file yet: the card says it will be added. */
export const NewProvider: Story = {
  args: {
    conversations: withProposal((p) => ({
      ...p,
      kind: "expense_new",
      expense_id: null,
      payload: {
        ...p.payload,
        provider: "Example Coast Oral Surgery",
        provider_npi: "0000000077",
        provider_address: "9 Example Parkway, Springfield, ST 00000",
        provider_match: null,
      },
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
/** An answer that used the web: it shows what was searched and links each page, which opens in a new tab. */
export const SearchedTheWeb: Story = {
  args: { conversations: [webAnswerConversation], onOpen() {} },
};
/** Web search is off: the answer says it didn't search and links the setting. */
export const WebSearchOff: Story = {
  args: { conversations: [webSearchOffConversation], onOpen() {} },
};
/** "Think harder": an answer from the stronger model says it cost more. Press the bulb to switch it on. */
export const ThoughtHarder: Story = {
  args: {
    conversations: [
      {
        ...explainClaimConversation,
        messages: explainClaimConversation.messages.map((m) =>
          m.role === "assistant" ? { ...m, thought_harder: true } : m,
        ),
      },
    ],
    onOpen() {},
  },
};
