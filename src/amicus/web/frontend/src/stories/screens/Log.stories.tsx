import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ComponentProps, useState } from "react";
import { localActions } from "../../features/actions";
import type { Provider, Visit } from "../../features/domain";
import { Log } from "../../features/log/Log";
import { Kit } from "../../kit";
import { coverage, expenses, people, providers, visits } from "../mocks/fixtures";

// Synthetic data only: every person, provider, claim number and amount is invented.

type Args = Omit<ComponentProps<typeof Log>, "actions"> & {
  visits?: Visit[];
  providers?: Provider[];
  /** Holds the visits loading, or fails to load them. */
  ledger?: "loading" | "failed";
  theme?: "light" | "dark";
};

/** The Log with in-memory writes: link, record a payment, edit, reimburse and delete all work. */
function Stateful({
  visits: v0 = visits,
  providers: p0 = providers,
  ledger,
  theme,
  ...args
}: Args) {
  const [rows, setRows] = useState(args.expenses);
  const [store] = useState(() => ({ visits: structuredClone(v0), providers: structuredClone(p0) }));
  const actions = localActions(setRows, undefined, undefined, store, rows);
  if (ledger === "loading") actions.listVisits = () => new Promise(() => {});
  if (ledger === "failed") actions.listVisits = () => Promise.reject(new Error("offline"));
  return <Log {...args} expenses={rows} actions={actions} />;
}

const meta = {
  title: "Screens/Log",
  component: Stateful,
  decorators: [
    (Story, { args }) => (
      <Kit theme={args.theme} className="min-h-screen">
        <Story />
      </Kit>
    ),
  ],
  args: { expenses, people, coverage, exportUrl: "#" },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

const phone = { globals: { viewport: { value: "phone", isRotated: false } } };

/** Every visit, newest first, with the claim that needs a visit above them. */
export const AllVisits: Story = {};
export const AllVisitsPhone: Story = { ...phone };
export const AllVisitsDark: Story = { args: { theme: "dark" } };
export const NeedsYou: Story = { args: { filter: "needs_you" } };
export const Waiting: Story = { args: { filter: "waiting" } };
export const Settled: Story = { args: { filter: "settled" } };
/** Opened as from a citation in Chat (/?visit=…): urgent care with its lab claim. */
export const VisitOpened: Story = { args: { visitId: "visit-urgent" } };
export const VisitOpenedPhone: Story = { ...phone, args: { visitId: "visit-urgent" } };
/** A visit with a claim that may belong to it, and one-tap Link. */
export const VisitWithClaimToLink: Story = { args: { visitId: "visit-dental" } };
/** A visit with no claim yet: No EOB yet, and the actions to settle it. */
export const NoEobYet: Story = { args: { visitId: "visit-allergy" } };
/** A claim's service lines, a payment without proof, and a partly received reimbursement. */
export const ClaimDetail: Story = { args: { visitId: "visit-pt", claimId: "v03" } };
/** The unlinked anesthesia claim, opened (/?claim=…): it needs a visit. */
export const VisitWithCodes: Story = { args: { visitId: "visit-primary" } };
export const ClaimCodes: Story = { args: { visitId: "visit-primary", claimId: "v08" } };
export const ClaimCodesPhone: Story = {
  ...phone,
  args: { visitId: "visit-primary", claimId: "v08" },
};

export const ClaimNeedsAVisit: Story = { args: { claimId: "v11" } };
export const Providers: Story = { args: { view: "providers" } };
export const Loading: Story = { args: { ledger: "loading" } };
export const Failed: Story = { args: { ledger: "failed" } };
export const Empty: Story = { args: { expenses: [], visits: [], coverage: [] } };
export const EmptyPhone: Story = { ...phone, args: { expenses: [], visits: [], coverage: [] } };
