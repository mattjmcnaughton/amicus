import { useState } from "react";
import { Chip, Soon, StatusChip } from "../../ui";
import type { Actions } from "../actions";
import type { Coverage } from "../chat/types";
import { CoverageCards } from "../plans/CoverageCards";
import {
  type Filter,
  type Network,
  type PaidWith,
  type ReimbursementSource,
  type Visit,
  type VisitInput,
  matches,
  money,
  parseMoney,
  reimbursed,
  remaining,
  shortDate,
  status,
  totals,
} from "../domain";

interface Props {
  visits: Visit[];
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
  visits,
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
  const t = totals(visits);
  const shown = visits.filter(
    (v) => matches(v, filter) && (person === "all" || v.person === person),
  );
  const selected = visits.find((v) => v.id === sel);
  const plural = (n: number) => `${n} visit${n === 1 ? "" : "s"}`;

  const cards: { f: Filter; label: string; value: string; note: string }[] = [
    {
      f: "all",
      label: "You paid",
      value: money(t.paid),
      note: `${plural(t.count("all"))} · ${money(t.reimbursed)} reimbursed`,
    },
    {
      f: "hsa",
      label: "HSA reimbursable now",
      value: money(t.hsa),
      note: "documented, eligible, not yet reimbursed",
    },
    { f: "eob", label: "Waiting for EOB", value: money(t.eob), note: plural(t.count("eob")) },
    {
      f: "missing",
      label: "Missing receipt",
      value: money(t.missing),
      note: plural(t.count("missing")),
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
          + Add visit
        </button>
      </div>
      <p className="sub">
        Every visit and health expense, including self-paid ones. Reimbursements are linked records
        under each visit.
      </p>
      {adding && (
        <VisitForm
          title="Add a visit"
          people={people}
          onCancel={() => setAdding(false)}
          onSave={(v) => actions.addVisit(v)}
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
        <select aria-label="Person" value={person} onChange={(e) => setPerson(e.target.value)}>
          <option value="all">All people</option>
          {people.map((p) => (
            <option key={p}>{p}</option>
          ))}
        </select>
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Date</th>
              <th>Person</th>
              <th>Provider</th>
              <th>Type</th>
              <th>Network</th>
              <th className="num">Billed</th>
              <th className="num">Insurance paid</th>
              <th className="num">You paid</th>
              <th>Paid with</th>
              <th className="num">Reimbursed</th>
              <th>Docs</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {shown.map((v) => {
              const reimbursable = v.paidWith !== "HSA" && v.paidWith !== "FSA";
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
                  <td>{v.person}</td>
                  <td className="wrap">{v.provider}</td>
                  <td className="wrap">{v.type}</td>
                  <td>{v.network}</td>
                  <td className="num">{money(v.billed)}</td>
                  <td className={`num${v.insurancePaid === null ? " muted" : ""}`}>
                    {v.insurancePaid === null
                      ? v.network === "Self-pay"
                        ? "—"
                        : "Not known yet"
                      : money(v.insurancePaid)}
                  </td>
                  <td className="num">{money(v.youPaid)}</td>
                  <td>{v.paidWith}</td>
                  <td className="num">
                    {reimbursable ? (reimbursed(v) ? money(reimbursed(v)) : "—") : "n/a"}
                  </td>
                  <td className={v.documents.length ? "" : "muted"}>
                    {v.documents.length ? `📄 ${v.documents.length}` : "none"}
                  </td>
                  <td>
                    <StatusChip status={status(v)} />
                  </td>
                </tr>
              );
            })}
            {shown.length === 0 && (
              <tr>
                <td colSpan={12} className="muted">
                  {visits.length ? "No visits match this filter." : "No visits yet. Add one."}
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {selected && (
        <VisitDetail
          key={selected.id}
          visit={selected}
          people={people}
          actions={actions}
          onDeleted={() => setSel(undefined)}
        />
      )}
    </section>
  );
}

const NETWORKS: Network[] = ["In", "Out", "Self-pay", "Not covered"];
const PAID_WITH: PaidWith[] = ["Card", "Cash", "HSA", "FSA", "Insurance"];
const cents = (v: number | null) => (v === null ? "" : (v / 100).toFixed(2));

function VisitForm({
  title,
  people,
  initial,
  onSave,
  onSaved,
  onCancel,
}: {
  title: string;
  people: string[];
  initial?: VisitInput;
  onSave: (v: VisitInput) => Promise<void>;
  onSaved: () => void;
  onCancel: () => void;
}) {
  const [f, setF] = useState({
    date: initial?.date ?? today(),
    person: initial?.person ?? people[0] ?? "",
    provider: initial?.provider ?? "",
    type: initial?.type ?? "",
    network: initial?.network ?? ("In" as Network),
    billed: cents(initial?.billed ?? null),
    insurancePaid: cents(initial?.insurancePaid ?? null),
    youPaid: cents(initial?.youPaid ?? null),
    paidWith: initial?.paidWith ?? ("Card" as PaidWith),
    note: initial?.note ?? "",
  });
  const { error, busy, run } = useSubmit();
  const set = (k: keyof typeof f) => (e: { target: { value: string } }) =>
    setF({ ...f, [k]: e.target.value });
  const amount = (s: string) => (s.trim() === "" ? Number.NaN : parseMoney(s));
  const billed = amount(f.billed);
  const youPaid = amount(f.youPaid);
  const insurancePaid = f.insurancePaid.trim() === "" ? null : amount(f.insurancePaid);
  const invalid =
    !f.date || !f.person || !f.provider.trim() || !f.type.trim()
      ? "Fill in the date, person, provider and type."
      : [billed, youPaid].some((n) => Number.isNaN(n) || n < 0) ||
          (insurancePaid !== null && (Number.isNaN(insurancePaid) || insurancePaid < 0))
        ? "Enter amounts as dollars, such as 105.00. Leave insurance paid blank if not known."
        : "";

  return (
    <div className="card" style={{ marginBottom: 12 }}>
      <h2>{title}</h2>
      <div className="form">
        <label>
          Date
          <input type="date" value={f.date} onChange={set("date")} />
        </label>
        <label>
          Person
          <select value={f.person} onChange={set("person")}>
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
          Type
          <input value={f.type} placeholder="Specialist, Dental…" onChange={set("type")} />
        </label>
        <label>
          Network
          <select value={f.network} onChange={set("network")}>
            {NETWORKS.map((n) => (
              <option key={n}>{n}</option>
            ))}
          </select>
        </label>
        <label>
          Billed
          <input inputMode="decimal" value={f.billed} onChange={set("billed")} />
        </label>
        <label>
          Insurance paid
          <input
            inputMode="decimal"
            placeholder="Not known yet"
            value={f.insurancePaid}
            onChange={set("insurancePaid")}
          />
        </label>
        <label>
          You paid
          <input inputMode="decimal" value={f.youPaid} onChange={set("youPaid")} />
        </label>
        <label>
          Paid with
          <select value={f.paidWith} onChange={set("paidWith")}>
            {PAID_WITH.map((p) => (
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
                  person: f.person,
                  provider: f.provider.trim(),
                  type: f.type.trim(),
                  network: f.network,
                  billed,
                  insurancePaid,
                  youPaid,
                  paidWith: f.paidWith,
                  note: f.note,
                }),
              onSaved,
            )
          }
        >
          Save visit
        </button>
      </div>
    </div>
  );
}

function VisitDetail({
  visit: v,
  people,
  actions,
  onDeleted,
}: {
  visit: Visit;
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
        <VisitForm
          title={`Edit ${v.provider} · ${shortDate(v.date)}`}
          people={people}
          initial={v}
          onSave={(input) => actions.updateVisit(v.id, input)}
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
          {v.provider} · {shortDate(v.date)} · {v.person}
        </h2>
        <button type="button" className="btn ghost" onClick={() => setEditing(true)}>
          Edit
        </button>
        {confirmDelete ? (
          <button
            type="button"
            className="btn"
            disabled={del.busy}
            onClick={() => del.run(() => actions.deleteVisit(v.id), onDeleted)}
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
          <div>Billed / ins. paid</div>
          <div>
            {money(v.billed)} /{" "}
            {v.insurancePaid === null ? "not known yet" : money(v.insurancePaid)}
          </div>
          <div>You paid</div>
          <div>
            {money(v.youPaid)} by {v.paidWith.toLowerCase()}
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
          {v.paidWith === "HSA" || v.paidWith === "FSA" ? (
            <p className="muted">
              Paid directly from the {v.paidWith}, so there's nothing to reimburse.
            </p>
          ) : (
            <>
              <ul className="clean">
                {v.reimbursements.map((r) => (
                  <li key={r.id}>
                    <span>
                      {shortDate(r.date)} · {r.source}{" "}
                      {r.source === "Insurance" ? "payment" : "withdrawal"}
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
                        <option>HSA</option>
                        <option>FSA</option>
                        <option>Insurance</option>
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
    </div>
  );
}
