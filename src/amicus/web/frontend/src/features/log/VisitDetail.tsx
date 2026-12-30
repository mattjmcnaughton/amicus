import { Button, Notice, Pill, Sheet, rowsClass } from "../../kit";
import {
  CLAIM_LABELS,
  type Expense,
  type VisitInput,
  money,
  paymentLabel,
  shortDate,
} from "../domain";
import { ClaimCodes } from "./Codes";
import { type VisitPrep, VisitPrepPanel } from "./VisitPrep";
import { Amount, ClaimNumber, Failed, shortDateYear, useSubmit } from "./parts";
import { KIT_TONE, type VisitRow, patientShare } from "./rollup";

/** What the patient owes for a claim, or "Not known yet" before the EOB. */
export const share = (c: Expense) =>
  c.lifecycle.payment === "balance_due" ? (
    <span className="text-danger">Balance due {money(c.lifecycle.amount ?? 0)}</span>
  ) : (
    <Amount cents={patientShare(c)} />
  );

/**
 * A visit opened: its claims (provider, copyable claim number, the plan's
 * decision, payment and proof), claims that may belong to it, and its actions.
 */
export function VisitDetail({
  row: { visit, claims, pill, nextStep, figure },
  expenses,
  onOpenClaim,
  onLink,
  onMark,
  onPayment,
  onAddClaim,
  onEdit,
  onPrep,
  onClose,
}: {
  row: VisitRow;
  expenses: Expense[];
  onOpenClaim: (id: string) => void;
  onLink: (claim: Expense) => Promise<void>;
  onMark: (change: Partial<VisitInput>) => Promise<void>;
  onPayment: () => void;
  onAddClaim: () => void;
  onEdit: () => void;
  /** Loads what to sort out before the visit; shown while it is upcoming. */
  onPrep: () => Promise<VisitPrep>;
  onClose: () => void;
}) {
  const act = useSubmit();
  const suggested = visit.suggestedClaimIds
    .map((id) => expenses.find((e) => e.id === id))
    .filter((e): e is Expense => !!e && e.visitId === null);
  return (
    <Sheet
      title={visit.summary}
      busy={act.busy}
      onClose={onClose}
      footer={
        <>
          <Button variant="ghost" icon="edit" className="mr-auto" onClick={onEdit}>
            Edit visit
          </Button>
          {claims.length > 0 && (
            <Button variant="primary" onClick={onPayment}>
              Record payment
            </Button>
          )}
        </>
      }
    >
      {/* The figure leads, as on the visit's row; the next step reads across under it. */}
      <div className="space-y-2">
        <p className="text-sm text-muted">
          {shortDateYear(visit.date)} · {visit.patient}
        </p>
        <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1">
          <p className="flex items-baseline gap-2">
            <span className="text-sm text-muted">{figure.label}</span>
            <span
              className={`text-lg font-semibold ${figure.text === "Not known yet" ? "text-faint" : ""}`}
            >
              {figure.text}
            </span>
          </p>
          <Pill tone={pill[1]} dashed={pill[0] === "No EOB yet"}>
            {pill[0]}
          </Pill>
        </div>
        <p className="text-sm">{nextStep}</p>
      </div>
      {visit.note && <p className="text-sm text-muted">{visit.note}</p>}

      {suggested.length > 0 && (
        <div className="space-y-2 rounded-2xl bg-sky-soft p-3">
          <p className="text-sm font-semibold text-sky">May belong to this visit</p>
          {suggested.map((c) => (
            <div key={c.id} className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-sm">
                {c.provider} · {shortDate(c.date)} · {share(c)}
              </span>
              <Button
                variant="secondary"
                icon="plus"
                disabled={act.busy}
                onClick={() => act.run(() => onLink(c))}
              >
                Link
              </Button>
            </div>
          ))}
        </div>
      )}
      {visit.status === "upcoming" && (
        <>
          <Notice tone="sky">Upcoming. {visit.nextStep}</Notice>
          <VisitPrepPanel load={onPrep} />
        </>
      )}
      {(visit.status === "no_eob_yet" || visit.status === "waiting_for_eobs") && (
        <div className="space-y-2">
          <Notice tone="honey">
            {visit.status === "no_eob_yet" ? `No EOB yet. ${visit.nextStep}` : visit.nextStep}
          </Notice>
          <div className="flex flex-wrap gap-2">
            {claims.length > 0 && (
              <Button
                icon="check"
                disabled={act.busy}
                onClick={() => act.run(() => onMark({ allClaimsIn: true }))}
              >
                All claims in
              </Button>
            )}
            {visit.status === "no_eob_yet" && (
              <Button
                disabled={act.busy}
                onClick={() => act.run(() => onMark({ noClaimExpected: true }))}
              >
                No claim expected
              </Button>
            )}
          </div>
        </div>
      )}

      <Failed error={act.error} />

      <section className="space-y-1">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 className="text-sm font-semibold">
            {claims.length ? `Claims (${claims.length})` : "Claims"}
          </h3>
          <Button variant="ghost" icon="plus" onClick={onAddClaim}>
            Add claim
          </Button>
        </div>
        {claims.length > 0 ? (
          <ul className={rowsClass}>
            {claims.map((c) => {
              const [claimText, claimTone] = CLAIM_LABELS[c.lifecycle.claim];
              const [payText, payTone] = paymentLabel(c);
              return (
                <li key={c.id} className="space-y-1 py-2">
                  <button
                    type="button"
                    onClick={() => onOpenClaim(c.id)}
                    className="flex w-full flex-wrap items-start justify-between gap-x-3 text-left"
                  >
                    <span className="min-w-0 flex-1">
                      <span className="block font-semibold text-pine-strong">{c.provider}</span>
                      <span className="block text-xs text-muted">
                        {shortDate(c.date)} · {c.type}
                        {c.serviceLines.length
                          ? ` · ${c.serviceLines.length} service line${c.serviceLines.length === 1 ? "" : "s"}`
                          : ""}
                      </span>
                    </span>
                    <span className="text-sm font-semibold">{share(c)}</span>
                  </button>
                  <ClaimCodes claim={c} />
                  <div className="flex flex-wrap items-center gap-1.5">
                    <ClaimNumber value={c.claim?.claimNumber} />
                    <Pill tone={KIT_TONE[claimTone]}>{claimText}</Pill>
                    <Pill tone={KIT_TONE[payTone]}>{payText}</Pill>
                  </div>
                </li>
              );
            })}
          </ul>
        ) : (
          <p className="text-sm text-muted">No claims linked yet.</p>
        )}
      </section>
    </Sheet>
  );
}
