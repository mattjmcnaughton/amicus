import { useState } from "react";
import { Button, Field, Segmented, Sheet, inputClass } from "../../kit";
import type { Actions } from "../actions";
import { type Expense, type PaymentMethod, money, parseMoney } from "../domain";
import { Failed, FieldGrid, today, useSubmit } from "./parts";

const METHODS: PaymentMethod[] = ["Card", "Cash", "HSA", "FSA"];
const dollars = (cents: number) => (cents ? (cents / 100).toFixed(2) : "");
const balance = (c: Expense) =>
  c.lifecycle.payment === "balance_due" ? (c.lifecycle.amount ?? 0) : 0;

/**
 * Money that left your pocket for a visit, split across its claims. A
 * confirmation ID makes it proof ("Paid, confirmed"). A claim whose amount paid
 * is lower than its recorded payments is raised to match, so paying a balance
 * due settles it; one with nothing paid before takes the payment's method.
 */
export function PaymentSheet({
  claims,
  actions,
  onDone,
  onClose,
}: {
  claims: Expense[];
  actions: Actions;
  /** Reloads the Log after the payment is saved. */
  onDone: () => Promise<void>;
  onClose: () => void;
}) {
  const due = claims.reduce((s, c) => s + balance(c), 0);
  const [amount, setAmount] = useState(dollars(due));
  const [date, setDate] = useState(today());
  const [method, setMethod] = useState<PaymentMethod>(
    METHODS.includes(claims[0]?.paymentMethod) ? claims[0].paymentMethod : "Card",
  );
  const [confirmation, setConfirmation] = useState("");
  const [parts, setParts] = useState<Record<string, string>>(() =>
    Object.fromEntries(claims.map((c) => [c.id, dollars(balance(c))])),
  );
  const [tried, setTried] = useState(false);
  const save = useSubmit();

  const total = parseMoney(amount);
  const single = claims.length === 1;
  const split = claims
    .map((c) => ({
      claim: c,
      cents: single ? total : parts[c.id]?.trim() ? parseMoney(parts[c.id]) : 0,
    }))
    .filter((p) => !Number.isNaN(p.cents) && p.cents > 0);
  const assigned = split.reduce((s, p) => s + p.cents, 0);
  const badPart = claims.some((c) => {
    const s = parts[c.id]?.trim();
    return !single && s && (Number.isNaN(parseMoney(s)) || parseMoney(s) < 0);
  });
  const amountError =
    Number.isNaN(total) || total <= 0 ? "Enter the amount paid, such as 44.00." : undefined;
  const splitError = badPart
    ? "Enter each part in dollars, or leave it blank."
    : !amountError && assigned === 0
      ? "Assign the payment to at least one claim."
      : !amountError && assigned > total
        ? `The parts add up to ${money(assigned)}, more than the ${money(total)} payment.`
        : undefined;

  const submit = () => {
    setTried(true);
    if (amountError || splitError) return;
    save.run(async () => {
      await actions.recordPayment({
        date,
        amount: total,
        paymentMethod: method,
        confirmationId: confirmation.trim(),
        allocations: split.map((p) => ({ expenseId: p.claim.id, amount: p.cents })),
      });
      for (const { claim, cents } of split) {
        const recorded = claim.payments.reduce((s, p) => s + p.amount, 0) + cents;
        if (recorded > claim.amountPaid) {
          // Nothing was paid before: this payment's method is how the claim was paid.
          const paymentMethod = claim.amountPaid === 0 ? method : claim.paymentMethod;
          await actions.updateExpense(claim.id, { ...claim, amountPaid: recorded, paymentMethod });
        }
      }
      await onDone();
    }, onClose);
  };

  return (
    <Sheet
      title="Record payment"
      busy={save.busy}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose} disabled={save.busy}>
            Cancel
          </Button>
          <Button variant="primary" onClick={submit} disabled={save.busy}>
            Save payment
          </Button>
        </>
      }
    >
      <FieldGrid>
        <Field label="Amount" error={tried ? amountError : undefined}>
          {(c) => (
            <input
              {...c}
              inputMode="decimal"
              className={inputClass}
              value={amount}
              placeholder="0.00"
              onChange={(e) => setAmount(e.target.value)}
            />
          )}
        </Field>
        <Field label="Date paid">
          {(c) => (
            <input
              {...c}
              type="date"
              className={inputClass}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          )}
        </Field>
      </FieldGrid>
      <Segmented
        legend="Payment method"
        value={method}
        options={METHODS.map((m) => [m, m])}
        onChange={setMethod}
      />
      <Field
        label="Confirmation ID"
        hint="The transaction or confirmation ID from the card statement or HSA portal. With it, the payment is proof: Paid, confirmed."
      >
        {(c) => (
          <input
            {...c}
            className={inputClass}
            value={confirmation}
            autoComplete="off"
            onChange={(e) => setConfirmation(e.target.value)}
          />
        )}
      </Field>
      {single ? (
        <p className="text-sm text-muted">For {claims[0].provider}.</p>
      ) : (
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-semibold">Split across claims</legend>
          {claims.map((c) => (
            <Field
              key={c.id}
              label={c.provider}
              hint={balance(c) ? `Balance due ${money(balance(c))}` : undefined}
            >
              {(p) => (
                <input
                  {...p}
                  inputMode="decimal"
                  className={inputClass}
                  placeholder="0.00"
                  value={parts[c.id] ?? ""}
                  onChange={(e) => setParts({ ...parts, [c.id]: e.target.value })}
                />
              )}
            </Field>
          ))}
          <p className={`text-xs ${tried && splitError ? "text-danger" : "text-muted"}`}>
            {tried && splitError
              ? splitError
              : `${money(assigned)} of ${Number.isNaN(total) ? "$0.00" : money(total)} assigned`}
          </p>
        </fieldset>
      )}
      <Failed error={save.error} />
    </Sheet>
  );
}
