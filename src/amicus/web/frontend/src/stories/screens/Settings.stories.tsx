import type { Meta, StoryObj } from "@storybook/react-vite";
import { Settings } from "../../features/settings/Settings";
import { Frame } from "../../ui";
import { entities, members, people } from "../mocks/fixtures";

const meta = {
  title: "Screens/Settings",
  component: Settings,
  decorators: [
    (Story) => (
      <Frame>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: { entity: entities[0], members, people },
} satisfies Meta<typeof Settings>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = {};
export const ComingSoonHighlighted: Story = {
  decorators: [
    (Story) => (
      <Frame highlightSoon>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
};
