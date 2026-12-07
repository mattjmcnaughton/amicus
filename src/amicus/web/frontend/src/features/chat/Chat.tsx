import { useState } from "react";
import { Soon } from "../../ui";

export type ProposalState = "pending" | "confirmed" | "discarded";

interface Props {
  /** State of the EOB proposal in the demo conversation. */
  proposal?: ProposalState;
  attachOpen?: boolean;
  onConfirm?: () => void;
  onDiscard?: () => void;
}

const conversations = [
  "Casey's counseling EOB",
  "Robin's dermatology bill",
  "What can I reimburse from the HSA?",
  "Jordan's PT sessions",
];

// The stub model's canned reply; the real one comes from OpenRouter with zero data retention.
const stubReply =
  "(Stub model) In the app this reply comes from your chosen model. Nothing is saved until you confirm a proposal.";

export function Chat({
  proposal: initial = "pending",
  attachOpen = false,
  onConfirm,
  onDiscard,
}: Props) {
  const [proposal, setProposal] = useState<ProposalState>(initial);
  const [attach, setAttach] = useState(attachOpen);
  const [draft, setDraft] = useState("");
  const [extra, setExtra] = useState<{ me: string; ai: string }[]>([]);

  const send = (text: string) => {
    if (!text.trim()) return;
    setExtra((x) => [...x, { me: text.trim(), ai: stubReply }]);
    setDraft("");
  };

  return (
    <div className="chatwrap">
      <aside className="convs card">
        <div className="toolbar" style={{ marginBottom: 8 }}>
          <b className="grow">Conversations</b>
          <button type="button" className="btn ghost" style={{ padding: "3px 9px" }}>
            + New
          </button>
        </div>
        <ul>
          {conversations.map((c, i) => (
            <li key={c} className={i === 0 ? "on" : ""}>
              {c}
            </li>
          ))}
        </ul>
      </aside>
      <div className="chat">
        <div className="msg me">
          Here's the dermatology bill for Robin.
          <br />
          <span className="file">
            📄 <b>willowbrook-bill.pdf</b> · 1 page
          </span>
        </div>
        <div className="msg ai">
          This is an itemized bill from <b>Willowbrook Dermatology</b> for Robin's visit on Nov 24:
          an office visit and a skin biopsy. Insurance already paid its share, and the $105.00 left
          was paid by card the same day, so nothing more is owed.
          <div className="prop done">
            <h3>New visit · saved to the log ✓</h3>
            <div className="kv">
              <div>Date</div>
              <div>Nov 24, 2026</div>
              <div>Person · provider</div>
              <div>Robin · Willowbrook Dermatology</div>
              <div>You paid</div>
              <div>$105.00 by card</div>
            </div>
          </div>
        </div>
        <div className="msg me">
          And this came in for Casey's counseling session in September.
          <br />
          <span className="file">
            📄 <b>eob-harborline.pdf</b> · 2 pages
          </span>
        </div>
        <div className="msg ai">
          <b>What this says:</b> this is an Explanation of Benefits from{" "}
          <b>Example Mutual Health</b>, not a bill. Harborline Counseling is out of network. The
          plan allowed <b>$150.00</b> of the $180.00 charge and paid 60% of that, <b>$90.00</b>, by
          check to Casey. The rest, $90.00, is yours, and you already paid it by card in September.
          You don't owe Harborline anything more.
          <p>
            It matches the <b>Sep 03 Harborline visit</b> in your log, which is waiting for this
            EOB.
          </p>
          <div
            className={`prop${proposal === "pending" ? "" : proposal === "confirmed" ? " done" : " discarded"}`}
          >
            <h3>
              {proposal === "pending" && "Proposed changes · check before saving"}
              {proposal === "confirmed" && "Saved to the log ✓"}
              {proposal === "discarded" && "Discarded · nothing was saved"}
            </h3>
            <div className="kv">
              <div>Attach to</div>
              <div>Sep 03 · Casey · Harborline Counseling</div>
              <div>Network</div>
              <div>Out-of-network</div>
              <div>Billed · allowed</div>
              <div>$180.00 · $150.00</div>
              <div>New reimbursement</div>
              <div>Insurance, $90.00, check to Casey, pending deposit</div>
              <div>HSA reimbursable</div>
              <div>$90.00 (your share), once you confirm it's eligible</div>
              <div>Document</div>
              <div>eob-harborline.pdf, type EOB</div>
            </div>
            {proposal === "pending" && (
              <div className="toolbar" style={{ marginTop: 10 }}>
                <span className="grow muted" style={{ fontSize: 12 }}>
                  Read by openai/gpt-6-luna via OpenRouter, zero data retention, your key
                </span>
                <button type="button" className="btn ghost">
                  Edit
                </button>
                <button
                  type="button"
                  className="btn ghost"
                  onClick={() => {
                    setProposal("discarded");
                    onDiscard?.();
                  }}
                >
                  Discard
                </button>
                <button
                  type="button"
                  className="btn"
                  onClick={() => {
                    setProposal("confirmed");
                    onConfirm?.();
                  }}
                >
                  Confirm
                </button>
              </div>
            )}
          </div>
        </div>
        {extra.map((m, i) => (
          // biome-ignore lint/suspicious/noArrayIndexKey: append-only mock transcript.
          <div key={i} style={{ display: "contents" }}>
            <div className="msg me">{m.me}</div>
            <div className="msg ai muted">{m.ai}</div>
          </div>
        ))}
        <div className="hints">
          <button
            type="button"
            onClick={() => send("What can I reimburse from the HSA right now?")}
          >
            What can I reimburse from the HSA right now?
          </button>
          <button type="button" onClick={() => send("Which visits are missing a receipt?")}>
            Which visits are missing a receipt?
          </button>
          <button type="button" className="soon-item" disabled>
            Draft an appeal for a denial <Soon />
          </button>
          <button type="button" className="soon-item" disabled>
            File an out-of-network claim <Soon />
          </button>
        </div>
        <div className="composer">
          {attach && (
            <div className="attach">
              <button type="button" onClick={() => setAttach(false)}>
                📄 Bill, receipt or EOB (PDF or photo)
              </button>
              <button type="button" className="soon-item" disabled>
                📘 Benefits summary or plan document <Soon label="coming soon" />
              </button>
              <button type="button" className="soon-item" disabled>
                ✉️ Forward by email to your Amicus address <Soon label="coming soon" />
              </button>
              <button type="button" className="soon-item" disabled>
                ✍️ Denial letter, to start an appeal <Soon label="coming soon" />
              </button>
            </div>
          )}
          <button
            type="button"
            className="btn ghost"
            title="Attach"
            onClick={() => setAttach(!attach)}
          >
            ＋
          </button>
          <textarea
            aria-label="Message"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey) {
                e.preventDefault();
                send(draft);
              }
            }}
            placeholder="Ask about a bill, log a visit (“Jordan saw Dr. Example today, paid $40 cash”), or attach a file…"
          />
          <button type="button" className="btn" onClick={() => send(draft)}>
            Send
          </button>
        </div>
      </div>
    </div>
  );
}
