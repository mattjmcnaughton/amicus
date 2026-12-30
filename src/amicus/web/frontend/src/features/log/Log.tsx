import { useState } from "react";
import { Chip, Soon } from "../../ui";
import type { Actions } from "../actions";
import type { Coverage } from "../chat/types";
import { EobWalkthrough } from "../glossary/EobWalkthrough";
import { Term } from "../glossary/Term";
import { CoverageCards } from "../plans/CoverageCards";
import {
  CLAIM_LABELS,
  type Claim,
  type Filter,
  type CoverageKind,
  type NetworkStatus,
  type PaymentMethod,
  type ReimbursementSource,
  type Expense,
  type ExpenseInput,
  REIMBURSEMENT_LABELS,
  SOURCE_LABELS,
  matches,
  money,
  parseMoney,
  remaining,
  paymentLabel,
  shortDate,
  totals,
} from "../domain";

interface Props {
  expenses: Expense[];
  people: string[];
  actions: Actions;
  filter?: Filter;
  selectedId?: string;
  /** Omitted while Chat is not built: the button shows as coming soon. */
  onAddFromDocument?: () => void;
  /** Deductible and out-of-pocket progress under each confirmed plan. */
  coverage?: Coverage[];
}

const today = () => new Date().toISOString().slice(0, 10);

/** Runs a write and keeps the server's (fixed, data-free) error message to show. */
function useSubmit() {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (write: () => Promise<void>, done?: () => void) => {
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
  return { error, busy, run };
}

export function Log({
  expenses,
  people,
  actions,
  filter: f0 = "all",
  selectedId,
  onAddFromDocument,
  coverage = [],
}: Props) {
  const [filter, setFilter] = useState<Filter>(f0);
  const [person, setPerson] = useState("all");
  const [sel, setSel] = useState<string | undefined>(selectedId);
  const [adding, setAdding] = useState(false);
  const t = totals(expenses);
  const shown = expenses.filter(
    (v) => matches(v, filter) && (person === "all" || v.patient === person),
  );
  const selected = expenses.find((v) => v.id === sel);
  const plural = (n: number) => `${n} expense${n === 1 ? "" : "s"}`;

  const cards: { f: Filter; label: string; value: string; note: string }[] = [
    {
      f: "all",
      label: "Amount paid",
      value: money(t.paid),
      note: `${plural(t.count("all"))} · ${money(t.reimbursed)} reimbursed`,
    },
    {
      f: "insurance",
      label: "Waiting on insurance",
      value: String(t.count("insurance")),
      note: "not submitted, not processed, denied or appealed",
    },
    { f: "owe", label: "You owe", value: money(t.owe), note: plural(t.count("owe")) },
    {
      f: "reimburse",
      label: "Ready to reimburse",
      value: money(t.reimburse),
      note: "paid, eligible and documented",
    },
    {
      f: "missing",
      label: "Missing documents",
      value: String(t.count("missing")),
      note: "itemized receipt, bill or EOB needed",
    },
  ];

  return (
    <section>
      <div className="toolbar" style={{ marginBottom: 6 }}>
        <h1 className="grow">Log</h1>
        <button type="button" className="btn soon-item" disabled>
          Export for HSA <Soon />
        </button>
        {onAddFromDocument ? (
          <button type="button" className="btn ghost" onClick={onAddFromDocument}>
            Add from a document
          </button>
        ) : (
          <button type="button" className="btn ghost soon-item" disabled>
            Add from a document <Soon label="next slice" />
          </button>
        )}
        <button type="button" className="btn" onClick={() => setAdding(true)}>
          + Add expense
        </button>
      </div>
      <p className="sub">
        Every medical expense, including self-paid ones. Reimbursements (HSA distributions, FSA and
        insurance reimbursements) are linked records under each expense.
      </p>
      {adding && (
        <ExpenseForm
          title="Add an expense"
          people={people}
          onCancel={() => setAdding(false)}
          onSave={(v) => actions.addExpense(v)}
          onSaved={() => setAdding(false)}
        />
      )}
      <CoverageCards coverage={coverage} />
      <div className="summary">
        {cards.map((c) => (
          <button
            key={c.f}
            type="button"
            className={filter === c.f ? "on" : ""}
            onClick={() => setFilter(c.f)}
          >
            <div className="lbl">{c.label}</div>
            <div className="big">{c.value}</div>
            <div className="lbl">{c.note}</div>
          </button>
        ))}
      </div>
      <div className="toolbar" style={{ marginBottom: 10 }}>
        <select aria-label="Patient" value={person} onChange={(e) => setPerson(e.target.value)}>
          <option value="all">All patients</option>
          {people.map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Date of service</th>
              <th>Patient</th>
              <th>Provider</th>
              <th>Service</th>
              <th>
                <Term id="network">Network</Term>
              </th>
              <th className="num">
                <Term id="billed_amount" />
              </th>
              <th className="num">
                <Term id="plan_paid" />
              </th>
              <th className="num">
                <Term id="amount_paid" />
              </th>
              <th>Docs</th>
              <th>
                <Term id="claim" />
              </th>
              <th>Payment</th>
              <th>
                <Term id="reimbursement" />
              </th>
            </tr>
          </thead>
          <tbody>
            {shown.map((v) => {
              const [claimText, claimTone] = CLAIM_LABELS[v.lifecycle.claim];
              const [payText, payTone] = paymentLabel(v);
              const [reimText, reimTone] = REIMBURSEMENT_LABELS[v.lifecycle.reimbursement];
              const toggle = () => setSel(sel === v.id ? undefined : v.id);
              return (
                <tr
                  key={v.id}
                  className={`row${sel === v.id ? " sel" : ""}`}
                  tabIndex={0}
                  onClick={toggle}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      toggle();
                    }
                  }}
                >
                  <td>{shortDate(v.date)}</td>
                  <td>{v.patient}</td>
                  <td className="wrap">{v.provider}</td>
                  <td className="wrap">{v.type}</td>
                  <td>{v.coverage === "Covered" ? (v.networkStatus ?? "—") : v.coverage}</td>
                  <td className="num">{money(v.billedAmount)}</td>
                  <td className={`num${v.planPaid === null ? " muted" : ""}`}>
                    {v.planPaid === null
                      ? v.coverage !== "Covered"
                        ? "—"
                        : "Not known yet"
                      : money(v.planPaid)}
                  </td>
                  <td className="num">{money(v.amountPaid)}</td>
                  <td className={v.documents.length ? "" : "muted"}>
                    {v.documents.length ? `📄 ${v.documents.length}` : "none"}
                  </td>
                  <td>
                    <Chip tone={claimTone}>{claimText}</Chip>
                  </td>
                  <td>
                    <Chip tone={payTone}>{payText}</Chip>
                  </td>
                  <td title={v.lifecycle.nextStep}>
                    <Chip tone={reimTone}>{reimText}</Chip>
                  </td>
                </tr>
              );
            })}
            {shown.length === 0 && (
              <tr>
                <td colSpan={12} className="muted">
                  {expenses.length ? "No expenses match this filter." : "No expenses yet. Add one."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {selected && (
        <ExpenseDetail
          key={selected.id}
          expense={selected}
          people={people}
          actions={actions}
          onDeleted={() => setSel(undefined)}
        />
      )}
    </section>
  );
}

const NETWORKS: NetworkStatus[] = ["In-network", "Out-of-network"];
const COVERAGES: CoverageKind[] = ["Covered", "Self-pay", "Excluded"];
const PAYMENT_METHODS: PaymentMethod[] = ["Card", "Cash", "HSA", "FSA", "Insurance"];
const cents = (v: number | null) => (v === null ? "" : (v / 100).toFixed(2));

function ExpenseForm({
  title,
  people,
  initial,
  onSave,
  onSaved,
  onCancel,
}: {
  title: string;
  people: string[];
  initial?: ExpenseInput;
  onSave: (v: ExpenseInput) => Promise<void>;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [f, setF] = useState({
    date: initial?.date ?? today(),
    patient: initial?.patient ?? people[0] ?? "",
    provider: initial?.provider ?? "",
    type: initial?.type ?? "",
    networkStatus: initial?.networkStatus ?? ("In-network" as NetworkStatus),
    coverage: initial?.coverage ?? ("Covered" as CoverageKind),
    billedAmount: cents(initial?.billedAmount ?? null),
    planPaid: cents(initial?.planPaid ?? null),
    amountPaid: cents(initial?.amountPaid ?? null),
    paymentMethod: initial?.paymentMethod ?? ("Card" as PaymentMethod),
    note: initial?.note ?? "",
  });
  const { error, busy, run } = useSubmit();
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) =>
    setF({ ...f, [k]: e.target.value });
  const amount = (s: string) => (s.trim() === "" ? Number.NaN : parseMoney(s));
  const billedAmount = amount(f.billedAmount);
  const amountPaid = amount(f.amountPaid);
  const planPaid = f.planPaid.trim() === "" ? null : amount(f.planPaid);
  const invalid =
    !f.date || !f.patient || !f.provider.trim() || !f.type.trim()
      ? "Fill in the date of service, patient, provider and service."
      : [billedAmount, amountPaid].some((n) => Number.isNaN(n) || n < 0) ||
          (planPaid !== null && (Number.isNaN(planPaid) || planPaid < 0))
        ? "Enter amounts as dollars, such as 105.00. Leave plan paid blank if not known."
        : "";

  return (
    <div className="card" style={{ marginBottom: 12 }}>
      <h2>{title}</h2>
      <div className="form">
        <label>
          Date of service
          <input type="date" value={f.date} onChange={set("date")} />
        </label>
        <label>
          Patient
          <select value={f.patient} onChange={set("patient")}>
            {people.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          Provider
          <input value={f.provider} onChange={set("provider")} />
        </label>
        <label>
          Service
          <input value={f.type} placeholder="Specialist, Dental…" onChange={set("type")} />
        </label>
        <label>
          Coverage
          <select value={f.coverage} onChange={set("coverage")}>
            {COVERAGES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </label>
        <label>
          Network
          <select
            value={f.networkStatus}
            disabled={f.coverage !== "Covered"}
            onChange={set("networkStatus")}
          >
            {NETWORKS.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        <label>
          Billed amount
          <input inputMode="decimal" value={f.billedAmount} onChange={set("billedAmount")} />
        </label>
        <label>
          Plan paid
          <input
            inputMode="decimal"
            placeholder="Not known yet"
            value={f.planPaid}
            onChange={set("planPaid")}
          />
        </label>
        <label>
          Amount paid
          <input inputMode="decimal" value={f.amountPaid} onChange={set("amountPaid")} />
        </label>
        <label>
          Payment method
          <select value={f.paymentMethod} onChange={set("paymentMethod")}>
            {PAYMENT_METHODS.map((p) => (
              <option key={p}>{p}</option>
            ))}
          </select>
        </label>
        <label>
          Note
          <input value={f.note} onChange={set("note")} />
        </label>
      </div>
      {(error || (invalid && f.provider)) && <p className="err">{error || invalid}</p>}
      <div className="toolbar" style={{ marginTop: 10 }}>
        <button type="button" className="btn ghost" onClick={onCancel}>
          Cancel
        </button>
        <button
          type="button"
          className="btn"
          disabled={!!invalid || busy}
          onClick={() =>
            run(
              () =>
                onSave({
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
              onSaved,
            )
          }
        >
          Save expense
        </button>
      </div>
    </div>
  );
}

function ExpenseDetail({
  expense: v,
  people,
  actions,
  onDeleted,
}: {
  expense: Expense;
  people: string[];
  actions: Actions;
  onDeleted: () => void;
}) {
  const [open, setOpen] = useState(false);
  const [editing, setEditing] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [date, setDate] = useState(today());
  const [source, setSource] = useState<ReimbursementSource>("HSA");
  const [amount, setAmount] = useState("");
  const save = useSubmit();
  const del = useSubmit();
  const left = remaining(v);
  const amountCents = parseMoney(amount);
  const error = !amount
    ? ""
    : Number.isNaN(amountCents) || amountCents <= 0
      ? "Enter an amount above zero."
      : amountCents > left
        ? `You can't reimburse more than you paid. At most ${money(left)} remains.`
        : "";

  if (editing) {
    return (
      <div style={{ marginTop: 14 }}>
        <ExpenseForm
          title={`Edit ${v.provider} · ${shortDate(v.date)}`}
          people={people}
          initial={v}
          onSave={(input) => actions.updateExpense(v.id, input)}
          onSaved={() => setEditing(false)}
          onCancel={() => setEditing(false)}
        />
      </div>
    );
  }

  return (
    <div className="card" style={{ marginTop: 14 }}>
      <div className="toolbar">
        <h2 className="grow">
          {v.provider} · {shortDate(v.date)} · {v.patient}
        </h2>
        <button type="button" className="btn ghost" onClick={() => setEditing(true)}>
          Edit
        </button>
        {confirmDelete ? (
          <button
            type="button"
            className="btn"
            disabled={del.busy}
            onClick={() => del.run(() => actions.deleteExpense(v.id), onDeleted)}
          >
            Confirm delete
          </button>
        ) : (
          <button type="button" className="btn ghost" onClick={() => setConfirmDelete(true)}>
            Delete
          </button>
        )}
      </div>
      {del.error && <p className="err">{del.error}</p>}
      <p className="next-step">
        <strong>Next step:</strong> {v.lifecycle.nextStep}
      </p>
      <ClaimPanel expense={v} actions={actions} />
      <div className="split">
        <div className="kv">
          <div>Source</div>
          <div>{v.source ?? "Entered by hand"}</div>
          <div>Documents</div>
          <div style={{ display: "flex", gap: 4, flexWrap: "wrap" }}>
            {v.documents.length ? (
              v.documents.map((d) => (
                <Chip key={d.id} tone="ok">
                  {d.type.toLowerCase()} · {d.id}
                </Chip>
              ))
            ) : (
              <Chip tone="miss">none yet</Chip>
            )}
          </div>
          <div>
            <Term id="billed_amount">Billed</Term> / <Term id="allowed_amount">allowed amount</Term>
          </div>
          <div>
            {money(v.billedAmount)} /{" "}
            {v.allowedAmount == null ? "not known yet" : money(v.allowedAmount)}
          </div>
          <div>
            <Term id="plan_paid" />
          </div>
          <div>{v.planPaid === null ? "not known yet" : money(v.planPaid)}</div>
          <div>
            <Term id="patient_responsibility" />
          </div>
          <div>
            {v.patientResponsibility == null ? "not known yet" : money(v.patientResponsibility)}
          </div>
          <div>
            <Term id="amount_paid" />
          </div>
          <div>
            {money(v.amountPaid)} by {v.paymentMethod.toLowerCase()}
          </div>
          {v.note && (
            <>
              <div>Note</div>
              <div>{v.note}</div>
            </>
          )}
        </div>
        <div>
          <h2>Reimbursements</h2>
          {v.paymentMethod === "HSA" || v.paymentMethod === "FSA" ? (
            <p className="muted">
              Paid directly from the {v.paymentMethod}, so there's nothing to reimburse.
            </p>
          ) : (
            <>
              <ul className="clean">
                {v.reimbursements.map((r) => (
                  <li key={r.id}>
                    <span>
                      {shortDate(r.date)} · {SOURCE_LABELS[r.source]}
                      {r.pending ? " (pending)" : ""}
                    </span>
                    <span>{money(r.amount)}</span>
                  </li>
                ))}
                <li>
                  <span className="muted">Remaining reimbursable</span>
                  <span>{money(left)}</span>
                </li>
              </ul>
              {!open ? (
                <button
                  type="button"
                  className="btn ghost"
                  style={{ marginTop: 10 }}
                  disabled={left === 0}
                  onClick={() => setOpen(true)}
                >
                  + Record reimbursement
                </button>
              ) : (
                <div>
                  <div className="form">
                    <label>
                      Date
                      <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
                    </label>
                    <label>
                      From
                      <select
                        value={source}
                        onChange={(e) => setSource(e.target.value as ReimbursementSource)}
                      >
                        {(["HSA", "FSA", "Insurance"] as const).map((s) => (
                          <option key={s} value={s}>
                            {SOURCE_LABELS[s]}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label>
                      Amount
                      <input
                        inputMode="decimal"
                        placeholder={money(left)}
                        value={amount}
                        onChange={(e) => setAmount(e.target.value)}
                      />
                    </label>
                  </div>
                  {(error || save.error) && <p className="err">{error || save.error}</p>}
                  <div className="toolbar" style={{ marginTop: 10 }}>
                    <button type="button" className="btn ghost" onClick={() => setOpen(false)}>
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="btn"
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
                          () => {
                            setAmount("");
                            setOpen(false);
                          },
                        )
                      }
                    >
                      Save reimbursement
                    </button>
                  </div>
                </div>
              )}
            </>
          )}
        </div>
      </div>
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
    </div>
  );
}

/** The EOB walkthrough, behind a button so the detail stays short. */
function EobSteps({ figures }: { figures: Parameters<typeof EobWalkthrough>[0]["figures"] }) {
  const [open, setOpen] = useState(false);
  return (
    <div style={{ marginTop: 14 }}>
      <button
        type="button"
        className="btn ghost"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        {open ? "Hide the EOB steps" : "Read this EOB step by step"}
      </button>
      {open && (
        <div style={{ marginTop: 10, maxWidth: 560 }}>
          <EobWalkthrough figures={figures} />
        </div>
      )}
    </div>
  );
}

const CLAIM_STATUSES: Claim["status"][] = [
  "not_submitted",
  "submitted",
  "processed",
  "denied",
  "appealed",
];

/** The claim to the plan: inferred until someone records it, then as recorded. */
function ClaimPanel({ expense: v, actions }: { expense: Expense; actions: Actions }) {
  const [open, setOpen] = useState(false);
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
  if (v.coverage !== "Covered") return null;
  const set = (k: keyof Claim) => (e: { target: { value: string } }) =>
    setC({ ...c, [k]: e.target.value || (k.endsWith("On") ? null : "") });

  return (
    <div style={{ margin: "8px 0 12px" }}>
      <div className="toolbar">
        <span className="grow">
          Claim:{" "}
          <Chip tone={CLAIM_LABELS[v.lifecycle.claim][1]}>
            {CLAIM_LABELS[v.lifecycle.claim][0]}
          </Chip>
          {v.claim?.claimNumber && <span className="muted"> · {v.claim.claimNumber}</span>}
          {!v.claim && <span className="muted"> · inferred, not recorded</span>}
          {v.lifecycle.due && <span className="muted"> · due {shortDate(v.lifecycle.due)}</span>}
        </span>
        {!open && (
          <button type="button" className="btn ghost" onClick={() => setOpen(true)}>
            {v.claim ? "Edit claim" : "Record claim"}
          </button>
        )}
      </div>
      {open && (
        <>
          <div className="form">
            <label>
              Status
              <select value={c.status} onChange={set("status")}>
                {CLAIM_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {CLAIM_LABELS[s][0]}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Claim number
              <input value={c.claimNumber} onChange={set("claimNumber")} />
            </label>
            <label>
              Filed by
              <select value={c.filedBy} onChange={set("filedBy")}>
                <option value="provider">Provider</option>
                <option value="member">Member</option>
              </select>
            </label>
            <label>
              Submitted on
              <input type="date" value={c.submittedOn ?? ""} onChange={set("submittedOn")} />
            </label>
            <label>
              Processed on
              <input type="date" value={c.processedOn ?? ""} onChange={set("processedOn")} />
            </label>
            {c.status === "denied" && (
              <label>
                Denial reason
                <input value={c.denialReason} onChange={set("denialReason")} />
              </label>
            )}
          </div>
          {save.error && <p className="err">{save.error}</p>}
          <div className="toolbar" style={{ marginTop: 10 }}>
            {v.claim && (
              <button
                type="button"
                className="btn ghost"
                disabled={save.busy}
                onClick={() =>
                  save.run(
                    () => actions.setClaim(v.id, null),
                    () => setOpen(false),
                  )
                }
              >
                Remove claim
              </button>
            )}
            <span className="grow" />
            <button type="button" className="btn ghost" onClick={() => setOpen(false)}>
              Cancel
            </button>
            <button
              type="button"
              className="btn"
              disabled={save.busy}
              onClick={() =>
                save.run(
                  () => actions.setClaim(v.id, c),
                  () => setOpen(false),
                )
              }
            >
              Save claim
            </button>
          </div>
        </>
      )}
    </div>
  );
}
