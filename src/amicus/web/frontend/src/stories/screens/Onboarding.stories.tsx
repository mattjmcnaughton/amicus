import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { localActions } from "../../features/actions";
import type { Provider } from "../../features/domain";
import type { Plan, PlanActions } from "../../features/chat/types";
import { Onboarding, SetupPrompt, type StepId } from "../../features/onboarding/Onboarding";
import { Kit } from "../../kit";
import { plans as fixturePlans } from "../mocks/fixtures";

const proposed: Plan = { ...fixturePlans[0], id: "plan-new", status: "proposed" };
const willowbrook: Provider = {
  id: "prov-1",
  name: "Willowbrook Family Medicine",
  kind: "facility",
  npi: "",
  note: "",
  claimCount: 0,
};

interface Start {
  people: string[];
  plans: Plan[];
  providers: Provider[];
  hint: string | null;
  skipped?: StepId[];
}

/** Setup with in-memory writes: uploading "reads" the invented Example Mutual SBC. */
function Stateful(start: Start) {
  const [people, setPeople] = useState(start.people);
  const [plans, setPlans] = useState(start.plans);
  const [providers, setProviders] = useState(start.providers);
  const [hint, setHint] = useState(start.hint);
  const [skipped, setSkipped] = useState<StepId[]>(start.skipped ?? []);
  const planActions: PlanActions = {
    edit: async () => {},
    confirm: async (id) =>
      setPlans((ps) => ps.map((p) => (p.id === id ? { ...p, status: "confirmed" } : p))),
    discard: async (id) => setPlans((ps) => ps.filter((p) => p.id !== id)),
  };
  return (
    <Kit theme="light" className="min-h-dvh">
      <Onboarding
        status={{
          plan: plans.some((p) => p.status === "confirmed"),
          people: people.join() !== "Me",
          providers: providers.length > 0,
          model_key: !!hint,
        }}
        skipped={skipped}
        onSkip={(s) => setSkipped([...skipped, s])}
        onClose={() => {}}
        plans={plans}
        planActions={planActions}
        onUploadSbc={async () => {
          await new Promise((r) => setTimeout(r, 900));
          setPlans((ps) => [...ps, proposed]);
          return true;
        }}
        people={people}
        actions={localActions(
          () => {},
          () => {},
          setPeople,
        )}
        providers={providers}
        onAddProvider={async (p) =>
          setProviders((ps) => [
            ...ps,
            { ...p, id: `prov-${ps.length + 2}`, npi: "", note: "", claimCount: 0 },
          ])
        }
        onRemoveProvider={async (id) => setProviders((ps) => ps.filter((p) => p.id !== id))}
        modelKey={{ hint, model: "openai/gpt-6-luna", provider: "OpenRouter" }}
        onSaveKey={async (key) => setHint(key.slice(-4))}
        onRemoveKey={async () => setHint(null)}
      />
    </Kit>
  );
}

const meta = {
  title: "Screens/Onboarding",
  component: Stateful,
  args: { people: ["Me"], plans: [], providers: [], hint: null },
} satisfies Meta<typeof Stateful>;
export default meta;
type Story = StoryObj<typeof meta>;

const family = ["Jordan", "Casey", "Robin"];

/** A new Entity: nothing done, starting with the family. */
export const FreshStart: Story = {};
/** No key yet, so coverage asks for it before reading the SBC. */
export const CoverageNeedsKey: Story = { args: { people: family } };
/** The key is saved, so the SBC can be uploaded and its plan reviewed here. */
export const UploadCoverage: Story = { args: { people: family, hint: "a1f9" } };
/** Coverage skipped earlier, so setup resumes at providers. */
export const ResumeAfterSkip: Story = {
  args: { people: family, hint: "a1f9", skipped: ["plan"] },
};
export const AllDone: Story = {
  args: {
    people: family,
    plans: [{ ...fixturePlans[0], status: "confirmed" }],
    providers: [willowbrook],
    hint: "a1f9",
  },
};
export const OnAPhone: Story = {
  ...UploadCoverage,
  globals: { viewport: { value: "phone", isRotated: false } },
};

/** The Log's prompt while setup is unfinished; it disappears once all four are done. */
export const LogPrompt: StoryObj = {
  render: () => (
    <Kit theme="light" className="p-4">
      <SetupPrompt
        status={{ people: true, plan: true, providers: false, model_key: false }}
        onOpen={() => {}}
      />
    </Kit>
  ),
};
