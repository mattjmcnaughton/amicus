import type { Meta, StoryObj } from "@storybook/react-vite";
import { Consent, ConnectRefused } from "../../features/connect/Connect";
import { entitySummaries as household, oauthRequest as request } from "../mocks/fixtures";

const meta = {
  title: "Screens/Connect an app",
  component: Consent,
  parameters: { layout: "fullscreen" },
  args: { request, entities: household, onAnswer: async () => {} },
} satisfies Meta<typeof Consent>;
export default meta;
type Story = StoryObj<typeof meta>;

/** A hosted app asks to connect; the person picks the Entity it may reach. */
export const HostedApp: Story = {};
/** An app on a computer, such as Claude Code, gets a warning. */
export const AppOnAComputer: Story = {
  args: {
    request: {
      ...request,
      client_name: "Claude Code",
      redirect_host: "localhost:53111",
      loopback: true,
    },
    entities: household.slice(0, 1),
  },
};
/** Amicus refused the request before asking anyone. */
export const Refused: StoryObj = {
  parameters: { layout: "fullscreen" },
  render: () => <ConnectRefused code="redirect_not_listed" />,
};
