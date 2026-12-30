import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { localActions } from "../../features/actions";
import type { Provider } from "../../features/domain";
import { KitRoot } from "../../features/log/parts";
import { Providers } from "../../features/providers/Providers";
import { Kit } from "../../kit";
import { providers } from "../mocks/fixtures";

// Synthetic data only: every provider and NPI here is invented.

interface Args {
  providers: Provider[];
  state?: "loading" | "failed";
  theme?: "light" | "dark";
}

/** Providers with in-memory writes. Deleting one that claims name is refused, as on the server. */
function Stateful({ providers: p0, state }: Args) {
  const [store] = useState(() => ({ visits: [], providers: structuredClone(p0) }));
  const actions = localActions(() => {}, undefined, undefined, store);
  if (state === "loading") actions.listProviders = () => new Promise(() => {});
  if (state === "failed") actions.listProviders = () => Promise.reject(new Error("offline"));
  return (
    <KitRoot>
      <Providers actions={actions} onBack={() => {}} />
    </KitRoot>
  );
}

const meta = {
  title: "Screens/Providers",
  component: Stateful,
  decorators: [
    (Story, { args }) => (
      <Kit theme={args.theme} className="min-h-screen">
        <Story />
      </Kit>
    ),
  ],
  args: { providers },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

const phone = { globals: { viewport: { value: "phone", isRotated: false } } };

export const List: Story = {};
export const ListPhone: Story = { ...phone };
export const ListDark: Story = { args: { theme: "dark" } };
export const Loading: Story = { args: { state: "loading" } };
export const Failed: Story = { args: { state: "failed" } };
export const Empty: Story = { args: { providers: [] } };
