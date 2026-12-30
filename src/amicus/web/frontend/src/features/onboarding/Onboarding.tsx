import { type ReactNode, useEffect, useRef, useState } from "react";
import {
  Button,
  Card,
  Field,
  Icon,
  Notice,
  Pill,
  inputClass,
  rowClass,
  rowsClass,
  screenTitle,
  sectionLabel,
} from "../../kit";
import type { Actions } from "../actions";
import type { OnboardingStatus } from "../api";
import type { ModelKey, Plan, PlanActions } from "../chat/types";
import { PROVIDER_KIND_LABELS, type Provider, type ProviderKind } from "../domain";
import { Term } from "../glossary/Term";
import { PlanReview } from "../plans/PlanReview";
import { Assistant, People } from "../settings/Settings";

export type StepId = keyof OnboardingStatus;

/**
 * The steps in the order onboarding asks them: [id, title, short title]. The
 * family comes first so the plan review can tick who the plan covers, and the
 * key before the coverage because reading the SBC needs it.
 */
export const STEPS: [StepId, string, string][] = [
  ["people", "Add your family", "Family"],
  ["model_key", "Add your OpenRouter key", "Assistant"],
  ["plan", "Upload your plan coverage", "Coverage"],
  ["providers", "Add your care providers", "Providers"],
];

export const doneCount = (status: OnboardingStatus) => STEPS.filter(([id]) => status[id]).length;

/** Where setup resumes: the first step not done and not skipped, else the first not done. */
export function resumeAt(status: OnboardingStatus, skipped: StepId[]): StepId {
  const open = STEPS.map(([id]) => id).filter((id) => !status[id]);
  return open.find((id) => !skipped.includes(id)) ?? open[0] ?? "plan";
}

export interface OnboardingProps {
  status: OnboardingStatus;
  skipped: StepId[];
  onSkip: (step: StepId) => void;
  onClose: () => void;
  plans: Plan[];
  planActions: PlanActions;
  /** Reads an SBC in Chat; resolves false when no plan came of it. */
  onUploadSbc: (file: File) => Promise<boolean>;
  /** An SBC read already under way, started before a reload or a visit to another step. */
  sbcReading?: Promise<boolean>;
  people: string[];
  actions: Actions;
  providers: Provider[];
  onAddProvider: (provider: { name: string; kind: ProviderKind }) => Promise<void>;
  onRemoveProvider: (id: string) => Promise<void>;
  modelKey?: ModelKey;
  onSaveKey: (key: string) => Promise<void>;
  onRemoveKey: () => Promise<void>;
}

/**
 * Getting set up, one step at a time: the family, the OpenRouter key, the
 * plan's coverage from its SBC and care providers. Any step can be skipped and
 * picked up later; the Log asks until all four are done.
 */
export function Onboarding(props: OnboardingProps) {
  const { status, skipped, onSkip, onClose } = props;
  const [step, setStep] = useState<StepId>(() => resumeAt(status, skipped));
  const index = STEPS.findIndex(([id]) => id === step);
  const allDone = doneCount(status) === STEPS.length;
  const last = index === STEPS.length - 1;
  const next = () => (last ? onClose() : setStep(STEPS[index + 1][0]));

  return (
    <div className="mx-auto max-w-2xl space-y-6 px-4 pt-4 pb-10 md:px-8 md:pt-8">
      <header className="space-y-1">
        <div className="flex items-center justify-between gap-3">
          <h1 className={screenTitle}>Set up Amicus</h1>
          <Button variant="ghost" className="-mr-2.5 shrink-0 whitespace-nowrap" onClick={onClose}>
            {allDone ? "Done" : "Finish later"}
          </Button>
        </div>
        <p className="max-w-prose text-muted">
          Four steps, so Amicus knows your family, which model reads your documents, your coverage
          and where you get care. Skip any of them and come back later.
        </p>
      </header>

      <ol className="grid grid-cols-4 gap-1.5">
        {STEPS.map(([id, title, short], i) => (
          <li key={id}>
            <button
              type="button"
              aria-current={id === step ? "step" : undefined}
              aria-label={`Step ${i + 1}: ${title}${status[id] ? ", done" : ""}`}
              onClick={() => setStep(id)}
              className={`flex min-h-11 w-full flex-col items-start gap-1.5 text-left text-2xs font-semibold transition-colors duration-150 md:text-xs ${
                id === step ? "text-pine-strong" : "text-muted hover:text-ink"
              }`}
            >
              <span
                aria-hidden="true"
                className={`h-1 w-full rounded-full ${
                  id === step ? "bg-pine" : status[id] ? "bg-pine/40" : "bg-line"
                }`}
              />
              <span className="flex items-center gap-1">
                {status[id] ? (
                  <Icon name="check" className="size-3.5 text-pine-strong" />
                ) : (
                  <span aria-hidden="true">{i + 1}</span>
                )}
                {short}
              </span>
            </button>
          </li>
        ))}
      </ol>

      <section aria-labelledby="setup-step" className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id="setup-step" className={sectionLabel}>
            {index + 1}. {STEPS[index][1]}
          </h2>
          {status[step] ? (
            <Pill tone="pine" icon="check">
              Done
            </Pill>
          ) : (
            skipped.includes(step) && <Pill>Skipped</Pill>
          )}
        </div>
        {step === "people" && <PeopleStep {...props} />}
        {step === "plan" && <PlanStep {...props} onKeyStep={() => setStep("model_key")} />}
        {step === "providers" && <ProvidersStep {...props} />}
        {step === "model_key" && <KeyStep {...props} />}
      </section>

      {allDone && (
        <Card tone="pine" className="space-y-2">
          <p className="font-semibold">You're set up.</p>
          <p className="text-sm text-muted">
            Attach bills, receipts and EOBs in Chat as they arrive, and Amicus keeps the Log.
          </p>
          <Button variant="primary" onClick={onClose}>
            Go to the Log
          </Button>
        </Card>
      )}

      <footer className="flex flex-wrap items-center gap-2 border-t border-line pt-4">
        {index > 0 && (
          <Button variant="ghost" icon="left" onClick={() => setStep(STEPS[index - 1][0])}>
            Back
          </Button>
        )}
        <span className="flex-1" />
        {!status[step] && (
          <Button
            variant="ghost"
            onClick={() => {
              onSkip(step);
              next();
            }}
          >
            Skip for now
          </Button>
        )}
        <Button variant={status[step] ? "primary" : "secondary"} onClick={next}>
          {last ? "Finish" : "Next"}
        </Button>
      </footer>
    </div>
  );
}

function Lead({ children }: { children: ReactNode }) {
  return <p className="max-w-prose">{children}</p>;
}

function PlanStep({
  plans,
  planActions,
  onUploadSbc,
  sbcReading,
  people,
  modelKey,
  onKeyStep,
}: OnboardingProps & { onKeyStep: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const reading = useRef<Promise<boolean>>(undefined);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const keyMissing = !!modelKey && modelKey.model !== "stub" && !modelKey.hint;
  // Reading an SBC takes up to a minute, so "Reading…" follows the read, not this component.
  const follow = async (read: Promise<boolean>) => {
    if (reading.current === read) return;
    reading.current = read;
    setBusy(true);
    setError("");
    try {
      if (!(await read))
        setError(
          "Amicus couldn't find a plan in that file. Upload the Summary of Benefits and Coverage itself.",
        );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      if (reading.current === read) setBusy(false);
    }
  };
  // biome-ignore lint/correctness/useExhaustiveDependencies: follow only reads refs and setters.
  useEffect(() => {
    if (sbcReading) follow(sbcReading);
  }, [sbcReading]);
  const upload = (file: File) => follow(onUploadSbc(file));
  return (
    <div className="space-y-4">
      <Lead>
        Start with your plan's Summary of Benefits and Coverage (SBC), the few standard pages every
        plan gives you. Amicus reads your <Term id="deductible">deductible</Term>,{" "}
        <Term id="copayment">copayments</Term>, <Term id="coinsurance">coinsurance</Term> and{" "}
        <Term id="out_of_pocket_limit">out-of-pocket limit</Term> from it, and you check each value
        before it counts.
      </Lead>
      <p className="max-w-prose text-sm text-muted">
        Find it on your insurer's website or ask your employer's benefits team. Look for "Summary of
        Benefits and Coverage" on the first page.
      </p>
      {keyMissing && (
        <Notice tone="honey">
          Reading a document uses your own OpenRouter key.{" "}
          <button type="button" className="font-semibold underline" onClick={onKeyStep}>
            Add your key first
          </button>
          .
        </Notice>
      )}
      <input
        ref={input}
        type="file"
        accept="application/pdf,image/*"
        className="sr-only"
        tabIndex={-1}
        aria-hidden="true"
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) upload(file);
        }}
      />
      <Button
        variant={plans.length ? "secondary" : "primary"}
        icon="document"
        disabled={busy || keyMissing}
        onClick={() => input.current?.click()}
      >
        {busy ? "Reading your SBC…" : plans.length ? "Upload another SBC" : "Upload your SBC"}
      </Button>
      {error && <Notice>{error}</Notice>}
      {plans.map((p) =>
        p.status === "proposed" ? (
          <PlanReview key={p.id} plan={p} people={people} actions={planActions} />
        ) : (
          <Card key={p.id} className="flex flex-wrap items-center gap-3">
            <span className="min-w-0 flex-1">
              <span className="block font-semibold">
                {p.payer} {p.name}
              </span>
              <span className="block text-sm text-muted">
                Covers {p.covered_members.join(", ") || "no one yet"}
              </span>
            </span>
            <Pill tone="pine" icon="check">
              Confirmed
            </Pill>
          </Card>
        ),
      )}
      <p className="flex flex-wrap items-center gap-2 text-sm text-muted">
        Other benefits documents, such as an Evidence of Coverage or a benefits booklet
        <Pill dashed>Coming soon</Pill>
      </p>
    </div>
  );
}

function PeopleStep({ people, actions }: OnboardingProps) {
  return (
    <div className="space-y-4">
      <Lead>
        Add everyone whose care you track: you, a spouse or partner, children. They're names on the
        Log, not logins; to let someone else sign in, invite them in Settings.
      </Lead>
      {people.includes("Me") && (
        <p className="text-sm text-muted">Rename “Me” to your own name, so the Log reads well.</p>
      )}
      <People people={people} actions={actions} />
    </div>
  );
}

function ProvidersStep({ providers, onAddProvider, onRemoveProvider }: OnboardingProps) {
  const [name, setName] = useState("");
  const [kind, setKind] = useState<ProviderKind>("professional");
  const [error, setError] = useState("");
  const run = async (write: () => Promise<void>, done = () => {}) => {
    setError("");
    try {
      await write();
      done();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
  };
  const taken = providers.some((p) => p.name.toLowerCase() === name.trim().toLowerCase());
  return (
    <div className="space-y-4">
      <Lead>
        The doctors, clinics, labs and pharmacies your family uses. Each{" "}
        <Term id="provider">provider</Term> is one record that every claim from it points to. Add
        the ones you see often; Amicus adds others as bills and EOBs arrive.
      </Lead>
      {providers.length > 0 && (
        <ul className={rowsClass}>
          {providers.map((p) => (
            <li key={p.id} className={rowClass}>
              <span className="min-w-0 flex-1 truncate">{p.name}</span>
              <Pill>{PROVIDER_KIND_LABELS[p.kind]}</Pill>
              {p.claimCount === 0 && (
                <Button variant="danger" onClick={() => run(() => onRemoveProvider(p.id))}>
                  Remove
                </Button>
              )}
            </li>
          ))}
        </ul>
      )}
      <div className="grid gap-3 sm:grid-cols-[1fr_auto_auto] sm:items-end">
        <Field label="Provider name">
          {(control) => (
            <input
              {...control}
              className={inputClass}
              placeholder="Such as Willowbrook Family Medicine"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
          )}
        </Field>
        <Field label="Kind">
          {(control) => (
            <select
              {...control}
              className={inputClass}
              value={kind}
              onChange={(e) => setKind(e.target.value as ProviderKind)}
            >
              {Object.entries(PROVIDER_KIND_LABELS).map(([k, label]) => (
                <option key={k} value={k}>
                  {label}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Button
          className="min-h-11"
          disabled={!name.trim() || taken}
          onClick={() =>
            run(
              () => onAddProvider({ name: name.trim(), kind }),
              () => setName(""),
            )
          }
        >
          Add provider
        </Button>
      </div>
      {error && <Notice>{error}</Notice>}
    </div>
  );
}

function KeyStep({ modelKey, onSaveKey, onRemoveKey }: OnboardingProps) {
  return (
    <div className="space-y-4">
      <Lead>
        Amicus reads your documents and answers in Chat with a model you pay for through OpenRouter,
        on your own key. Requests go only to zero-data-retention endpoints, and the key is stored
        encrypted and shown only by its last four characters.
      </Lead>
      {modelKey?.model === "stub" && (
        <Notice tone="sky">
          This development build uses the stub model, so it needs no key. Skip this step.
        </Notice>
      )}
      <Assistant modelKey={modelKey} onSaveKey={onSaveKey} onRemoveKey={onRemoveKey} />
    </div>
  );
}

/** On the Log until setup is done: how far it got and the way back in. */
export function SetupPrompt({
  status,
  onOpen,
}: {
  status: OnboardingStatus;
  onOpen: () => void;
}) {
  const done = doneCount(status);
  if (done === STEPS.length) return null;
  const open = STEPS.filter(([id]) => !status[id]).map(([, , short]) => short.toLowerCase());
  return (
    <Card tone="pine" className="flex h-full items-center gap-3 py-2.5 pr-2.5">
      <span className="min-w-0 flex-1">
        <span className="block font-semibold">Finish setting up Amicus</span>
        <span className="block text-sm text-muted">
          {done} of {STEPS.length} done. Still to do: {open.join(", ")}.
        </span>
      </span>
      <Button variant="primary" className="shrink-0" onClick={onOpen}>
        {done === 0 ? "Start" : "Continue"}
      </Button>
    </Card>
  );
}
