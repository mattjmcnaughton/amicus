import type { Meta, StoryObj } from "@storybook/react-vite";
import { Shell } from "../../features/Shell";
import {
  conversations,
  coverage,
  entities,
  members,
  people,
  plans,
  expenses,
} from "../mocks/fixtures";
import { householdSpending } from "../mocks/spending";

// The whole MVP, clickable: confirm the EOB in Chat, then open Log to see the expense update.
const meta = {
  title: "App/Amicus MVP",
  component: Shell,
  args: {
    entities,
    expenses,
    people,
    members,
    conversations,
    plans,
    coverage,
    spending: householdSpending,
  },
} satisfies Meta<typeof Shell>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Log: Story = {};
export const Chat: Story = { args: { screen: "chat" } };
export const Settings: Story = { args: { screen: "settings" } };
export const Spending: Story = { args: { screen: "spending" } };
