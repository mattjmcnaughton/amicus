import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { localActions } from "../../features/actions";
import { Log } from "../../features/log/Log";
import { KitRoot } from "../../features/log/parts";
import { Kit } from "../../kit";
import { mriPrep, upcomingVisit } from "../mocks/visitPrep";

// Synthetic data only: the visit, provider, plan and amounts are invented.

interface Args {
  state?: "loading" | "failed";
  theme?: "light" | "dark";
}

/** An upcoming visit opened in the Log, with its prep under the Upcoming notice. */
function Opened({ state }: Args) {
  const [store] = useState(() => ({
    visits: [structuredClone(upcomingVisit)],
    providers: [],
    prep: mriPrep,
  }));
  const actions = localActions(() => {}, undefined, undefined, store);
  if (state === "loading") actions.getVisitPrep = () => new Promise(() => {});
  if (state === "failed") actions.getVisitPrep = () => Promise.reject(new Error("offline"));
  return (
    <KitRoot>
      <Log expenses={[]} people={["Casey"]} actions={actions} visitId={upcomingVisit.id} />
    </KitRoot>
  );
}

const meta = {
  title: "Screens/Visit prep",
  component: Opened,
  decorators: [
    (Story, { args }) => (
      <Kit theme={args.theme} className="min-h-screen">
        <Story />
      </Kit>
    ),
  ],
  parameters: { bare: true },
} satisfies Meta<typeof Opened>;
export default meta;
type Story = StoryObj<typeof meta>;

export const Default: Story = { args: {} };
export const Dark: Story = { args: { theme: "dark" } };
export const Loading: Story = { args: { state: "loading" } };
export const Failed: Story = { args: { state: "failed" } };
