import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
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
interface Claim {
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
        payment: ["Paid", "ok"],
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
    id: "visit-derm",
    date: "Oct 02",
    patient: "Jordan",
    summary: "Specialist visit, Willowbrook Dermatology",
    next: "Reimburse $60.00 from the HSA.",
    claims: [
      {
        provider: "Willowbrook Dermatology",
        kind: "Professional",
        network: "In-network",
        claimNumber: "SYN-CLM-64410",
        status: ["Processed", "ok"],
        payment: ["Paid", "ok"],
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

const sum = (xs: number[]) => xs.reduce((a, b) => a + b, 0);
const claimTotal = (c: Claim, k: keyof Omit<Line, "code" | "service">) =>
  sum(c.lines.map((l) => l[k]));
const visitTotal = (v: Visit, k: keyof Omit<Line, "code" | "service">) =>
  sum(v.claims.map((c) => claimTotal(c, k)));
const known = (c: Claim, n: number) => (c.lines.length ? money(n) : "Not known yet");

function Rollup({ items }: { items: Visit[] }) {
  const [open, setOpen] = useState<Set<string>>(new Set(["visit-er"]));
  const toggle = (id: string) =>
    setOpen((s) => {
      const next = new Set(s);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  return (
    <section>
      <h1>Log</h1>
      <p className="sub">
        Proposed: each visit rolls up the claims its providers sent, and each claim its service
        lines.
      </p>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Date of service</th>
              <th>Patient</th>
              <th>Visit, claim or service line</th>
              <th className="num">Billed amount</th>
              <th className="num">Allowed amount</th>
              <th className="num">Plan paid</th>
              <th className="num">Patient responsibility</th>
              <th className="num">Amount paid</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {items.map((v) => (
              <VisitRows key={v.id} v={v} open={open.has(v.id)} onToggle={() => toggle(v.id)} />
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function VisitRows({ v, open, onToggle }: { v: Visit; open: boolean; onToggle: () => void }) {
  const processed = v.claims.filter((c) => c.status[0] === "Processed").length;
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
            {v.claims.length} claim{v.claims.length === 1 ? "" : "s"} · {v.next}
          </div>
        </td>
        <td className="num">{money(visitTotal(v, "billed"))}</td>
        <td className="num">{money(visitTotal(v, "allowed"))}</td>
        <td className="num">{money(visitTotal(v, "planPaid"))}</td>
        <td className="num">{money(visitTotal(v, "you"))}</td>
        <td className="num">{money(sum(v.claims.map((c) => c.paid)))}</td>
        <td>
          <Chip tone={processed === v.claims.length ? "ok" : "wait"}>
            {processed} of {v.claims.length} processed
          </Chip>
        </td>
      </tr>
      {open && v.claims.map((c) => <ClaimRows key={c.provider} c={c} />)}
    </>
  );
}

function ClaimRows({ c }: { c: Claim }) {
  return (
    <>
      <tr>
        <td />
        <td />
        <td className="wrap" style={{ paddingLeft: 24 }}>
          {c.provider}
          <div className="lbl">
            {c.kind} claim · {c.network}
            {c.claimNumber ? ` · ${c.claimNumber}` : ""}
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
  args: { items: visits },
} satisfies Meta<typeof Rollup>;
export default meta;

export const VisitsClaimsAndServiceLines: StoryObj<typeof meta> = {};
