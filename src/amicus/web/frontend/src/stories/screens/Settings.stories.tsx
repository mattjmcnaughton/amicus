import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localActions } from "../../features/actions";
import type { AgentKey, AgentSettings } from "../../features/api";
import { OutsideAgents } from "../../features/settings/OutsideAgents";
import { Settings } from "../../features/settings/Settings";
import { Frame } from "../../ui";
import { entities, members, people } from "../mocks/fixtures";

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
      <Frame>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: { entity: entities[0], members, people, me: members[0].email },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Owner: Story = {};
/** A member sees no invite form and can only leave. */
export const Member: Story = { args: { me: members[1].email } };

const agentKeys: AgentKey[] = [
  {
    id: "k1",
    name: "Amp on my laptop",
    hint: "Q7xz",
    kind: "key",
    client_host: null,
    created_at: "2026-12-20T15:00:00Z",
    last_used_at: "2026-12-28T15:00:00Z",
  },
  {
    id: "k2",
    name: "Claude",
    hint: "mN2p",
    kind: "connection",
    client_host: "claude.example.test",
    created_at: "2026-12-21T15:00:00Z",
    last_used_at: null,
  },
];

function Agents({ isOwner }: { isOwner: boolean }) {
  const [settings, setSettings] = useState<AgentSettings>({
    outside_access: "summaries",
    outside_mode: "ask_first",
  });
  const [keys, setKeys] = useState(agentKeys);
  return (
    <OutsideAgents
      serverUrl="https://amicus.example.test/mcp"
      settings={settings}
      keys={keys}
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
