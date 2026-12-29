import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localActions } from "../../features/actions";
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
