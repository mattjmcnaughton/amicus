import { type ReactNode, useLayoutEffect, useRef, useState } from "react";
import { Button, Notice } from "../../kit";
import { money } from "../domain";

export const today = () => new Date().toISOString().slice(0, 10);

/** Runs a write and keeps the server's (fixed, data-free) error message to show. */
export function useSubmit() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (write: () => Promise<unknown>, done?: () => void) => {
    setBusy(true);
    setError("");
    try {
      await write();
      done?.();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };
  return { error, busy, run, clear: () => setError("") };
}

/** The failure of a write, in one sentence. */
export function Failed({ error }: { error: string }) {
  return error ? <Notice>{error}</Notice> : null;
}

/**
 * The kit's root for a screen that may still sit outside the app's own `.kit`:
 * it adds one only when no ancestor has it, so the app's theme choice holds.
 */
export function KitRoot({ children }: { children: ReactNode }) {
  const ref = useRef<HTMLDivElement>(null);
  const [nested, setNested] = useState(false);
  useLayoutEffect(() => {
    setNested(!!ref.current?.parentElement?.closest(".kit"));
  }, []);
  return (
    <div ref={ref} className={`${nested ? "" : "kit"} px-4 py-4 md:px-8 md:py-6`}>
      <div className="mx-auto max-w-3xl space-y-5">{children}</div>
    </div>
  );
}

/** A claim number to read out to the plan or provider, with Copy. */
export function ClaimNumber({ value }: { value: string | undefined }) {
  const [copied, setCopied] = useState(false);
  if (!value) return <span className="text-xs text-faint">No claim number yet</span>;
  return (
    <span className="inline-flex flex-wrap items-center gap-1 text-xs text-muted">
      Claim number <code className="font-semibold text-ink">{value}</code>
      <Button
        variant="ghost"
        className="!min-h-7 !px-1.5 text-xs"
        aria-label={`Copy claim number ${value}`}
        onClick={async (event) => {
          event.stopPropagation();
          await navigator.clipboard?.writeText(value).catch(() => {});
          setCopied(true);
        }}
      >
        {copied ? "Copied" : "Copy"}
      </Button>
    </span>
  );
}

/** An amount, or "Not known yet" in the faint tone; never "$0.00" for a missing figure. */
export function Amount({ cents }: { cents: number | null | undefined }) {
  return cents == null ? <span className="text-faint">Not known yet</span> : <>{money(cents)}</>;
}

/** Labelled figures, each under its glossary name. */
export function Figures({ items }: { items: [key: string, label: ReactNode, value: ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[repeat(auto-fit,minmax(9rem,1fr))] gap-x-4 gap-y-2">
      {items.map(([key, label, value]) => (
        <div key={key} className="min-w-0">
          <dt className="text-xs text-muted">{label}</dt>
          <dd className="font-semibold">{value}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A labelled group inside a sheet. */
export function Group({
  title,
  action,
  children,
}: { title: ReactNode; action?: ReactNode; children: ReactNode }) {
  return (
    <section className="space-y-2 border-t border-line pt-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="text-sm font-semibold">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

/** Two or more fields side by side when the sheet has room, stacked when it doesn't. */
export function FieldGrid({ children }: { children: ReactNode }) {
  return (
    <div className="grid grid-cols-[repeat(auto-fit,minmax(12rem,1fr))] gap-3">{children}</div>
  );
}

export const shortDateYear = (iso: string) =>
  new Date(`${iso}T12:00:00`).toLocaleDateString("en-US", {
    month: "short",
    day: "numeric",
    year: "numeric",
  });

/** A checkbox with its label to the right, 44 points tall. */
export function Check({
  label,
  hint,
  checked,
  onChange,
}: { label: string; hint?: string; checked: boolean; onChange: (on: boolean) => void }) {
  return (
    <label className="flex min-h-11 cursor-pointer items-start gap-3 py-1">
      <input
        type="checkbox"
        checked={checked}
        onChange={(e) => onChange(e.target.checked)}
        className="mt-0.5 size-5 shrink-0 accent-pine"
      />
      <span>
        <span className="block text-sm font-semibold">{label}</span>
        {hint && <span className="block text-xs text-muted">{hint}</span>}
      </span>
    </label>
  );
}
