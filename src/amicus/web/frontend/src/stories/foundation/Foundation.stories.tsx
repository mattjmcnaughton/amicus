import type { Meta, StoryObj } from "@storybook/react-vite";
import { type ReactNode, useState } from "react";
import { CLAIM_LABELS, REIMBURSEMENT_LABELS } from "../../features/domain";
import {
  Avatar,
  Button,
  Card,
  Empty,
  Field,
  Icon,
  IconButton,
  Kit,
  Logo,
  Notice,
  Pill,
  Segmented,
  Sheet,
  Skeleton,
  type Tone,
  iconNames,
  inputClass,
  screenTitle,
  sectionLabel,
} from "../../kit";

// The foundation from docs/product/design.md: tokens, type and the kit, in both
// themes and at phone width. Screens move onto it in later steps. Synthetic data only.

interface Args {
  theme?: "light" | "dark";
}

const meta = {
  title: "Foundation",
  decorators: [
    (Story, { args }) => (
      <Kit theme={args.theme} className="min-h-screen p-4 md:p-8">
        <div className="mx-auto max-w-3xl space-y-8">
          <Story />
        </div>
      </Kit>
    ),
  ],
} satisfies Meta<Args>;
export default meta;
type Story = StoryObj<Args>;

const dark = { args: { theme: "dark" } } as const;
const phone = { globals: { viewport: { value: "phone", isRotated: false } } };

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="space-y-3">
      <h2 className={sectionLabel}>{title}</h2>
      {children}
    </section>
  );
}

const COLOURS: [string, string, string][] = [
  ["ground", "bg-ground", "The page; insets inside a card"],
  ["ground-deep", "bg-ground-deep", "Tracks, the secondary button"],
  ["card", "bg-card", "Cards, sheets, inputs"],
  ["ink", "bg-ink", "Text"],
  ["muted", "bg-muted", "Secondary text"],
  ["faint", "bg-faint", "Placeholders, not known yet"],
  ["line", "bg-line", "Dividers"],
  ["edge", "bg-edge", "The edge of anything typed into"],
  ["pine", "bg-pine", "Berry. Act; settled in your favour"],
  ["pine-soft", "bg-pine-soft", "Berry tint"],
  ["peach", "bg-peach", "Detail: the mark, a second person. Never text"],
  ["peach-soft", "bg-peach-soft", "Peach tint"],
  ["honey", "bg-honey", "Waiting on someone else; due soon"],
  ["honey-soft", "bg-honey-soft", "Honey tint"],
  ["danger", "bg-danger", "Money at risk; failed; delete"],
  ["danger-soft", "bg-danger-soft", "Danger tint"],
  ["sky", "bg-sky", "Teal. For your information"],
  ["sky-soft", "bg-sky-soft", "Teal tint"],
  ["plum", "bg-plum", "Blue. The assistant; proposed, not confirmed"],
  ["plum-soft", "bg-plum-soft", "Blue tint"],
  ["stone-soft", "bg-stone-soft", "Does not apply"],
];

export const Colours: Story = {
  render: () => (
    <Section title="Colour">
      <ul className="grid grid-cols-2 gap-3 md:grid-cols-3">
        {COLOURS.map(([name, fill, role]) => (
          <li key={name} className="flex items-center gap-3">
            <span className={`size-10 shrink-0 rounded-2xl shadow-soft ${fill}`} />
            <span className="min-w-0">
              <span className="block text-sm font-semibold">{name}</span>
              <span className="block text-xs text-muted">{role}</span>
            </span>
          </li>
        ))}
      </ul>
    </Section>
  ),
};
export const ColoursDark: Story = { ...Colours, ...dark };

export const Type: Story = {
  render: () => (
    <Section title="Type">
      <div className="space-y-3">
        <p className={screenTitle}>Log (screen title, 28 / 32)</p>
        <p className="text-xl font-semibold">Willowbrook Dermatology (name, 22 / 28)</p>
        <p className={sectionLabel}>Needs you (section label, 17 / 22)</p>
        <p className="text-base">Anything typed into (16 / 24)</p>
        <p className="text-sm">Body: rows, buttons, sentences (15 / 22)</p>
        <p className="text-xs text-muted">Secondary lines and hints (13 / 18)</p>
        <p className="text-2xs text-muted">The floor: pill and tab labels (12 / 16)</p>
        <p className="text-xl font-semibold">$1,484.50 · $713.30 · $96.00 (tabular figures)</p>
      </div>
    </Section>
  ),
};

function ControlsDemo() {
  const [filter, setFilter] = useState("all");
  const [network, setNetwork] = useState("in");
  return (
    <>
      <Section title="Buttons">
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="primary" icon="plus">
            Add expense
          </Button>
          <Button>Add from a document</Button>
          <Button variant="ghost" icon="edit">
            Edit
          </Button>
          <Button variant="danger">Delete</Button>
          <Button variant="primary" disabled>
            Saving…
          </Button>
          <IconButton icon="attach" label="Attach a file" />
          <IconButton icon="history" label="Conversations" />
          <IconButton icon="close" label="Close" />
        </div>
      </Section>
      <Section title="Choices">
        <div className="max-w-md">
          <Segmented
            legend="Show"
            hideLegend
            value={filter}
            onChange={setFilter}
            options={[
              ["all", "All"],
              ["needs-you", "Needs you"],
              ["waiting", "Waiting"],
              ["settled", "Settled"],
            ]}
          />
        </div>
        <div className="max-w-xs">
          <Segmented
            legend="Network"
            value={network}
            onChange={setNetwork}
            options={[
              ["in", "In-network"],
              ["out", "Out-of-network"],
            ]}
          />
        </div>
      </Section>
      <Section title="Fields">
        <div className="grid gap-4 md:grid-cols-2">
          <Field label="Provider">
            {(control) => (
              <input {...control} className={inputClass} defaultValue="Willowbrook Dermatology" />
            )}
          </Field>
          <Field label="Billed amount" hint="What the provider charged, before the plan paid.">
            {(control) => (
              <input {...control} className={inputClass} inputMode="decimal" placeholder="0.00" />
            )}
          </Field>
          <Field label="Patient">
            {(control) => (
              <select {...control} className={inputClass} defaultValue="Robin">
                <option>Jordan</option>
                <option>Casey</option>
                <option>Robin</option>
              </select>
            )}
          </Field>
          <Field label="Amount paid" error="Amount paid can't be more than the billed amount.">
            {(control) => <input {...control} className={inputClass} defaultValue="420.00" />}
          </Field>
        </div>
      </Section>
    </>
  );
}

export const Controls: Story = { render: () => <ControlsDemo /> };
export const ControlsDark: Story = { ...Controls, ...dark };
export const ControlsPhone: Story = { ...Controls, ...phone };

// How today's chip tones map onto the kit's, each with one meaning.
const TONES: Record<string, Tone> = {
  ok: "pine",
  wait: "honey",
  miss: "danger",
  info: "sky",
  grey: "stone",
};

export const Status: Story = {
  render: () => (
    <>
      <Section title="Claim">
        <div className="flex flex-wrap gap-2">
          {Object.values(CLAIM_LABELS).map(([label, tone]) => (
            <Pill key={label} tone={TONES[tone]}>
              {label}
            </Pill>
          ))}
        </div>
      </Section>
      <Section title="Reimbursement">
        <div className="flex flex-wrap gap-2">
          {Object.values(REIMBURSEMENT_LABELS).map(([label, tone]) => (
            <Pill key={label} tone={TONES[tone]}>
              {label}
            </Pill>
          ))}
        </div>
      </Section>
      <Section title="Proposed and not known yet">
        <div className="flex flex-wrap gap-2">
          <Pill tone="plum" dashed icon="spark">
            Proposed
          </Pill>
          <Pill dashed>Not known yet</Pill>
          <Pill tone="danger" icon="alert">
            Balance due $96.00
          </Pill>
          <Pill tone="honey" icon="clock">
            Wait for EOB
          </Pill>
        </div>
      </Section>
      <Section title="Notices">
        <div className="space-y-2">
          <Notice tone="pine">Saved to the Log.</Notice>
          <Notice tone="sky">An HSA distribution can be taken now or later.</Notice>
          <Notice tone="honey">
            Submit the claim by Apr 19, 2027, the plan's claim filing limit.
          </Notice>
          <Notice>That didn't reach Amicus. What you typed is still here.</Notice>
        </div>
      </Section>
    </>
  ),
};
export const StatusDark: Story = { ...Status, ...dark };

export const States: Story = {
  render: () => (
    <>
      <Section title="Empty">
        <Empty
          icon="document"
          title="No expenses yet"
          action={
            <Button variant="primary" icon="attach">
              Attach a document
            </Button>
          }
        >
          Attach a bill, receipt or EOB in Chat and Amicus proposes the expense. Nothing is saved
          until you confirm.
        </Empty>
      </Section>
      <Section title="Loading">
        <Card>
          <Skeleton />
        </Card>
      </Section>
      <Section title="Cards">
        <div className="grid gap-3 md:grid-cols-2">
          <Card className="space-y-1">
            <p className="text-xs text-muted">Ready to reimburse</p>
            <p className="text-xl font-semibold">$713.30</p>
            <p className="text-xs text-muted">Paid, eligible and documented</p>
          </Card>
          <Card tone="plum" className="space-y-3">
            <p className="flex items-center gap-1.5 text-sm font-semibold text-plum">
              <Icon name="spark" /> Proposed change
            </p>
            <p className="text-sm">
              Harborline Counseling, Sep 03: the plan paid $90.00 of the $150.00 allowed amount.
            </p>
            <div className="flex gap-2">
              <Button variant="primary">Confirm</Button>
              <Button variant="ghost">Why?</Button>
            </div>
          </Card>
          <Card tone="stone">
            <p className="text-sm text-muted">No claim: self-pay care is not sent to the plan.</p>
          </Card>
        </div>
      </Section>
    </>
  ),
};
export const StatesDark: Story = { ...States, ...dark };

function SheetDemo() {
  const [open, setOpen] = useState(true);
  return (
    <>
      <Button onClick={() => setOpen(true)}>Record reimbursement</Button>
      {open && (
        <Sheet
          title="Record reimbursement"
          onClose={() => setOpen(false)}
          footer={
            <>
              <Button onClick={() => setOpen(false)}>Cancel</Button>
              <Button variant="primary" onClick={() => setOpen(false)}>
                Save
              </Button>
            </>
          }
        >
          <p className="text-sm text-muted">Fernwood Physical Therapy, Oct 30, Jordan</p>
          <Field label="Source">
            {(control) => (
              <select {...control} className={inputClass}>
                <option>HSA distribution</option>
                <option>FSA reimbursement</option>
                <option>Insurance reimbursement</option>
              </select>
            )}
          </Field>
          <Field label="Amount" hint="$115.00 is still reimbursable.">
            {(control) => <input {...control} className={inputClass} defaultValue="115.00" />}
          </Field>
        </Sheet>
      )}
    </>
  );
}

export const SheetOpen: Story = { render: () => <SheetDemo /> };
export const SheetOpenPhone: Story = { ...SheetOpen, ...phone };
export const SheetOpenDark: Story = { ...SheetOpen, ...dark };

export const Identity: Story = {
  render: () => (
    <>
      <Section title="Logo">
        <div className="flex flex-wrap items-center gap-8">
          <Logo />
          <Logo wordmark={false} />
        </div>
      </Section>
      <Section title="People">
        <ul className="flex flex-wrap items-center gap-x-6 gap-y-2">
          {["Jordan", "Casey", "Robin", "Avery"].map((name, i) => (
            <li key={name} className="flex items-center gap-2 text-sm">
              <Avatar name={name} index={i} />
              {name}
            </li>
          ))}
        </ul>
      </Section>
      <Section title="Icons">
        <ul className="grid grid-cols-4 gap-3 md:grid-cols-8">
          {iconNames.map((name) => (
            <li key={name} className="flex flex-col items-center gap-1 text-2xs text-muted">
              <Icon name={name} className="size-5 text-ink" />
              {name}
            </li>
          ))}
        </ul>
      </Section>
    </>
  ),
};
export const IdentityDark: Story = { ...Identity, ...dark };
