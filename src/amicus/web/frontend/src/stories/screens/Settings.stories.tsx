import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localActions } from "../../features/actions";
import type { AgentSettings, ChatSettings } from "../../features/api";
import { ChatAccess } from "../../features/settings/ChatAccess";
import { OutsideAgents } from "../../features/settings/OutsideAgents";
import { Settings } from "../../features/settings/Settings";
import { Kit } from "../../kit";
import { agentKeys, agentWrites, entities, members, people } from "../mocks/fixtures";

function Stateful(args: Omit<ComponentProps<typeof Settings>, "actions">) {
  const [list, setList] = useState(args.members);
  const [names, setNames] = useState(args.people);
  return (
    <Settings
      {...args}
      members={list}
      people={names}
      actions={localActions(() => {}, setList, setNames)}
    />
  );
}

const meta = {
  title: "Screens/Settings",
  component: Stateful,
  decorators: [
    (Story) => (
      <Kit className="min-h-dvh">
        <Story />
      </Kit>
    ),
  ],
  args: { entity: entities[0], members, people, me: members[0].email },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Owner: Story = {};
/** A member sees no invite form and can only leave. */
export const Member: Story = { args: { me: members[1].email } };

function Agents({ isOwner }: { isOwner: boolean }) {
  const [settings, setSettings] = useState<AgentSettings>({
    outside_access: "summaries",
    outside_mode: "ask_first",
  });
  const [keys, setKeys] = useState(agentKeys);
  const [writes, setWrites] = useState(agentWrites);
  return (
    <OutsideAgents
      serverUrl="https://amicus.example.test/mcp"
      settings={settings}
      keys={keys}
      writes={writes}
      onAnswer={async (id) => setWrites((list) => list.filter((w) => w.id !== id))}
      isOwner={isOwner}
      onChangeSettings={async (next) => setSettings(next)}
      onCreateKey={async (name) => {
        setKeys((list) => [
          ...list,
          { ...agentKeys[0], id: `k${list.length + 1}`, name, hint: "SYN0", last_used_at: null },
        ]);
        return "amk_SYN-example-key-shown-once-SYN0";
      }}
      onRevokeKey={async (id) => setKeys((list) => list.filter((k) => k.id !== id))}
    />
  );
}

/** Outside agents connect over MCP; the owner chooses what they may do. */
export const WithOutsideAgents: Story = { args: { agents: <Agents isOwner /> } };
/** A member makes their own keys but can't change what agents may do. */
export const OutsideAgentsAsMember: Story = {
  args: { me: members[1].email, agents: <Agents isOwner={false} /> },
};

function ChatAccessStory({ isOwner }: { isOwner: boolean }) {
  const [value, setValue] = useState<ChatSettings>({
    chat_access: "summaries",
    web_search: false,
  });
  return <ChatAccess value={value} isOwner={isOwner} onChange={async (next) => setValue(next)} />;
}

/** What Amicus's own chat may read (Summaries until the owner turns on Full access) and web search, off with its warning until the owner turns it on. */
export const WithChatAccess: Story = { args: { extra: <ChatAccessStory isOwner /> } };
/** A member sees the setting but can't change it. */
export const ChatAccessAsMember: Story = {
  args: { me: members[1].email, extra: <ChatAccessStory isOwner={false} /> },
};
