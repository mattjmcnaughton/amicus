import type { Meta, StoryObj } from "@storybook/react-vite";
import { Activity } from "../../features/activity/Activity";
import { Kit } from "../../kit";
import { activity } from "../mocks/fixtures";

const meta = {
  title: "Screens/Settings/Activity",
  component: Activity,
  decorators: [
    (Story) => (
      <Kit className="min-h-dvh p-5 md:max-w-2xl">
        <Story />
      </Kit>
    ),
  ],
  args: { entries: activity, me: "jordan@example.test", hasMore: true, onMore: () => {} },
} satisfies Meta<typeof Activity>;
export default meta;
type Story = StoryObj<typeof meta>;

/** The latest requests; a request's entries fold under one row. */
export const Recent: Story = {};
export const Loading: Story = { args: { entries: undefined } };
export const NothingYet: Story = { args: { entries: [] } };
