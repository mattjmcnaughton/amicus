import type { Meta, StoryObj } from "@storybook/react-vite";
import { Frame } from "../../ui";
import { type LifecycleRow, lifecycleRows } from "../mocks/fixtures";

/**
 * Proposed, not built: every expense answers three questions at a glance. Has insurance processed
 * it (claim status)? Do I still owe anything (payment status)? Should I submit it for reimbursement
 * (reimbursement status)? Each row ends with the one thing to do next.
 */
function LifecycleLog({ rows }: { rows: LifecycleRow[] }) {
  const count = (pick: (r: LifecycleRow) => boolean) => rows.filter(pick).length;
  const cards = [
    {
      label: "Waiting on insurance",
      n: count((r) => /Submitted|Not submitted|Denied/.test(r.claim[0])),
      note: "not processed, not submitted, or denied",
    },
    {
      label: "You owe",
      n: count((r) => /Balance due|Check before/.test(r.payment[0])),
      note: "patient responsibility not yet paid",
    },
    {
      label: "Ready to reimburse",
      n: count((r) => r.reimbursement[0] === "Ready to submit"),
      note: "paid, eligible and documented",
    },
    {
      label: "Missing documents",
      n: count((r) => r.reimbursement[0].startsWith("Missing")),
      note: "itemized receipt or EOB needed",
    },
  ];
  return (
    <section>
      <h1>Log</h1>
      <p className="sub">Proposed: claim, payment and reimbursement status for every expense.</p>
      <div className="summary">
        {cards.map((c) => (
          <button key={c.label} type="button">
            <div className="lbl">{c.label}</div>
            <div className="big">{c.n}</div>
            <div className="lbl">{c.note}</div>
          </button>
        ))}
      </div>
      <div className="tablewrap">
        <table>
          <thead>
            <tr>
              <th>Date of service</th>
              <th>Patient</th>
              <th>Provider and service</th>
              <th>Claim</th>
              <th>Payment</th>
              <th>Reimbursement</th>
              <th>Next step</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <td>{r.date}</td>
                <td>{r.patient}</td>
                <td className="wrap">
                  {r.provider}
                  <div className="lbl">{r.service}</div>
                </td>
                {[r.claim, r.payment, r.reimbursement].map(([text, tone]) => (
                  <td key={text}>
                    <span className={`chip ${tone}`}>{text}</span>
                  </td>
                ))}
                <td className="wrap">{r.next}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}

const meta = {
  title: "Proposed/Expense Lifecycle",
  component: LifecycleLog,
  decorators: [
    (Story) => (
      <Frame>
        <main>
          <Story />
        </main>
      </Frame>
    ),
  ],
  args: { rows: lifecycleRows },
} satisfies Meta<typeof LifecycleLog>;
export default meta;

export const ThreeQuestions: StoryObj<typeof meta> = {};
