import type { Meta, StoryObj } from "@storybook/react-vite";
import { Shell } from "../../features/Shell";
import {
  conversations,
  coverage,
  entities,
  members,
  people,
  plans,
  visits,
} from "../mocks/fixtures";

// The whole MVP, clickable: confirm the EOB in Chat, then open Log to see the visit update.
const meta = {
  title: "App/Amicus MVP",
  component: Shell,
  args: { entities, visits, people, members, conversations, plans, coverage },
} satisfies Meta<typeof Shell>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Chat: Story = {};
export const Log: Story = { args: { screen: "log" } };
export const Settings: Story = { args: { screen: "settings" } };
/** Every feature the MVP won't build is outlined. */
export const ComingSoonHighlighted: Story = { args: { highlightSoon: true } };
