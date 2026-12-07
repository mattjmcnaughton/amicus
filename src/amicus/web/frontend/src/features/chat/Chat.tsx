import { useRef, useState } from "react";
import { Chip, Soon } from "../../ui";
import { money, shortDate } from "../domain";
import type { ChatActions, Conversation, ConversationSummary, Proposal, Provenance } from "./types";

interface Props {
  conversations: ConversationSummary[];
  conversation?: Conversation;
  onSelect: (id: string) => void;
  actions: ChatActions;
  /** Which model reads documents, shown on each proposal. */
  modelLabel: string;
  /** Opens a proposed plan's review screen. */
  onReviewPlan?: (planId: string) => void;
  attachOpen?: boolean;
}

const HINTS = [
  "How close am I to my deductible?",
  "What will a specialist visit cost me?",
  "What will an MRI for $1,200 cost Robin?",
];

const LABELS: Record<string, string> = {
  date: "Date of service",
  patient: "Patient",
  provider: "Provider",
  type: "Service",
  category: "Category",
  network_status: "Network",
  coverage: "Coverage",
  billed_amount: "Billed amount",
  allowed_amount: "Allowed amount",
  plan_paid: "Plan paid",
  deductible_applied: "Applied to deductible",
  patient_responsibility: "Patient responsibility",
  amount_paid: "Amount paid",
  payment_method: "Payment method",
};
const MONEY = new Set([
  "billed_amount",
  "allowed_amount",
  "plan_paid",
  "deductible_applied",
  "patient_responsibility",
  "amount_paid",
]);
const TEXT = ["date", "patient", "provider", "type", "payment_method"];

function show(field: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "unknown";
  if (MONEY.has(field) && typeof value === "number") return money(value);
  if (field === "date" && typeof value === "string") return shortDate(value);
  return String(value).replace(/_/g, " ");
}

/** The source quote behind a value, so a person can check it before saving. */
export function Source({ p }: { p?: Provenance }) {
  if (!p) return null;
  const tone = p.status === "proposed" ? (p.confidence < 0.7 ? "wait" : "info") : "ok";
  return (
    <span className="source" title={p.quote}>
      <Chip tone={tone}>{p.status}</Chip>
      {p.page ? ` p.${p.page}` : ""}
      {p.quote && <q>{p.quote}</q>}
    </span>
  );
}

function ProposalCard({
  proposal,
  actions,
  modelLabel,
  onReviewPlan,
}: {
  proposal: Proposal;
  actions: ChatActions;
  modelLabel: string;
  onReviewPlan?: (planId: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [edits, setEdits] = useState<Record<string, unknown>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (write: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await write();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };
  const pending = proposal.status === "proposed";
  const state = pending ? "" : proposal.status === "confirmed" ? " done" : " discarded";

  if (proposal.kind === "plan") {
    return (
      <div className={`prop${state}`}>
        <h3>{pending ? "Proposed plan · review before confirming" : "Plan"}</h3>
        <p className="muted">
          Deductibles, out-of-pocket limits and cost sharing, each with the page it came from.
        </p>
        {proposal.plan_id && onReviewPlan && (
          <button
            type="button"
            className="btn"
            onClick={() => onReviewPlan(proposal.plan_id ?? "")}
          >
            Review plan
          </button>
        )}
      </div>
    );
  }

  const values = { ...proposal.payload, ...edits };
  const fields = Object.keys(LABELS).filter((f) => f in values || (editing && TEXT.includes(f)));
  const reimbursement = proposal.payload.reimbursement as
    | { source: string; amount: number; pending?: boolean }
    | undefined;
  return (
    <div className={`prop${state}`}>
      <h3>
        {pending &&
          (proposal.kind === "expense_update"
            ? "Proposed changes to a logged expense · check before saving"
            : "Proposed new expense · check before saving")}
        {proposal.status === "confirmed" && "Saved to the Log ✓"}
        {proposal.status === "discarded" && "Discarded · nothing was saved"}
      </h3>
      <div className="kv">
        {fields.map((f) => (
          <div key={f} style={{ display: "contents" }}>
            <div>{LABELS[f]}</div>
            <div>
              {editing && TEXT.includes(f) ? (
                <input
                  aria-label={LABELS[f]}
                  value={String(values[f] ?? "")}
                  onChange={(e) => setEdits({ ...edits, [f]: e.target.value })}
                />
              ) : (
                show(f, values[f])
              )}{" "}
              {!editing && <Source p={proposal.provenance[f]} />}
            </div>
          </div>
        ))}
        {reimbursement && (
          <>
            <div>New reimbursement</div>
            <div>
              {reimbursement.source.toUpperCase()} {money(reimbursement.amount)}
              {reimbursement.pending !== false && ", pending"}
            </div>
          </>
        )}
      </div>
      {pending && (
        <div className="toolbar" style={{ marginTop: 10 }}>
          <span className="grow muted" style={{ fontSize: 12 }}>
            Read by {modelLabel}
          </span>
          <button type="button" className="btn ghost" onClick={() => setEditing(!editing)}>
            {editing ? "Done editing" : "Edit"}
          </button>
          <button
            type="button"
            className="btn ghost"
            disabled={busy}
            onClick={() => run(() => actions.discard(proposal.id))}
          >
            Discard
          </button>
          <button
            type="button"
            className="btn"
            disabled={busy}
            onClick={() => run(() => actions.confirm(proposal.id, edits))}
          >
            Confirm
          </button>
        </div>
      )}
      {error && <p className="err">{error}</p>}
    </div>
  );
}

export function Chat({
  conversations,
  conversation,
  onSelect,
  actions,
  modelLabel,
  onReviewPlan,
  attachOpen = false,
}: Props) {
  const [attach, setAttach] = useState(attachOpen);
  const [draft, setDraft] = useState("");
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const picker = useRef<HTMLInputElement>(null);

  const send = async (text: string, f = file) => {
    if (!text.trim() && !f) return;
    setBusy(true);
    setError("");
    try {
      const id = conversation?.id ?? (await actions.newConversation());
      if (!conversation) onSelect(id);
      await actions.send(id, text.trim(), f);
      setDraft("");
      setFile(undefined);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="chatwrap">
      <aside className="convs card">
        <div className="toolbar" style={{ marginBottom: 8 }}>
          <b className="grow">Conversations</b>
          <button
            type="button"
            className="btn ghost"
            style={{ padding: "3px 9px" }}
            onClick={async () => onSelect(await actions.newConversation())}
          >
            + New
          </button>
        </div>
        <ul>
          {conversations.map((c) => (
            <li key={c.id} className={c.id === conversation?.id ? "on" : ""}>
              <button type="button" onClick={() => onSelect(c.id)}>
                {c.title}
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <div className="chat">
        {!conversation?.messages.length && (
          <p className="sub">
            Attach a bill, receipt, EOB or your plan's Summary of Benefits and Coverage, or ask
            about your costs. Nothing is saved until you confirm.
          </p>
        )}
        {conversation?.messages.map((m) => (
          <div key={m.id} className={`msg ${m.role === "user" ? "me" : "ai"}`}>
            {m.text}
            {m.document && (
              <>
                {m.text && <br />}
                <span className="file">
                  📄 <b>{m.document.label}</b>
                  {m.document.pages ? ` · ${m.document.pages} page(s)` : ""}
                </span>
              </>
            )}
            {m.proposal && (
              <ProposalCard
                proposal={m.proposal}
                actions={actions}
                modelLabel={modelLabel}
                onReviewPlan={onReviewPlan}
              />
            )}
          </div>
        ))}
        {busy && <div className="msg ai muted">Reading…</div>}
        {error && <p className="err">{error}</p>}
        <div className="hints">
          {HINTS.map((h) => (
            <button key={h} type="button" disabled={busy} onClick={() => send(h, undefined)}>
              {h}
            </button>
          ))}
          <button type="button" className="soon-item" disabled>
            Draft an appeal for a denial <Soon />
          </button>
        </div>
        <div className="composer">
          {attach && (
            <div className="attach">
              <button
                type="button"
                onClick={() => {
                  setAttach(false);
                  picker.current?.click();
                }}
              >
                📄 Bill, receipt, EOB or plan document (PDF or photo)
              </button>
              <button type="button" className="soon-item" disabled>
                ✉️ Forward by email to your Amicus address <Soon label="coming soon" />
              </button>
            </div>
          )}
          <input
            ref={picker}
            type="file"
            hidden
            aria-label="Attach a file"
            accept="application/pdf,image/png,image/jpeg"
            onChange={(e) => setFile(e.target.files?.[0])}
          />
          <button
            type="button"
            className="btn ghost"
            title="Attach"
            onClick={() => setAttach(!attach)}
          >
            ＋
          </button>
          <div className="grow" style={{ display: "flex", flexDirection: "column" }}>
            {file && (
              <span className="muted" style={{ fontSize: 12 }}>
                📄 {file.name}{" "}
                <button type="button" className="linkish" onClick={() => setFile(undefined)}>
                  remove
                </button>
              </span>
            )}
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
              placeholder="Ask about your costs or attach a bill, EOB or plan document…"
            />
          </div>
          <button type="button" className="btn" disabled={busy} onClick={() => send(draft)}>
            Send
          </button>
        </div>
      </div>
    </div>
  );
}
