import type { Meta, StoryObj } from "@storybook/react-vite";
import { Landing } from "../../features/landing/Landing";

const meta = {
  title: "Screens/Landing",
  component: Landing,
  parameters: { layout: "fullscreen" },
} satisfies Meta<typeof Landing>;
export default meta;
type Story = StoryObj<typeof meta>;

/** What a signed-out visitor sees at the root. Every example on it is invented. */
export const SignedOut: Story = {};
/** Auth0 signed someone in whose email is not on the allowlist. */
export const Refused: Story = { args: { refused: true } };
/** The same page at phone width. */
export const Phone: Story = { globals: { viewport: { value: "phone" } } };
