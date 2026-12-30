import { useEffect, useLayoutEffect, useRef, useState } from "react";
import {
  Button,
  Card,
  Field,
  Icon,
  IconButton,
  Markdown,
  Notice,
  Pill,
  Sheet,
  Skeleton,
  inputClass,
  sectionLabel,
} from "../../kit";
import { sendOnEnter } from "../../lib/composerKeys";
import { money, shortDate } from "../domain";
import { Term } from "../glossary/Term";
import type { TermId } from "../glossary/terms";
import {
  CATEGORY_LABELS,
  type ChatActions,
  type Conversation,
  type ConversationSummary,
  type Proposal,
  type Provenance,
  type SourceTarget,
  type WaitingProposal,
} from "./types";
import { Sources } from "./Sources";

/** How the shell is showing Chat: filling the window, or as a panel beside another screen. */
export interface ChatPlace {
  /** A panel: narrow, with the conversations behind a button. */
  compact: boolean;
  /** Fills the window with Chat. */
  onExpand: () => void;
  /** Puts the panel away. */
  onHide: () => void;
  /** Goes back to the Log with Chat beside it. */
  onDock: () => void;
}

interface Props {
  conversations: ConversationSummary[];
  conversation?: Conversation;
  onSelect: (id: string) => void;
  actions: ChatActions;
  /** Proposals still waiting for a yes, in any of the User's conversations. */
  waiting?: WaitingProposal[];
  /** Which model reads documents, shown with a proposal's sources. */
  modelLabel: string;
  /** Opens a proposed plan's review screen. */
  onReviewPlan?: (planId: string) => void;
  /** Questions for an empty conversation, from the household's records. */
  suggestions?: string[];
  /** Opens a record an answer cites, or the setting a next step names. */
  onOpen?: (target: SourceTarget) => void;
  place?: ChatPlace;
}

// Shown until Amicus suggests questions from the household's own records.
const HINTS = [
  "How close am I to my deductible?",
  "What will a specialist visit cost me?",
  "What will an MRI for $1,200 cost me?",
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
/** Labels that are glossary words, so a tap explains them. */
const TERM_IDS: Partial<Record<string, TermId>> = {
  network_status: "network",
  billed_amount: "billed_amount",
  allowed_amount: "allowed_amount",
  plan_paid: "plan_paid",
  deductible_applied: "deductible_applied",
  patient_responsibility: "patient_responsibility",
  amount_paid: "amount_paid",
};
function Label({ field }: { field: string }) {
  const id = TERM_IDS[field];
  return id ? <Term id={id}>{LABELS[field]}</Term> : <>{LABELS[field]}</>;
}

/** The amounts a proposal can carry, the ones that matter most first. */
const MONEY = [
  "patient_responsibility",
  "plan_paid",
  "allowed_amount",
  "billed_amount",
  "amount_paid",
  "deductible_applied",
];
const TEXT = ["date", "patient", "provider", "type", "payment_method"];

function show(field: string, value: unknown): string {
  if (value === null || value === undefined || value === "") return "unknown";
  if (MONEY.includes(field) && typeof value === "number") return money(value);
  if (field === "date" && typeof value === "string") return shortDate(value);
  if (field === "category") return CATEGORY_LABELS[String(value)] ?? String(value);
  if (field === "network_status" && (value === "in" || value === "out"))
    return value === "in" ? "In-network" : "Out-of-network";
  return String(value).replace(/_/g, " ");
}

/**
 * The line a value was read from, so a person can check it before saving, with
 * whether someone has confirmed or edited it. A value the model was unsure of
 * says so.
 */
export function Source({ p }: { p?: Provenance }) {
  if (!p) return null;
  const unsure = p.status === "proposed" && p.confidence < 0.7;
  const where = [p.quote && `“${p.quote}”`, p.page && `page ${p.page}`].filter(Boolean);
  if (where.length === 0 && p.status === "proposed" && !unsure) return null;
  return (
    <span className="mt-0.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-xs font-normal text-muted">
      {where.join(", ")}
      {p.status !== "proposed" && <span>· {p.status}</span>}
      {unsure && <Pill tone="honey">Check this</Pill>}
    </span>
  );
}

/** A reimbursement's source as written: HSA and FSA are initialisms, insurance is a word. */
const payer = (source: string) =>
  source.length <= 3 ? source.toUpperCase() : source[0].toUpperCase() + source.slice(1);

const failure = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Try again.";

/**
 * What the assistant proposes, short enough to judge at a glance: what changes,
 * the amounts that matter, then Confirm and Dismiss. "Why?" lists every value
 * with the line it was read from; Edit opens the fields in a sheet.
 */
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
  const [why, setWhy] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async (write: () => Promise<void>) => {
    setBusy(true);
    setError("");
    try {
      await write();
      setEditing(false);
    } catch (e) {
      setError(failure(e));
    } finally {
      setBusy(false);
    }
  };
  const pending = proposal.status === "proposed";
  const status = pending ? (
    <Pill tone="plum" dashed>
      Proposed
    </Pill>
  ) : proposal.status === "confirmed" ? (
    <Pill tone="pine" icon="check">
      Saved
    </Pill>
  ) : (
    <Pill>Dismissed</Pill>
  );

  if (proposal.kind === "plan") {
    return (
      <Card tone={pending ? "plum" : "plain"} className="space-y-3">
        <div className="flex items-start justify-between gap-3">
          <h3 className="font-semibold">{pending ? "Proposed plan" : "Plan"}</h3>
          {status}
        </div>
        <p className="text-sm text-muted">
          Deductibles, out-of-pocket limits and cost sharing, each with the page it came from.
          {pending && " Review it before confirming."}
        </p>
        {proposal.plan_id && onReviewPlan && (
          <Button
            variant={pending ? "primary" : "secondary"}
            onClick={() => onReviewPlan(proposal.plan_id ?? "")}
          >
            Review plan
          </Button>
        )}
      </Card>
    );
  }

  const values = proposal.payload;
  const fields = Object.keys(LABELS).filter((f) => f in values);
  const figures = MONEY.filter((f) => f in values).slice(0, 4);
  const facts = ["patient", "provider", "date"]
    .filter((f) => values[f])
    .map((f) => show(f, values[f]));
  const reimbursement = values.reimbursement as
    | { source: string; amount: number; pending?: boolean }
    | undefined;
  return (
    <Card tone={pending ? "plum" : "plain"} className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold">
            {proposal.status === "discarded"
              ? "Nothing was saved"
              : proposal.kind === "expense_update"
                ? pending
                  ? "Update an expense in the Log"
                  : "Updated in the Log"
                : pending
                  ? "Add an expense to the Log"
                  : "Added to the Log"}
          </h3>
          {facts.length > 0 && <p className="text-sm text-muted">{facts.join(" · ")}</p>}
        </div>
        {status}
      </div>
      {(figures.length > 0 || reimbursement) && (
        <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
          {figures.map((f) => (
            <div key={f}>
              <dt className="text-2xs text-muted">
                <Label field={f} />
              </dt>
              <dd className="font-semibold">{show(f, values[f])}</dd>
            </div>
          ))}
          {reimbursement && (
            <div className="col-span-2">
              <dt className="text-2xs text-muted">New reimbursement</dt>
              <dd className="font-semibold">
                {payer(reimbursement.source)} {money(reimbursement.amount)}
                {reimbursement.pending !== false && ", pending"}
              </dd>
            </div>
          )}
        </dl>
      )}
      {why && (
        <div className="space-y-2 border-t border-plum/20 pt-3">
          <dl className="space-y-2 text-sm">
            {fields.map((f) => {
              return (
                <div key={f}>
                  <dt className="text-2xs text-muted">
                    <Label field={f} />
                  </dt>
                  <dd>
                    {show(f, values[f])}
                    <Source p={proposal.provenance[f]} />
                  </dd>
                </div>
              );
            })}
          </dl>
          <p className="text-2xs text-muted">Read by {modelLabel}.</p>
        </div>
      )}
      <div className="-mx-1.5 flex flex-wrap items-center gap-1">
        {pending && (
          <>
            <Button
              variant="primary"
              className="mx-1.5"
              disabled={busy}
              onClick={() => run(() => actions.confirm(proposal.id, {}))}
            >
              Confirm
            </Button>
            <Button variant="ghost" disabled={busy} onClick={() => setEditing(true)}>
              Edit
            </Button>
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => run(() => actions.discard(proposal.id))}
            >
              Dismiss
            </Button>
          </>
        )}
        <Button
          variant="ghost"
          className={pending ? "ml-auto" : ""}
          aria-expanded={why}
          onClick={() => setWhy(!why)}
        >
          Why?
        </Button>
      </div>
      {error && !editing && <Notice>{error}</Notice>}
      {editing && (
        <Sheet
          title="Edit before saving"
          busy={busy}
          onClose={() => {
            setEditing(false);
            setEdits({});
            setError("");
          }}
          footer={
            <Button
              variant="primary"
              disabled={busy}
              onClick={() => run(() => actions.confirm(proposal.id, edits))}
            >
              Confirm
            </Button>
          }
        >
          {TEXT.map((f) => (
            <Field key={f} label={LABELS[f]}>
              {(control) => (
                <input
                  {...control}
                  className={inputClass}
                  value={String(edits[f] ?? values[f] ?? "")}
                  onChange={(e) => setEdits({ ...edits, [f]: e.target.value })}
                />
              )}
            </Field>
          ))}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
            {fields
              .filter((f) => !TEXT.includes(f))
              .map((f) => (
                <div key={f}>
                  <dt className="text-2xs text-muted">
                    <Label field={f} />
                  </dt>
                  <dd className="font-semibold">{show(f, values[f])}</dd>
                </div>
              ))}
          </dl>
          {error && <Notice>{error}</Notice>}
        </Sheet>
      )}
    </Card>
  );
}

/** The Entity's conversations, newest first, and the way to start another. */
function Conversations({
  conversations,
  current,
  waiting,
  onSelect,
  onNew,
}: {
  conversations: ConversationSummary[];
  current?: string;
  waiting: WaitingProposal[];
  onSelect: (id: string) => void;
  onNew: () => void;
}) {
  return (
    <div className="space-y-3">
      <Button icon="plus" className="w-full" onClick={onNew}>
        New conversation
      </Button>
      {conversations.length === 0 ? (
        <p className="px-1 text-sm text-muted">No conversations yet.</p>
      ) : (
        <ul className="space-y-0.5">
          {conversations.map((c) => (
            <li key={c.id}>
              <button
                type="button"
                aria-current={c.id === current ? "true" : undefined}
                onClick={() => onSelect(c.id)}
                className={`flex min-h-10 w-full items-center gap-2 rounded-2xl px-3 text-left text-sm transition-colors duration-150 ${
                  c.id === current
                    ? "bg-pine-soft font-semibold text-pine-strong"
                    : "text-ink hover:bg-ground-deep"
                }`}
              >
                <span className="min-w-0 flex-1 truncate">{c.title}</span>
                {waiting.some((w) => w.conversation_id === c.id) && (
                  <span className="size-2 shrink-0 rounded-full bg-plum">
                    <span className="sr-only">Has a proposal to confirm</span>
                  </span>
                )}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}

/** The assistant's mark, beside what it says. */
function Mark({ pulse }: { pulse?: boolean }) {
  return (
    <span
      aria-hidden="true"
      className={`grid size-7 shrink-0 place-items-center rounded-full bg-plum-soft text-plum ${
        pulse ? "animate-pulse" : ""
      }`}
    >
      <Icon name="spark" />
    </span>
  );
}

export function Chat({
  conversations,
  conversation,
  onSelect,
  actions,
  waiting = [],
  modelLabel,
  onReviewPlan,
  onOpen,
  suggestions,
  place,
}: Props) {
  const [draft, setDraft] = useState("");
  const [file, setFile] = useState<File>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [history, setHistory] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const compact = place?.compact ?? false;
  const messages = conversation?.messages ?? [];
  // There are conversations and the open one has not arrived: it is on its way.
  const loading = !conversation && conversations.length > 0;

  // The box grows with what is typed, up to about six lines.
  // biome-ignore lint/correctness/useExhaustiveDependencies: measured again whenever the text changes
  useLayoutEffect(() => {
    const el = box.current;
    if (!el?.scrollHeight) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [draft]);

  // Stay on the newest message as the conversation grows or changes.
  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when these change
  useEffect(() => {
    log.current?.scrollTo?.({ top: log.current.scrollHeight });
  }, [conversation?.id, messages.length, busy]);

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
      setError(failure(e));
    } finally {
      setBusy(false);
    }
  };
  const list = (
    <Conversations
      conversations={conversations}
      current={conversation?.id}
      waiting={waiting}
      onSelect={(id) => {
        setHistory(false);
        onSelect(id);
      }}
      onNew={async () => {
        setHistory(false);
        onSelect(await actions.newConversation());
      }}
    />
  );

  return (
    <div className="flex min-h-0 min-w-0 flex-1">
      {!compact && (
        <aside
          aria-label="Conversations"
          className="hidden w-64 shrink-0 overflow-y-auto border-r border-line p-3 md:block"
        >
          {list}
        </aside>
      )}
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        <header className="flex min-h-14 shrink-0 items-center gap-1 border-b border-line pr-1.5 pl-4">
          <h2 className={`min-w-0 flex-1 truncate ${sectionLabel}`}>
            {conversation?.title ?? "Chat"}
          </h2>
          {waiting.length > 0 && (
            // Goes to the proposal: in this conversation if it has one, else the one that does.
            <button
              type="button"
              className="tap-44 rounded-full"
              onClick={() => {
                const here = log.current?.querySelector("[data-proposal=proposed]");
                if (here) here.scrollIntoView({ block: "center", behavior: "smooth" });
                else onSelect(waiting[0].conversation_id);
              }}
            >
              <Pill tone="plum">{waiting.length} to confirm</Pill>
            </button>
          )}
          <IconButton
            icon="history"
            label="Conversations"
            className={compact ? "" : "md:hidden"}
            onClick={() => setHistory(true)}
          />
          {place &&
            (compact ? (
              <>
                <IconButton
                  icon="expand"
                  label="Fill the window with Chat"
                  onClick={place.onExpand}
                />
                <IconButton icon="close" label="Hide Chat" onClick={place.onHide} />
              </>
            ) : (
              <IconButton
                icon="panel"
                label="Show Chat beside the Log"
                className="hidden min-[1100px]:grid"
                onClick={place.onDock}
              />
            ))}
        </header>
        <div ref={log} className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-4">
          <div className="mx-auto flex max-w-2xl flex-col gap-4">
            {loading && (
              <div className="flex gap-3 pt-2">
                <Mark />
                <div className="min-w-0 flex-1 pt-1.5">
                  <Skeleton rows={3} />
                </div>
              </div>
            )}
            {messages.length === 0 && !busy && !loading && (
              <div className="space-y-4 pt-2">
                <div className="flex gap-3">
                  <Mark />
                  <div className="space-y-1">
                    <p className={sectionLabel}>Attach a document or ask about your costs</p>
                    <p className="text-sm text-muted">
                      A bill, receipt, EOB or your plan's Summary of Benefits and Coverage. Nothing
                      is saved until you confirm.
                    </p>
                  </div>
                </div>
                <ul className="flex flex-col items-start gap-2 pl-10">
                  <li>
                    <Button variant="primary" icon="attach" onClick={() => picker.current?.click()}>
                      Attach a document
                    </Button>
                  </li>
                  {(suggestions?.length ? suggestions : HINTS).map((h) => (
                    <li key={h}>
                      <button
                        type="button"
                        onClick={() => send(h, undefined)}
                        className="min-h-10 rounded-2xl bg-card px-3 py-2 text-left text-sm shadow-soft transition-colors duration-150 hover:bg-ground-deep"
                      >
                        {h}
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {messages.map((m) =>
              m.role === "user" ? (
                <div
                  key={m.id}
                  className="max-w-[85%] space-y-2 self-end whitespace-pre-wrap rounded-3xl rounded-br-md bg-pine px-3.5 py-2 text-on-pine [overflow-wrap:anywhere]"
                >
                  {m.text && <p>{m.text}</p>}
                  {m.document && <Attached label={m.document.label} pages={m.document.pages} />}
                </div>
              ) : (
                <div key={m.id} className="flex gap-3">
                  <Mark />
                  <div className="min-w-0 flex-1 space-y-3 pt-0.5">
                    {m.text && <Markdown text={m.text} />}
                    <Sources citations={m.citations} actions={m.actions} onOpen={onOpen} />
                    {m.document && <Attached label={m.document.label} pages={m.document.pages} />}
                    {m.proposal && (
                      <div data-proposal={m.proposal.status}>
                        <ProposalCard
                          proposal={m.proposal}
                          actions={actions}
                          modelLabel={modelLabel}
                          onReviewPlan={onReviewPlan}
                        />
                      </div>
                    )}
                  </div>
                </div>
              ),
            )}
            {busy && (
              <output className="flex items-center gap-3 text-sm text-muted">
                <Mark pulse />
                Reading…
              </output>
            )}
            {error && <Notice>{error}</Notice>}
          </div>
        </div>
        <div className="shrink-0 px-3 pt-1 pb-3">
          <div className="mx-auto max-w-2xl">
            <div className="rounded-3xl bg-card p-1 shadow-soft focus-within:shadow-[0_0_0_1.5px_var(--color-pine)]">
              {file && (
                <p className="flex items-center gap-2 pt-1 pr-1 pl-3 text-sm">
                  <Icon name="document" className="size-4 text-muted" />
                  <span className="min-w-0 flex-1 truncate">{file.name}</span>
                  <IconButton
                    icon="close"
                    label={`Remove ${file.name}`}
                    className="!size-8"
                    onClick={() => setFile(undefined)}
                  />
                </p>
              )}
              <div className="flex items-end gap-1">
                <input
                  ref={picker}
                  type="file"
                  hidden
                  aria-label="Attach a file"
                  accept="application/pdf,image/png,image/jpeg"
                  onChange={(e) => {
                    setFile(e.target.files?.[0]);
                    e.target.value = "";
                  }}
                />
                <IconButton
                  icon="attach"
                  label="Attach a bill, receipt, EOB or plan document"
                  onClick={() => picker.current?.click()}
                />
                <textarea
                  ref={box}
                  aria-label="Message"
                  rows={1}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onKeyDown={(e) => sendOnEnter(e, () => void (busy || send(draft)))}
                  placeholder="Ask, or attach a document"
                  className="min-w-0 flex-1 resize-none self-center bg-transparent py-2.5 text-base placeholder:text-faint focus:outline-none focus-visible:outline-none"
                />
                <button
                  type="button"
                  aria-label="Send"
                  disabled={busy || (!draft.trim() && !file)}
                  onClick={() => send(draft)}
                  className="grid size-11 shrink-0 place-items-center rounded-full bg-pine text-on-pine transition-[background-color,transform,filter] duration-150 active:scale-95 disabled:bg-ground-deep disabled:text-faint hover:brightness-110"
                >
                  <Icon name="send" className="size-5" />
                </button>
              </div>
            </div>
            <p className="pt-1.5 text-center text-2xs text-faint [@media(pointer:coarse)]:hidden">
              Enter to send · Shift+Enter for a new line
            </p>
          </div>
        </div>
      </div>
      {history && (
        <Sheet title="Conversations" onClose={() => setHistory(false)}>
          {list}
        </Sheet>
      )}
    </div>
  );
}

/** A document sent with a message. */
function Attached({ label, pages }: { label: string; pages: number | null }) {
  return (
    <p className="flex items-center gap-2 text-sm">
      <Icon name="document" className="size-4" />
      <span className="min-w-0 truncate font-semibold">{label}</span>
      {pages ? (
        <span className="shrink-0 opacity-80">{pages === 1 ? "1 page" : `${pages} pages`}</span>
      ) : null}
    </p>
  );
}
