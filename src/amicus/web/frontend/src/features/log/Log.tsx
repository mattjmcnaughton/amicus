import { useState } from "react";
import { Chip, Soon, StatusChip } from "../../ui";
import {
  type Filter,
  type ReimbursementSource,
  type Visit,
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
  filter?: Filter;
  selectedId?: string;
  onChange?: (visits: Visit[]) => void;
  onAddFromDocument?: () => void;
}

export function Log({
  visits: initial,
  people,
  filter: f0 = "all",
  selectedId,
  onChange,
  onAddFromDocument,
}: Props) {
  // Controlled when the parent passes onChange (the Shell); otherwise the story owns the rows.
  const [local, setVisits] = useState(initial);
  const visits = onChange ? initial : local;
  const [filter, setFilter] = useState<Filter>(f0);
  const [person, setPerson] = useState("all");
  const [sel, setSel] = useState<string | undefined>(selectedId);
  const t = totals(visits);
  const shown = visits.filter(
    (v) => matches(v, filter) && (person === "all" || v.person === person),
  );
  const selected = visits.find((v) => v.id === sel);

  const update = (next: Visit[]) => {
    setVisits(next);
    onChange?.(next);
  };

  const cards: { f: Filter; label: string; value: string; note: string }[] = [
    {
      f: "all",
      label: "You paid, 2026",
      value: money(t.paid),
      note: `${t.count("all")} visits · ${money(t.reimbursed)} reimbursed`,
    },
    {
      f: "hsa",
      label: "HSA reimbursable now",
      value: money(t.hsa),
      note: "documented, eligible, not yet reimbursed",
    },
    {
      f: "eob",
      label: "Waiting for EOB",
      value: money(t.eob),
      note: `${t.count("eob")} visit${t.count("eob") === 1 ? "" : "s"}`,
    },
    {
      f: "missing",
      label: "Missing receipt",
      value: money(t.missing),
      note: `${t.count("missing")} visit${t.count("missing") === 1 ? "" : "s"}`,
    },
  ];

  return (
    <section>
      <div className="toolbar" style={{ marginBottom: 6 }}>
        <h1 className="grow">Log</h1>
        <button type="button" className="btn soon-item" disabled>
          Export for HSA <Soon />
        </button>
        <button type="button" className="btn ghost" onClick={onAddFromDocument}>
          Add from a document
        </button>
        <button type="button" className="btn">
          + Add visit
        </button>
      </div>
      <p className="sub">
        Every visit and health expense, including self-paid ones. Reimbursements are linked records
        under each visit.
      </p>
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
        <select aria-label="Year">
          <option>2026</option>
          <option>2025</option>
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
              return (
                <tr
                  key={v.id}
                  className={`row${sel === v.id ? " sel" : ""}`}
                  tabIndex={0}
                  onClick={() => setSel(sel === v.id ? undefined : v.id)}
                  onKeyDown={(e) => {
                    if (e.key === "Enter" || e.key === " ") {
                      e.preventDefault();
                      setSel(sel === v.id ? undefined : v.id);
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
                  No visits match this filter.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
      {selected && (
        <VisitDetail
          visit={selected}
          onAdd={(r) =>
            update(
              visits.map((v) =>
                v.id === selected.id ? { ...v, reimbursements: [...v.reimbursements, r] } : v,
              ),
            )
          }
        />
      )}
    </section>
  );
}

function VisitDetail({
  visit: v,
  onAdd,
}: { visit: Visit; onAdd: (r: Visit["reimbursements"][number]) => void }) {
  const [open, setOpen] = useState(false);
  const [date, setDate] = useState("2026-12-07");
  const [source, setSource] = useState<ReimbursementSource>("HSA");
  const [amount, setAmount] = useState("");
  const left = remaining(v);
  const cents = parseMoney(amount);
  const error = !amount
    ? ""
    : Number.isNaN(cents) || cents <= 0
      ? "Enter an amount above zero."
      : cents > left
        ? `You can't reimburse more than you paid. At most ${money(left)} remains.`
        : "";

  return (
    <div className="card" style={{ marginTop: 14 }}>
      <h2>
        {v.provider} · {shortDate(v.date)} · {v.person}
      </h2>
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
                  {error && <p className="err">{error}</p>}
                  <div className="toolbar" style={{ marginTop: 10 }}>
                    <button type="button" className="btn ghost" onClick={() => setOpen(false)}>
                      Cancel
                    </button>
                    <button
                      type="button"
                      className="btn"
                      disabled={!amount || !!error}
                      onClick={() => {
                        onAdd({ id: `r-${Date.now()}`, date, source, amount: cents });
                        setAmount("");
                        setOpen(false);
                      }}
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
