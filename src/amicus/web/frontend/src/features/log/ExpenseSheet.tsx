import { useState } from "react";
import { Button, Field, Sheet, inputClass } from "../../kit";
import {
  type CoverageKind,
  type ExpenseInput,
  type NetworkStatus,
  type PaymentMethod,
  parseMoney,
} from "../domain";
import { Failed, FieldGrid, today, useSubmit } from "./parts";

const NETWORKS: NetworkStatus[] = ["In-network", "Out-of-network"];
const COVERAGES: CoverageKind[] = ["Covered", "Self-pay", "Excluded"];
export const PAYMENT_METHODS: PaymentMethod[] = ["Card", "Cash", "HSA", "FSA", "Insurance"];
const cents = (v: number | null | undefined) => (v == null ? "" : (v / 100).toFixed(2));

/** Add or edit one provider's claim (an expense). `visitId` adds it to that visit. */
export function ExpenseSheet({
  title,
  people,
  initial,
  visitId,
  onSave,
  onClose,
}: {
  title: string;
  people: string[];
  initial?: Partial<ExpenseInput>;
  /** For a new claim: the visit it belongs to. Left out, the server starts a new visit. */
  visitId?: string;
  onSave: (v: ExpenseInput) => Promise<void>;
  onClose: () => void;
}) {
  const [f, setF] = useState({
    date: initial?.date ?? today(),
    patient: initial?.patient ?? people[0] ?? "",
    provider: initial?.provider ?? "",
    type: initial?.type ?? "",
    networkStatus: initial?.networkStatus ?? ("In-network" as NetworkStatus),
    coverage: initial?.coverage ?? ("Covered" as CoverageKind),
    billedAmount: cents(initial?.billedAmount),
    planPaid: cents(initial?.planPaid),
    amountPaid: cents(initial?.amountPaid ?? 0),
    paymentMethod: initial?.paymentMethod ?? ("Card" as PaymentMethod),
    note: initial?.note ?? "",
  });
  const [tried, setTried] = useState(false);
  const { error, busy, run } = useSubmit();
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) =>
    setF({ ...f, [k]: e.target.value });
  const amount = (s: string) => (s.trim() === "" ? Number.NaN : parseMoney(s));
  const billedAmount = amount(f.billedAmount);
  const amountPaid = amount(f.amountPaid);
  const planPaid = f.planPaid.trim() === "" ? null : amount(f.planPaid);
  const bad = (n: number | null) => n !== null && (Number.isNaN(n) || n < 0);
  const errors = {
    provider: f.provider.trim() ? undefined : "Enter the provider's name.",
    type: f.type.trim() ? undefined : "Enter the service, such as Specialist or Lab work.",
    billedAmount: bad(billedAmount) ? "Enter dollars, such as 105.00." : undefined,
    planPaid: bad(planPaid) ? "Enter dollars, or leave blank if not known yet." : undefined,
    amountPaid: bad(amountPaid) ? "Enter dollars; 0 if nothing is paid yet." : undefined,
  };
  const invalid = !f.date || !f.patient || Object.values(errors).some(Boolean);
  const show = (k: keyof typeof errors) => (tried ? errors[k] : undefined);
  const visitLocked = !!visitId || initial?.visitId !== undefined;

  const save = () => {
    setTried(true);
    if (invalid) return;
    run(
      () =>
        onSave({
          ...(visitId ? { visitId } : {}),
          date: f.date,
          patient: f.patient,
          provider: f.provider.trim(),
          type: f.type.trim(),
          networkStatus: f.coverage === "Covered" ? f.networkStatus : null,
          coverage: f.coverage,
          billedAmount,
          planPaid,
          amountPaid,
          paymentMethod: f.paymentMethod,
          note: f.note,
        }),
      onClose,
    );
  };

  return (
    <Sheet
      title={title}
      busy={busy}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose} disabled={busy}>
            Cancel
          </Button>
          <Button variant="primary" onClick={save} disabled={busy}>
            Save claim
          </Button>
        </>
      }
    >
      <FieldGrid>
        <Field label="Date of service">
          {(c) => (
            <input
              {...c}
              type="date"
              className={inputClass}
              value={f.date}
              onChange={set("date")}
            />
          )}
        </Field>
        <Field
          label="Patient"
          hint={visitLocked ? "A claim's patient matches its visit." : undefined}
        >
          {(c) => (
            <select {...c} className={inputClass} value={f.patient} onChange={set("patient")}>
              {people.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          )}
        </Field>
      </FieldGrid>
      <Field label="Provider" error={show("provider")}>
        {(c) => (
          <input
            {...c}
            className={inputClass}
            value={f.provider}
            autoComplete="off"
            onChange={set("provider")}
          />
        )}
      </Field>
      <Field label="Service" error={show("type")}>
        {(c) => (
          <input
            {...c}
            className={inputClass}
            value={f.type}
            placeholder="Specialist, Lab work…"
            onChange={set("type")}
          />
        )}
      </Field>
      <FieldGrid>
        <Field label="Coverage">
          {(c) => (
            <select {...c} className={inputClass} value={f.coverage} onChange={set("coverage")}>
              {COVERAGES.map((v) => (
                <option key={v}>{v}</option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Network">
          {(c) => (
            <select
              {...c}
              className={inputClass}
              value={f.networkStatus}
              disabled={f.coverage !== "Covered"}
              onChange={set("networkStatus")}
            >
              {NETWORKS.map((n) => (
                <option key={n}>{n}</option>
              ))}
            </select>
          )}
        </Field>
      </FieldGrid>
      <FieldGrid>
        <Field label="Billed amount" error={show("billedAmount")}>
          {(c) => (
            <input
              {...c}
              inputMode="decimal"
              className={inputClass}
              value={f.billedAmount}
              onChange={set("billedAmount")}
            />
          )}
        </Field>
        <Field label="Plan paid" hint="Blank until the EOB says." error={show("planPaid")}>
          {(c) => (
            <input
              {...c}
              inputMode="decimal"
              className={inputClass}
              placeholder="Not known yet"
              value={f.planPaid}
              onChange={set("planPaid")}
            />
          )}
        </Field>
        <Field label="Amount paid" hint="What left your pocket." error={show("amountPaid")}>
          {(c) => (
            <input
              {...c}
              inputMode="decimal"
              className={inputClass}
              value={f.amountPaid}
              onChange={set("amountPaid")}
            />
          )}
        </Field>
        <Field label="Payment method">
          {(c) => (
            <select
              {...c}
              className={inputClass}
              value={f.paymentMethod}
              onChange={set("paymentMethod")}
            >
              {PAYMENT_METHODS.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          )}
        </Field>
      </FieldGrid>
      <Field label="Note">
        {(c) => <input {...c} className={inputClass} value={f.note} onChange={set("note")} />}
      </Field>
      <Failed error={error} />
    </Sheet>
  );
}
