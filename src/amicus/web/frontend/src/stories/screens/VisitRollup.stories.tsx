import type { Meta, StoryObj } from "@storybook/react-vite";
import { Fragment, useState } from "react";
import { money } from "../../features/domain";
import { Chip, Frame } from "../../ui";

// Synthetic data only. Proposed, not built: a visit (encounter) rolls up the claims
// each provider sent for it, and each claim rolls up its service lines.

interface Line {
  code: string;
  service: string;
  billed: number;
  allowed: number;
  planPaid: number;
  you: number;
}
/** A payment: proof that money left your pocket. One may cover several claims. */
interface Payment {
  date: string;
  method: string;
  amount: number;
  /** Transaction or confirmation ID copied from the card statement or HSA portal. */
  confirmation: string;
  proof: string | null;
  /** Other claims the same payment covers, such as one HSA distribution for a visit. */
  alsoCovers?: number;
}
interface Claim {
  payments?: Payment[];
  provider: string;
  kind: string;
  network: string;
  claimNumber: string;
  status: [string, "ok" | "wait" | "miss" | "info" | "grey"];
  payment: [string, "ok" | "wait" | "miss" | "info" | "grey"];
  paid: number;
  lines: Line[];
}
interface Visit {
  id: string;
  date: string;
  patient: string;
  summary: string;
  next: string;
  claims: Claim[];
}

const visits: Visit[] = [
  {
    id: "visit-checkup",
    date: "Dec 18",
    patient: "Casey",
    summary: "Annual check-up, Willowbrook Family Medicine",
    next: "No claim or EOB yet. Usually the provider files it; check again after Jan 17, or mark it self-pay.",
    claims: [],
  },
  {
    id: "visit-er",
    date: "Nov 14",
    patient: "Robin",
    summary: "Emergency room visit, Example Parkway Hospital",
    next: "Pay Lakeside Emergency Physicians $96.00. The lab claim is still waiting for its EOB.",
    claims: [
      {
        provider: "Example Parkway Hospital",
        kind: "Facility",
        network: "In-network",
        claimNumber: "SYN-CLM-71001",
        status: ["Processed", "ok"],
        payment: ["Paid, confirmed", "ok"],
        payments: [
          {
            date: "Dec 01",
            method: "HSA",
            amount: 35000,
            confirmation: "SYN-HSA-40712",
            proof: "Receipt · PDF",
          },
        ],
        paid: 35000,
        lines: [
          {
            code: "0450",
            service: "Emergency room (revenue code)",
            billed: 182000,
            allowed: 96000,
            planPaid: 61000,
            you: 35000,
          },
        ],
      },
      {
        provider: "Lakeside Emergency Physicians",
        kind: "Professional",
        network: "In-network",
        claimNumber: "SYN-CLM-71002",
        status: ["Processed", "ok"],
        payment: ["Balance due $96.00", "miss"],
        paid: 0,
        lines: [
          {
            code: "99284",
            service: "ER visit, moderate complexity",
            billed: 64000,
            allowed: 31000,
            planPaid: 21500,
            you: 9500,
          },
          {
            code: "12002",
            service: "Simple wound repair",
            billed: 21000,
            allowed: 9000,
            planPaid: 8900,
            you: 100,
          },
        ],
      },
      {
        provider: "Cedar Labs",
        kind: "Lab",
        network: "In-network",
        claimNumber: "",
        status: ["Submitted", "wait"],
        payment: ["Wait for EOB", "grey"],
        paid: 0,
        lines: [],
      },
    ],
  },
  {
    id: "visit-pt",
    date: "Oct 21",
    patient: "Casey",
    summary: "Physical therapy, Fernwood Physical Therapy",
    next: "Submit the claim by Apr 19, 2027 (claim filing limit); Fernwood is out of network.",
    claims: [
      {
        provider: "Fernwood Physical Therapy",
        kind: "Professional",
        network: "Out-of-network",
        claimNumber: "",
        status: ["Not submitted", "miss"],
        payment: ["Paid, confirmed", "ok"],
        payments: [
          {
            date: "Oct 21",
            method: "Card",
            amount: 18000,
            confirmation: "SYN-TXN-88315",
            proof: "Receipt photo",
          },
        ],
        paid: 18000,
        lines: [],
      },
    ],
  },
  {
    id: "visit-derm",
    date: "Oct 02",
    patient: "Jordan",
    summary: "Specialist visit, Willowbrook Dermatology",
    next: "Add proof of the $60.00 card payment (receipt or transaction ID), then reimburse it from the HSA.",
    claims: [
      {
        provider: "Willowbrook Dermatology",
        kind: "Professional",
        network: "In-network",
        claimNumber: "SYN-CLM-64410",
        status: ["Processed", "ok"],
        payment: ["Paid, no proof yet", "wait"],
        payments: [{ date: "Oct 09", method: "Card", amount: 6000, confirmation: "", proof: null }],
        paid: 6000,
        lines: [
          {
            code: "99213",
            service: "Office visit, established patient",
            billed: 30000,
            allowed: 18000,
            planPaid: 12000,
            you: 6000,
          },
        ],
      },
    ],
  },
];

/** From an uploaded EOB, but no visit matched with confidence. */
interface Unmatched {
  claim: Claim;
  patient: string;
  date: string;
  reason: string;
  suggestions: string[];
}
const unmatched: Unmatched[] = [
  {
    patient: "Robin",
    date: "Nov 14",
    reason: "Same patient and date as the ER visit, but a provider not seen before.",
    suggestions: ["Nov 14 · Emergency room visit"],
    claim: {
      provider: "Northgate Radiology Group",
      kind: "Professional",
      network: "Out-of-network",
      claimNumber: "SYN-CLM-71044",
      status: ["Processed", "ok"],
      payment: ["Balance due $210.00", "miss"],
      paid: 0,
      lines: [
        {
          code: "71046",
          service: "Chest X-ray, 2 views",
          billed: 38000,
          allowed: 0,
          planPaid: 17000,
          you: 21000,
        },
      ],
    },
  },
];

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
const claimTotal = (c: Claim, k: keyof Omit<Line, "code" | "service">) =>
  sum(c.lines.map((l) => l[k]));
const visitTotal = (v: Visit, k: keyof Omit<Line, "code" | "service">) =>
  sum(v.claims.map((c) => claimTotal(c, k)));
const known = (c: Claim, n: number) => (c.lines.length ? money(n) : "Not known yet");

/** What each level is called. Matt chose to compare these before deciding. */
interface Terms {
  visit: string;
  claim: string;
  line: string;
  claimNumber: string;
}

const PEOPLE = ["Jordan", "Casey", "Robin"];
/** Per-person in-network deductible progress (synthetic), and the family total. */
const DEDUCTIBLE = { individual: 150000, family: 300000 };

function Rollup({ items, terms }: { items: Visit[]; terms: Terms }) {
  const [open, setOpen] = useState<Set<string>>(new Set(["visit-er", "visit-pt", "visit-derm"]));
  const [person, setPerson] = useState("all");
  const [query, setQuery] = useState("");
  const toggle = (id: string) =>
    setOpen((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  const q = query.trim().toLowerCase();
  const shown = items.filter(
    (v) =>
      (person === "all" || v.patient === person) &&
      (!q ||
        v.claims.some(
          (c) => c.claimNumber.toLowerCase().includes(q) || c.provider.toLowerCase().includes(q),
        )),
  );
  const applied = (p: string) =>
    sum(items.filter((v) => v.patient === p).map((v) => visitTotal(v, "you")));
  return (
    <section>
      <h1>Log</h1>
      <p className="sub">
        Proposed: {terms.visit.toLowerCase()} → {terms.claim.toLowerCase()} →{" "}
        {terms.line.toLowerCase()}.
      </p>
      <div className="summary">
        {PEOPLE.map((p) => (
          <button
            key={p}
            type="button"
            className={person === p ? "on" : ""}
            onClick={() => setPerson(person === p ? "all" : p)}
          >
            <div className="lbl">{p}</div>
            <div className="big">{money(applied(p))}</div>
            <div className="lbl">
              you owe · deductible {money(Math.min(applied(p), DEDUCTIBLE.individual))} of{" "}
              {money(DEDUCTIBLE.individual)}
            </div>
          </button>
        ))}
        <button
          type="button"
          className={person === "all" ? "on" : ""}
          onClick={() => setPerson("all")}
        >
          <div className="lbl">Family</div>
          <div className="big">{money(sum(PEOPLE.map(applied)))}</div>
          <div className="lbl">
            you owe · deductible {money(Math.min(sum(PEOPLE.map(applied)), DEDUCTIBLE.family))} of{" "}
            {money(DEDUCTIBLE.family)}
          </div>
        </button>
      </div>
      <div className="toolbar" style={{ marginBottom: 10 }}>
        <input
          aria-label={`Search by ${terms.claimNumber.toLowerCase()} or provider`}
          placeholder={`Search ${terms.claimNumber.toLowerCase()} or provider`}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          style={{ minWidth: 280 }}
        />
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Date of service</th>
              <th>Patient</th>
              <th>
                {terms.visit}, {terms.claim.toLowerCase()} or {terms.line.toLowerCase()}
              </th>
              <th className="num">Billed amount</th>
              <th className="num">Allowed amount</th>
              <th className="num">Plan paid</th>
              <th className="num">Patient responsibility</th>
              <th className="num">Amount paid</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {!q && person === "all" && (
              <tr>
                <td colSpan={9} className="lbl" style={{ fontWeight: 600 }}>
                  Needs a {terms.visit.toLowerCase()} · from an EOB, not linked yet
                </td>
              </tr>
            )}
            {!q &&
              person === "all" &&
              unmatched.map((u) => (
                <Fragment key={u.claim.claimNumber}>
                  <tr>
                    <td>{u.date}</td>
                    <td>{u.patient}</td>
                    <td className="wrap">
                      {u.reason}
                      <div className="toolbar" style={{ marginTop: 4 }}>
                        {u.suggestions.map((sug) => (
                          <button key={sug} type="button" className="btn ghost">
                            Link to {sug}
                          </button>
                        ))}
                        <button type="button" className="btn ghost">
                          New {terms.visit.toLowerCase()}
                        </button>
                      </div>
                    </td>
                    <td colSpan={6} />
                  </tr>
                  <ClaimRows c={u.claim} terms={terms} />
                </Fragment>
              ))}
            {shown.map((v) => (
              <VisitRows
                key={v.id}
                v={v}
                terms={terms}
                open={open.has(v.id) || !!q}
                onToggle={() => toggle(v.id)}
              />
            ))}
            {shown.length === 0 && (
              <tr>
                <td colSpan={9} className="muted">
                  Nothing matches.
                </td>
              </tr>
            )}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function VisitRows({
  v,
  terms,
  open,
  onToggle,
}: {
  v: Visit;
  terms: Terms;
  open: boolean;
  onToggle: () => void;
}) {
  const processed = v.claims.filter((c) => c.status[0] === "Processed").length;
  const plural = (n: number) => `${n} ${terms.claim.toLowerCase()}${n === 1 ? "" : "s"}`;
  return (
    <>
      <tr
        className="row"
        tabIndex={0}
        onClick={onToggle}
        onKeyDown={(e) => {
          if (e.key === "Enter" || e.key === " ") {
            e.preventDefault();
            onToggle();
          }
        }}
        style={{ fontWeight: 600 }}
      >
        <td>
          {open ? "▾" : "▸"} {v.date}
        </td>
        <td>{v.patient}</td>
        <td className="wrap">
          {v.summary}
          <div className="lbl">
            {plural(v.claims.length)} · {v.next}
          </div>
        </td>
        <td className="num">{money(visitTotal(v, "billed"))}</td>
        <td className="num">{money(visitTotal(v, "allowed"))}</td>
        <td className="num">{money(visitTotal(v, "planPaid"))}</td>
        <td className="num">{money(visitTotal(v, "you"))}</td>
        <td className="num">{money(sum(v.claims.map((c) => c.paid)))}</td>
        <td>
          {v.claims.length ? (
            <Chip tone={processed === v.claims.length ? "ok" : "wait"}>
              {processed} of {v.claims.length} processed
            </Chip>
          ) : (
            <Chip tone="wait">No EOB yet</Chip>
          )}
        </td>
      </tr>
      {open && v.claims.map((c) => <ClaimRows key={c.provider} c={c} terms={terms} />)}
    </>
  );
}

function ClaimNumber({ value, label }: { value: string; label: string }) {
  const [copied, setCopied] = useState(false);
  if (!value) return <span className="muted">{label}: add from the EOB</span>;
  return (
    <span>
      {label}: <code style={{ fontWeight: 600 }}>{value}</code>{" "}
      <button
        type="button"
        className="linkish"
        onClick={async () => {
          await navigator.clipboard?.writeText(value);
          setCopied(true);
        }}
      >
        {copied ? "Copied" : "Copy"}
      </button>
    </span>
  );
}

function ClaimRows({ c, terms }: { c: Claim; terms: Terms }) {
  return (
    <>
      <tr>
        <td />
        <td />
        <td className="wrap" style={{ paddingLeft: 24 }}>
          {c.provider}
          <div className="lbl">
            {c.kind} {terms.claim.toLowerCase()} · {c.network}
          </div>
          <div className="lbl">
            <ClaimNumber value={c.claimNumber} label={terms.claimNumber} />
          </div>
        </td>
        <td className="num">{known(c, claimTotal(c, "billed"))}</td>
        <td className="num">{known(c, claimTotal(c, "allowed"))}</td>
        <td className="num">{known(c, claimTotal(c, "planPaid"))}</td>
        <td className="num">{known(c, claimTotal(c, "you"))}</td>
        <td className="num">{money(c.paid)}</td>
        <td>
          <Chip tone={c.status[1]}>{c.status[0]}</Chip>{" "}
          <Chip tone={c.payment[1]}>{c.payment[0]}</Chip>
        </td>
      </tr>
      {c.lines.map((l) => (
        <tr key={l.code} className="muted">
          <td />
          <td />
          <td className="wrap" style={{ paddingLeft: 48 }}>
            {l.code} · {l.service}
          </td>
          <td className="num">{money(l.billed)}</td>
          <td className="num">{money(l.allowed)}</td>
          <td className="num">{money(l.planPaid)}</td>
          <td className="num">{money(l.you)}</td>
          <td />
          <td />
        </tr>
      ))}
      {c.payments?.map((pay) => (
        <tr key={`${pay.date}-${pay.amount}`}>
          <td />
          <td />
          <td className="wrap" style={{ paddingLeft: 48 }}>
            Payment · {pay.date} · {pay.method}
            {pay.confirmation && (
              <>
                {" "}
                · <code>{pay.confirmation}</code>
              </>
            )}
            {pay.alsoCovers ? ` · covers ${pay.alsoCovers + 1} claims` : ""}
          </td>
          <td />
          <td />
          <td />
          <td />
          <td className="num">{money(pay.amount)}</td>
          <td>
            {pay.proof ? <Chip tone="ok">{pay.proof}</Chip> : <Chip tone="miss">No proof yet</Chip>}
          </td>
        </tr>
      ))}
    </>
  );
}

const meta = {
  title: "Proposed/Visit Rollup",
  component: Rollup,
  decorators: [
    (Story) => (
      <Frame>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: {
    items: visits,
    terms: { visit: "Visit", claim: "Claim", line: "Service", claimNumber: "Claim number" },
  },
} satisfies Meta<typeof Rollup>;
export default meta;
type Story = StoryObj<typeof meta>;

/** Recommended: the words on an EOB and in the insurer's portal. */
export const VisitClaimService: Story = {};
/** The clinical and X12 words: accurate, but the insurer's portal rarely says "encounter". */
export const EncounterClaimLineItem: Story = {
  args: {
    terms: {
      visit: "Encounter",
      claim: "Claim",
      line: "Line item",
      claimNumber: "Claim number",
    },
  },
};
/** Plain words: friendly, but "bill" blurs a provider's statement with the claim to the plan. */
export const AppointmentBillCharge: Story = {
  args: {
    terms: {
      visit: "Appointment",
      claim: "Bill",
      line: "Charge",
      claimNumber: "Claim number",
    },
  },
};
