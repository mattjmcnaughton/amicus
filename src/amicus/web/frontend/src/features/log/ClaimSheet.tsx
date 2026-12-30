import { useState } from "react";
import { Button, Field, Notice, Pill, Sheet, inputClass } from "../../kit";
import type { Actions } from "../actions";
import {
  CLAIM_LABELS,
  type Claim,
  type Expense,
  REIMBURSEMENT_LABELS,
  type ReimbursementSource,
  SOURCE_LABELS,
  type Visit,
  money,
  parseMoney,
  paymentLabel,
  remaining,
} from "../domain";
import { type EobFigures, EobWalkthrough } from "../glossary/EobWalkthrough";
import { Term } from "../glossary/Term";
import { LineCodes, codeText } from "./Codes";
import { ExpenseSheet } from "./ExpenseSheet";
import {
  Amount,
  ClaimNumber,
  Failed,
  FieldGrid,
  Figures,
  Group,
  shortDateYear,
  today,
  useSubmit,
} from "./parts";
import { KIT_TONE } from "./rollup";

const CLAIM_STATUSES: Claim["status"][] = [
  "not_submitted",
  "submitted",
  "processed",
  "denied",
  "appealed",
];

type Mode = "detail" | "edit" | "claim" | "reimburse";

/** One provider's claim: its figures, service lines, payments, the plan's decision and reimbursements. */
export function ClaimSheet({
  expense: v,
  visits,
  people,
  actions,
  onLink,
  onClose,
}: {
  expense: Expense;
  visits: Visit[];
  people: string[];
  actions: Actions;
  /** Links the claim to a visit, or unlinks it with null; reloads the Log. */
  onLink: (visitId: string | null) => Promise<void>;
  onClose: () => void;
}) {
  const [mode, setMode] = useState<Mode>("detail");
  const [confirmDelete, setConfirmDelete] = useState(false);
  const del = useSubmit();
  const link = useSubmit();
  const visit = visits.find((x) => x.id === v.visitId);
  const suggested = v.suggestedVisitIds
    .map((id) => visits.find((x) => x.id === id))
    .filter((x): x is Visit => !!x);

  if (mode === "edit") {
    return (
      <ExpenseSheet
        title={`Edit ${v.provider}`}
        people={people}
        initial={v}
        onSave={(input) => actions.updateExpense(v.id, input)}
        onClose={() => setMode("detail")}
      />
    );
  }
  if (mode === "claim")
    return <ClaimForm expense={v} actions={actions} onClose={() => setMode("detail")} />;
  if (mode === "reimburse") {
    return <ReimburseForm expense={v} actions={actions} onClose={() => setMode("detail")} />;
  }

  const [claimText, claimTone] = CLAIM_LABELS[v.lifecycle.claim];
  const [payText, payTone] = paymentLabel(v);
  const [reimText, reimTone] = REIMBURSEMENT_LABELS[v.lifecycle.reimbursement];
  const selfPaid = v.paymentMethod === "HSA" || v.paymentMethod === "FSA";

  return (
    <Sheet
      title={v.provider}
      busy={del.busy}
      onClose={onClose}
      footer={
        confirmDelete ? (
          <>
            <span className="mr-auto text-sm text-muted">Delete this claim?</span>
            <Button onClick={() => setConfirmDelete(false)}>Keep</Button>
            <Button
              variant="danger"
              icon="trash"
              disabled={del.busy}
              onClick={() => del.run(() => actions.deleteExpense(v.id), onClose)}
            >
              Delete
            </Button>
          </>
        ) : (
          <>
            <Button
              variant="danger"
              icon="trash"
              className="mr-auto"
              onClick={() => setConfirmDelete(true)}
            >
              Delete
            </Button>
            <Button icon="edit" onClick={() => setMode("edit")}>
              Edit
            </Button>
          </>
        )
      }
    >
      <div className="space-y-2">
        <p className="text-sm text-muted">
          {shortDateYear(v.date)} · {v.patient} · {v.type}
          {v.coverage === "Covered"
            ? ` · ${v.networkStatus ?? "Network not known"}`
            : ` · ${v.coverage}`}
        </p>
        <ClaimNumber value={v.claim?.claimNumber} />
        <div className="flex flex-wrap gap-1.5">
          <Pill tone={KIT_TONE[claimTone]}>{claimText}</Pill>
          <Pill tone={KIT_TONE[payTone]}>{payText}</Pill>
          <Pill tone={KIT_TONE[reimTone]}>{reimText}</Pill>
        </div>
        <p className="text-sm">
          <span className="font-semibold">Next step: </span>
          {v.lifecycle.nextStep}
        </p>
        {!selfPaid &&
          remaining(v) > 0 &&
          ["ready", "partly_received"].includes(v.lifecycle.reimbursement) && (
            <Button icon="plus" onClick={() => setMode("reimburse")}>
              Record reimbursement
            </Button>
          )}
      </div>
      <Failed error={del.error} />

      <Figures
        items={[
          ["billed", <Term key="t" id="billed_amount" />, money(v.billedAmount)],
          [
            "allowed",
            <Term key="t" id="allowed_amount" />,
            <Amount key="a" cents={v.allowedAmount} />,
          ],
          [
            "plan",
            <Term key="t" id="plan_paid" />,
            v.coverage === "Covered" ? <Amount key="p" cents={v.planPaid} /> : "Does not apply",
          ],
          [
            "responsibility",
            <Term key="t" id="patient_responsibility" />,
            <Amount key="r" cents={v.patientResponsibility} />,
          ],
          [
            "paid",
            <Term key="t" id="amount_paid" />,
            `${money(v.amountPaid)} by ${v.paymentMethod}`,
          ],
        ]}
      />
      {v.allowedAmount != null && v.planPaid !== null && (
        <EobSteps
          figures={{
            provider: v.provider,
            network: v.networkStatus,
            billed: v.billedAmount,
            allowed: v.allowedAmount,
            deductibleApplied: v.deductibleApplied ?? null,
            planPaid: v.planPaid,
            patientResponsibility: v.patientResponsibility ?? null,
          }}
        />
      )}

      <Group title="Service lines">
        {v.serviceLines.length ? (
          <ul className="divide-y divide-line">
            {v.serviceLines.map((l, i) => (
              // biome-ignore lint/suspicious/noArrayIndexKey: lines have no id and are replaced together
              <li key={i} className="space-y-1 py-2">
                <p className="text-sm font-semibold">
                  {codeText(l) && <code className="mr-1.5">{codeText(l)}</code>}
                  {l.description || "Service"}
                  {l.units > 1 && <span className="font-normal text-muted"> × {l.units}</span>}
                </p>
                <dl className="grid grid-cols-[repeat(auto-fit,minmax(7rem,1fr))] gap-x-3 text-xs">
                  {(
                    [
                      ["Billed", l.billedAmount],
                      ["Allowed", l.allowedAmount],
                      ["Plan paid", l.planPaid],
                      ["You", l.patientResponsibility],
                    ] as const
                  ).map(([label, value]) => (
                    <div key={label}>
                      <dt className="text-muted">{label}</dt>
                      <dd className="font-semibold">
                        <Amount cents={value} />
                      </dd>
                    </div>
                  ))}
                </dl>
                <LineCodes line={l} />
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">No service lines yet. They come from the EOB.</p>
        )}
        {(v.codeFlags ?? []).map((f) => (
          <Notice key={f} tone="honey">
            {f}
          </Notice>
        ))}
      </Group>

      <Group title="Payments">
        {v.payments.length ? (
          <ul className="divide-y divide-line">
            {v.payments.map((p) => (
              <li
                key={p.paymentId}
                className="flex flex-wrap items-center justify-between gap-2 py-2"
              >
                <span className="text-sm">
                  {shortDateYear(p.date)} · {p.paymentMethod}
                </span>
                <span className="flex items-center gap-2">
                  <span className="font-semibold">{money(p.amount)}</span>
                  {p.proven ? (
                    <Pill tone="pine" icon="check">
                      Paid, confirmed
                    </Pill>
                  ) : (
                    <Pill tone="honey">Paid, no proof yet</Pill>
                  )}
                </span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-sm text-muted">
            {v.amountPaid > 0
              ? "No payment recorded. Record one from the visit, with its confirmation ID, as proof."
              : "Nothing paid yet."}
          </p>
        )}
      </Group>

      {v.coverage === "Covered" && (
        <Group
          title={
            <>
              <Term id="claim">Claim</Term> to the plan
            </>
          }
          action={
            <Button variant="ghost" onClick={() => setMode("claim")}>
              {v.claim ? "Edit claim" : "Record claim"}
            </Button>
          }
        >
          <p className="text-sm text-muted">
            {v.claim
              ? [
                  CLAIM_LABELS[v.claim.status][0],
                  `filed by ${v.claim.filedBy}`,
                  v.claim.submittedOn && `submitted ${shortDateYear(v.claim.submittedOn)}`,
                  v.claim.processedOn && `processed ${shortDateYear(v.claim.processedOn)}`,
                ]
                  .filter(Boolean)
                  .join(" · ")
              : "Inferred from the figures, not recorded."}
            {v.lifecycle.due && ` · due ${shortDateYear(v.lifecycle.due)}`}
          </p>
          {v.claim?.denialReason && (
            <p className="text-sm">Denial reason: {v.claim.denialReason}</p>
          )}
        </Group>
      )}

      <Group
        title={<Term id="reimbursement">Reimbursements</Term>}
        action={
          !selfPaid && (
            <Button
              variant="ghost"
              icon="plus"
              disabled={remaining(v) === 0}
              onClick={() => setMode("reimburse")}
            >
              Record reimbursement
            </Button>
          )
        }
      >
        {selfPaid ? (
          <p className="text-sm text-muted">
            Paid directly from the {v.paymentMethod}, so there's nothing to reimburse.
          </p>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {v.reimbursements.map((r) => (
              <li key={r.id} className="flex justify-between gap-2 py-2">
                <span>
                  {shortDateYear(r.date)} · {SOURCE_LABELS[r.source]}
                  {r.pending ? " (pending)" : ""}
                </span>
                <span className="font-semibold">{money(r.amount)}</span>
              </li>
            ))}
            <li className="flex justify-between gap-2 py-2">
              <span className="text-muted">Remaining reimbursable</span>
              <span className="font-semibold">{money(remaining(v))}</span>
            </li>
          </ul>
        )}
      </Group>

      <Group title="Documents">
        {v.documents.length ? (
          <div className="flex flex-wrap gap-1.5">
            {v.documents.map((d) => (
              <Pill key={d.id} tone="pine" icon="document">
                {d.type} · {d.id}
              </Pill>
            ))}
          </div>
        ) : (
          <p className="text-sm text-muted">None yet.</p>
        )}
        {v.source && <p className="text-xs text-muted">{v.source}</p>}
        {v.note && <p className="text-sm">Note: {v.note}</p>}
      </Group>

      <Group title="Visit">
        {visit ? (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm">
              {shortDateYear(visit.date)} · {visit.summary}
            </span>
            <Button
              variant="ghost"
              disabled={link.busy}
              onClick={() => link.run(() => onLink(null))}
            >
              Unlink
            </Button>
          </div>
        ) : (
          <div className="space-y-2">
            <Notice tone="honey">This claim needs a visit.</Notice>
            {suggested.map((s) => (
              <Button
                key={s.id}
                variant="secondary"
                icon="plus"
                disabled={link.busy}
                onClick={() => link.run(() => onLink(s.id))}
              >
                Link to {shortDateYear(s.date)} · {s.summary}
              </Button>
            ))}
          </div>
        )}
        <Failed error={link.error} />
      </Group>
    </Sheet>
  );
}

/** Record or edit the claim to the plan; it is inferred until someone records it. */
function ClaimForm({
  expense: v,
  actions,
  onClose,
}: { expense: Expense; actions: Actions; onClose: () => void }) {
  const blank: Claim = {
    status: v.lifecycle.claim === "no_claim" ? "not_submitted" : v.lifecycle.claim,
    claimNumber: "",
    filedBy: v.networkStatus === "Out-of-network" ? "member" : "provider",
    submittedOn: null,
    processedOn: null,
    denialReason: "",
  };
  const [c, setC] = useState<Claim>(v.claim ?? blank);
  const save = useSubmit();
  const set = (k: keyof Claim) => (e: { target: { value: string } }) =>
    setC({ ...c, [k]: e.target.value || (k.endsWith("On") ? null : "") });
  return (
    <Sheet
      title={v.claim ? "Edit claim" : "Record claim"}
      busy={save.busy}
      onClose={onClose}
      footer={
        <>
          {v.claim && (
            <Button
              variant="danger"
              className="mr-auto"
              disabled={save.busy}
              onClick={() => save.run(() => actions.setClaim(v.id, null), onClose)}
            >
              Remove claim
            </Button>
          )}
          <Button onClick={onClose} disabled={save.busy}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={save.busy}
            onClick={() => save.run(() => actions.setClaim(v.id, c), onClose)}
          >
            Save claim
          </Button>
        </>
      }
    >
      <p className="text-sm text-muted">{v.provider}</p>
      <FieldGrid>
        <Field label="Status">
          {(p) => (
            <select {...p} className={inputClass} value={c.status} onChange={set("status")}>
              {CLAIM_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {CLAIM_LABELS[s][0]}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Claim number" hint="As printed on the EOB.">
          {(p) => (
            <input
              {...p}
              className={inputClass}
              value={c.claimNumber}
              onChange={set("claimNumber")}
            />
          )}
        </Field>
        <Field label="Filed by">
          {(p) => (
            <select {...p} className={inputClass} value={c.filedBy} onChange={set("filedBy")}>
              <option value="provider">Provider</option>
              <option value="member">Member</option>
            </select>
          )}
        </Field>
        <Field label="Submitted on">
          {(p) => (
            <input
              {...p}
              type="date"
              className={inputClass}
              value={c.submittedOn ?? ""}
              onChange={set("submittedOn")}
            />
          )}
        </Field>
        <Field label="Processed on">
          {(p) => (
            <input
              {...p}
              type="date"
              className={inputClass}
              value={c.processedOn ?? ""}
              onChange={set("processedOn")}
            />
          )}
        </Field>
      </FieldGrid>
      {c.status === "denied" && (
        <Field label="Denial reason">
          {(p) => (
            <input
              {...p}
              className={inputClass}
              value={c.denialReason}
              onChange={set("denialReason")}
            />
          )}
        </Field>
      )}
      <Failed error={save.error} />
    </Sheet>
  );
}

/** Record an HSA distribution, FSA or insurance reimbursement, capped at what remains. */
function ReimburseForm({
  expense: v,
  actions,
  onClose,
}: { expense: Expense; actions: Actions; onClose: () => void }) {
  const [date, setDate] = useState(today());
  const [source, setSource] = useState<ReimbursementSource>("HSA");
  const left = remaining(v);
  // Most reimbursements are for all that remains; edit it for a partial one.
  const [amount, setAmount] = useState(left > 0 ? (left / 100).toFixed(2) : "");
  const save = useSubmit();
  const amountCents = parseMoney(amount);
  const error = !amount
    ? undefined
    : Number.isNaN(amountCents) || amountCents <= 0
      ? "Enter an amount above zero."
      : amountCents > left
        ? `You can't reimburse more than you paid. At most ${money(left)} remains.`
        : undefined;
  return (
    <Sheet
      title="Record reimbursement"
      busy={save.busy}
      onClose={onClose}
      footer={
        <>
          <Button onClick={onClose} disabled={save.busy}>
            Cancel
          </Button>
          <Button
            variant="primary"
            disabled={!amount || !!error || save.busy}
            onClick={() =>
              save.run(
                () =>
                  actions.addReimbursement(v.id, {
                    date,
                    source,
                    amount: amountCents,
                    pending: false,
                  }),
                onClose,
              )
            }
          >
            Save reimbursement
          </Button>
        </>
      }
    >
      <p className="text-sm text-muted">
        {v.provider} · {money(left)} remaining
      </p>
      <FieldGrid>
        <Field label="Date">
          {(p) => (
            <input
              {...p}
              type="date"
              className={inputClass}
              value={date}
              onChange={(e) => setDate(e.target.value)}
            />
          )}
        </Field>
        <Field label="From">
          {(p) => (
            <select
              {...p}
              className={inputClass}
              value={source}
              onChange={(e) => setSource(e.target.value as ReimbursementSource)}
            >
              {(["HSA", "FSA", "Insurance"] as const).map((s) => (
                <option key={s} value={s}>
                  {SOURCE_LABELS[s]}
                </option>
              ))}
            </select>
          )}
        </Field>
      </FieldGrid>
      <Field label="Amount" error={error}>
        {(p) => (
          <input
            {...p}
            inputMode="decimal"
            className={inputClass}
            placeholder={money(left)}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        )}
      </Field>
      <Failed error={save.error} />
    </Sheet>
  );
}

/** The EOB walkthrough, behind a button so the claim stays short. */
function EobSteps({ figures }: { figures: EobFigures }) {
  const [open, setOpen] = useState(false);
  return (
    <div className="space-y-2">
      <Button
        variant="ghost"
        icon={open ? "down" : "right"}
        className="-ml-2.5"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? "Hide the EOB steps" : "Read this EOB step by step"}
      </Button>
      {open && <EobWalkthrough figures={figures} />}
    </div>
  );
}
