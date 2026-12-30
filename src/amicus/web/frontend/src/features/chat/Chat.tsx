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
  Segmented,
  Sheet,
  Skeleton,
  inputClass,
  sectionLabel,
} from "../../kit";
import { sendOnEnter } from "../../lib/composerKeys";
import { ApiError } from "../api";
import { money, parseMoney, shortDate } from "../domain";
import { Term } from "../glossary/Term";
import { ACCEPT, MAX_FILES, attach } from "./attachments";
import type { TermId } from "../glossary/terms";
import {
  CATEGORY_LABELS,
  type ChatActions,
  type Conversation,
  type ConversationSummary,
  type Proposal,
  type ProviderMatch,
  type Provenance,
  type SourceTarget,
  type WaitingProposal,
  proposalsOf,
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
  /** The stronger OpenRouter model "Think harder" asks; without one the switch is hidden. */
  thinkHarderModel?: string;
  /** Opens a proposed plan's review screen. */
  onReviewPlan?: (planId: string) => void;
  /** Questions for an empty conversation, from the household's records. */
  suggestions?: string[];
  /** The chosen conversation is on its way. Without one chosen, Chat is empty and ready. */
  loading?: boolean;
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
  summary: "Visit",
  note: "Note",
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
const VISIT_TEXT = ["date", "patient", "provider", "summary", "note"];
const PAYMENT_METHODS = [
  ["card", "Card"],
  ["cash", "Cash"],
  ["hsa", "HSA"],
  ["fsa", "FSA"],
  ["insurance", "Insurance"],
];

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
const unsureOf = (p: Provenance) => p.status === "proposed" && p.confidence < 0.7;

export function Source({ p }: { p?: Provenance }) {
  if (!p) return null;
  const unsure = unsureOf(p);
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

/** One service on a claim, as an EOB lists it. Amounts are cents, and any may be missing. */
interface ServiceLine {
  code?: string | null;
  description?: string | null;
  date?: string | null;
  billed_amount?: number | null;
  allowed_amount?: number | null;
  plan_paid?: number | null;
  patient_responsibility?: number | null;
}

const failure = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Try again.";
/** The API refused this one card (incomplete, already decided, gone); others may still save. */
const refused = (e: unknown) => e instanceof ApiError && [404, 409, 422].includes(e.status);
/** A card by what was read from it, to tell it from the others in a batch. */
const nameOf = (p: Proposal) =>
  ["patient", "provider", "date"]
    .filter((f) => p.payload[f])
    .map((f) => show(f, p.payload[f]))
    .join(" · ") || "The card with nothing read from it";

/**
 * What the assistant proposes, short enough to judge at a glance: what changes,
 * the amounts that matter, then Confirm and Dismiss. "Why?" lists every value
 * with the line it was read from, and an EOB's service lines; Edit opens the
 * fields in a sheet. Once saved, it opens the expense in the Log.
 */
function ProposalCard({
  proposal,
  actions,
  modelLabel,
  problem,
  onReviewPlan,
  onOpen,
}: {
  proposal: Proposal;
  actions: ChatActions;
  modelLabel: string;
  /** Why confirming it with the others did not save it. */
  problem?: string;
  onReviewPlan?: (planId: string) => void;
  onOpen?: (target: SourceTarget) => void;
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
  // Amounts are typed in dollars and saved in cents; a blank one is not known yet.
  const confirmEdits = () => {
    const out = { ...edits };
    for (const f of MONEY) {
      if (!(f in edits)) continue;
      const typed = String(edits[f]).trim();
      out[f] = typed === "" ? null : parseMoney(typed);
      if (Number.isNaN(out[f])) return setError(`${LABELS[f]}: enter dollars, such as 105.00.`);
    }
    return run(() => actions.confirm(proposal.id, out));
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
  const lines = (values.service_lines as ServiceLine[] | undefined) ?? [];
  // Values the model was unsure of are named on the card, not only under "Why?".
  const doubts = pending
    ? fields.filter((f) => proposal.provenance[f] && unsureOf(proposal.provenance[f]))
    : [];
  const expenseId = proposal.status === "confirmed" ? proposal.expense_id : null;
  const visit = proposal.kind === "visit_new";
  const visitId = proposal.status === "confirmed" ? proposal.visit_id : null;
  const match = values.provider_match as ProviderMatch | null | undefined;
  return (
    <Card tone={pending ? "plum" : "plain"} className="space-y-3">
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h3 className="font-semibold">
            {proposal.status === "discarded"
              ? "Nothing was saved"
              : visit
                ? pending
                  ? "Add a visit to the Log"
                  : "Added to the Log"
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
      {visit && Boolean(values.summary || values.note) && (
        <div className="text-sm">
          {typeof values.summary === "string" && <p className="font-semibold">{values.summary}</p>}
          {typeof values.note === "string" && <p className="text-muted">{values.note}</p>}
        </div>
      )}
      {pending && typeof values.provider === "string" && match !== undefined && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          {match ? (
            <>
              <Pill tone="sky" icon="check">
                Your provider
              </Pill>
              {match.by === "npi"
                ? `Same NPI as ${match.name} in your providers.`
                : `Matches ${match.name} in your providers.`}
            </>
          ) : (
            <>
              <Pill dashed>New provider</Pill>
              {[
                `${values.provider} will be added to your providers`,
                typeof values.provider_npi === "string" && `NPI ${values.provider_npi}`,
                typeof values.provider_address === "string" && values.provider_address,
              ]
                .filter(Boolean)
                .join(" · ")}
              .
            </>
          )}
        </p>
      )}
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
      {doubts.length > 0 && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <Pill tone="honey">Check this</Pill>
          {doubts.map((f) => `${LABELS[f]}: ${show(f, values[f])}`).join(" · ")}
        </p>
      )}
      {pending && proposal.duplicate && (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 text-sm">
          <Pill tone="honey">Imported before?</Pill>
          {proposal.duplicate.reason === "same_file"
            ? `You uploaded this file on ${shortDate(proposal.duplicate.date)}.`
            : `This claim number is already in your Log, on the ${shortDate(proposal.duplicate.date)} claim.`}{" "}
          Confirm only if it's new.
          {proposal.duplicate.expense_id && onOpen && (
            <Button
              variant="ghost"
              onClick={() => onOpen({ kind: "claim", id: proposal.duplicate?.expense_id ?? "" })}
            >
              Open it
            </Button>
          )}
        </p>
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
          {lines.length > 0 && (
            <div className="space-y-2 text-sm">
              <p className="flex justify-between gap-3 text-2xs text-muted">
                <span>Service lines</span>
                <Label field="patient_responsibility" />
              </p>
              <ul className="space-y-2">
                {lines.map((line, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: a line has no identity but its place on the EOB
                  <li key={i}>
                    <p className="flex justify-between gap-3">
                      <span className="min-w-0">
                        {line.description || line.code || "Service"}
                        {line.description && line.code && (
                          <span className="text-muted"> {line.code}</span>
                        )}
                      </span>
                      <span className="shrink-0 font-semibold">
                        {show("patient_responsibility", line.patient_responsibility)}
                      </span>
                    </p>
                    <p className="text-xs text-muted">
                      {[
                        line.date && shortDate(line.date),
                        typeof line.billed_amount === "number" &&
                          `billed ${money(line.billed_amount)}`,
                        typeof line.allowed_amount === "number" &&
                          `allowed ${money(line.allowed_amount)}`,
                        typeof line.plan_paid === "number" && `plan paid ${money(line.plan_paid)}`,
                      ]
                        .filter(Boolean)
                        .join(" · ")}
                    </p>
                    <Source p={proposal.provenance[`service_lines.${i}.code`]} />
                  </li>
                ))}
              </ul>
            </div>
          )}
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
        {expenseId && onOpen && (
          <Button variant="ghost" onClick={() => onOpen({ kind: "claim", id: expenseId })}>
            Open in the Log
          </Button>
        )}
        {visitId && onOpen && (
          <Button variant="ghost" onClick={() => onOpen({ kind: "visit", id: visitId })}>
            Open in the Log
          </Button>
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
      {!editing && (error || (pending && problem)) && <Notice>{error || problem}</Notice>}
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
            <Button variant="primary" disabled={busy} onClick={confirmEdits}>
              Confirm
            </Button>
          }
        >
          {(visit ? VISIT_TEXT : TEXT).map((f) => (
            <Field key={f} label={LABELS[f]}>
              {(control) =>
                f === "payment_method" ? (
                  <select
                    {...control}
                    className={inputClass}
                    value={String(edits[f] ?? values[f] ?? "")}
                    onChange={(e) => setEdits({ ...edits, [f]: e.target.value || null })}
                  >
                    <option value="">Not chosen</option>
                    {PAYMENT_METHODS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </select>
                ) : (
                  <input
                    {...control}
                    type={f === "date" ? "date" : "text"}
                    className={inputClass}
                    value={String(edits[f] ?? values[f] ?? "")}
                    onChange={(e) => setEdits({ ...edits, [f]: e.target.value })}
                  />
                )
              }
            </Field>
          ))}
          {/* Every amount can be corrected or filled in, so a card missing one can still be saved. */}
          {!visit && (
            <div className="grid grid-cols-2 gap-x-3 gap-y-4">
              {MONEY.map((f) => (
                <Field key={f} label={LABELS[f]}>
                  {(control) => (
                    <input
                      {...control}
                      inputMode="decimal"
                      placeholder="Not known yet"
                      className={inputClass}
                      value={String(
                        edits[f] ??
                          (typeof values[f] === "number" ? (values[f] / 100).toFixed(2) : ""),
                      )}
                      onChange={(e) => setEdits({ ...edits, [f]: e.target.value })}
                    />
                  )}
                </Field>
              ))}
            </div>
          )}
          <dl className="grid grid-cols-2 gap-x-4 gap-y-2">
            {fields
              .filter((f) => !TEXT.includes(f) && !VISIT_TEXT.includes(f) && !MONEY.includes(f))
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

/** What the person said, at the right. */
const BUBBLE =
  "max-w-[85%] space-y-2 self-end whitespace-pre-wrap rounded-3xl rounded-br-[3px] bg-pine px-4 py-2 text-on-pine [overflow-wrap:anywhere]";

/** A file waiting in the composer: a thumbnail when the browser can draw one. */
function Chip({ file, onRemove }: { file: File; onRemove: () => void }) {
  const [src, setSrc] = useState<string>();
  useEffect(() => {
    // HEIC is left as an icon: only Safari draws it.
    if (!/^image\/(png|jpeg|webp)$/.test(file.type) || !URL.createObjectURL) return;
    const url = URL.createObjectURL(file);
    setSrc(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);
  return (
    <li className="flex min-w-0 items-center gap-2 rounded-2xl bg-ground-deep py-1 pr-1 pl-1 text-sm">
      {src ? (
        <img src={src} alt="" className="size-9 shrink-0 rounded-xl object-cover" />
      ) : (
        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-card text-muted">
          <Icon name="document" />
        </span>
      )}
      <span className="max-w-36 min-w-0 truncate">{file.name}</span>
      <IconButton
        icon="close"
        label={`Remove ${file.name}`}
        className="!size-8"
        onClick={onRemove}
      />
    </li>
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
  thinkHarderModel,
  onReviewPlan,
  onOpen,
  suggestions,
  loading,
  place,
}: Props) {
  const [draft, setDraft] = useState("");
  // "Think harder": off, for the next question only, or for the rest of this conversation.
  const [harder, setHarder] = useState<"off" | "once" | "chat">("off");
  const [files, setFiles] = useState<File[]>([]);
  // What could not be attached, such as an eleventh file.
  const [problem, setProblem] = useState("");
  const [dragging, setDragging] = useState(false);
  // What is on its way, shown at once: reading several documents takes a while.
  const [sending, setSending] = useState<{ text: string; names: string[] }>();
  const [busy, setBusy] = useState(false);
  const [confirming, setConfirming] = useState(false);
  // Cards that confirming together could not save, each with the reason: they wait for a person.
  const [stuck, setStuck] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  // The conversation this screen started by sending; its arrival is not a change of subject.
  const started = useRef<string | undefined>(undefined);
  const [history, setHistory] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const camera = useRef<HTMLInputElement>(null);
  const box = useRef<HTMLTextAreaElement>(null);
  const log = useRef<HTMLDivElement>(null);
  const compact = place?.compact ?? false;
  const messages = conversation?.messages ?? [];
  // There are conversations and the open one has not arrived: it is on its way.

  // The box grows with what is typed, up to about six lines.
  // biome-ignore lint/correctness/useExhaustiveDependencies: measured again whenever the text changes
  useLayoutEffect(() => {
    const el = box.current;
    if (!el?.scrollHeight) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [draft]);

  // Stay on the newest message as the conversation grows or changes, and on what
  // confirming together left for a person, which is said at the end.
  // biome-ignore lint/correctness/useExhaustiveDependencies: scrolls when these change
  useEffect(() => {
    log.current?.scrollTo?.({ top: log.current.scrollHeight });
  }, [conversation?.id, messages.length, busy, Object.keys(stuck).length]);

  // What went wrong is about the conversation it happened in, so it leaves with it.
  useEffect(() => {
    if (conversation?.id && conversation.id === started.current) return;
    setError("");
    setProblem("");
    // Thinking harder costs more, so it never follows a person into another conversation.
    setHarder("off");
  }, [conversation?.id]);

  // Picked, dropped, pasted or photographed: they all land in the same place.
  const add = (incoming: File[]) => {
    const next = attach(files, incoming);
    setFiles(next.files);
    setProblem(next.problem);
  };
  const send = async (text: string, attached = files) => {
    if (!text.trim() && attached.length === 0) return;
    setBusy(true);
    setError("");
    setProblem("");
    setSending({ text: text.trim(), names: attached.map((f) => f.name) });
    try {
      const id = conversation?.id ?? (await actions.newConversation());
      if (!conversation) {
        started.current = id;
        onSelect(id);
      }
      await actions.send(id, text.trim(), attached, harder !== "off");
      setDraft("");
      setFiles([]);
      if (harder === "once") setHarder("off");
    } catch (e) {
      // Nothing was stored, so the text and files stay in the box to send again.
      setError(failure(e));
    } finally {
      setBusy(false);
      setSending(undefined);
    }
  };

  const newestAnswer = [...messages].reverse().find((m) => m.role === "assistant")?.id;
  // Expenses read in this conversation and not yet decided. A plan is reviewed on
  // its own screen, and a value marked "Check this" is left for a person to look at.
  const undecided = messages
    .flatMap(proposalsOf)
    .filter((p) => p.status === "proposed" && p.kind !== "plan");
  const needsYou = undecided.filter((p) => stuck[p.id]);
  const ready = undecided.filter(
    (p) => !stuck[p.id] && !Object.values(p.provenance).some(unsureOf),
  );
  // Saves every card it can. One the API refuses is left for a person and the rest go on;
  // anything else (no connection, say) would fail them all, so it stops there.
  const confirmReady = async () => {
    setConfirming(true);
    setError("");
    const refusals: Record<string, string> = {};
    try {
      for (const p of ready) {
        try {
          await actions.confirm(p.id, {});
        } catch (e) {
          if (!refused(e)) throw e;
          refusals[p.id] = failure(e);
        }
      }
    } catch (e) {
      setError(failure(e));
    } finally {
      setStuck((s) => ({ ...s, ...refusals }));
      setConfirming(false);
    }
  };
  const droppingFiles = (e: React.DragEvent) => e.dataTransfer.types.includes("Files");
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
      <div
        className="relative flex min-h-0 min-w-0 flex-1 flex-col"
        onDragOver={(e) => {
          if (!droppingFiles(e)) return;
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={(e) => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDragging(false);
        }}
        onDrop={(e) => {
          if (!droppingFiles(e)) return;
          e.preventDefault();
          setDragging(false);
          add([...e.dataTransfer.files]);
        }}
      >
        {dragging && (
          <div className="pointer-events-none absolute inset-2 z-10 grid place-items-center rounded-3xl border-2 border-dashed border-pine bg-pine-soft/95 text-center text-pine-strong">
            <div className="space-y-1 px-6">
              <Icon name="attach" className="mx-auto size-6" />
              <p className={sectionLabel}>Drop to attach</p>
              <p className="text-sm">
                Screenshots, photos or PDFs, up to {MAX_FILES} in one message.
              </p>
            </div>
          </div>
        )}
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
                      A screenshot, photo or PDF of a bill, receipt, EOB or your plan's Summary of
                      Benefits and Coverage, several at once if you like. Nothing is saved until you
                      confirm.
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
                        onClick={() => send(h, [])}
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
                <div key={m.id} className={BUBBLE}>
                  {m.text && <p>{m.text}</p>}
                  {m.document && <Attached label={m.document.label} pages={m.document.pages} />}
                </div>
              ) : (
                <div key={m.id} className="flex gap-3">
                  <Mark />
                  <div className="min-w-0 flex-1 space-y-3 pt-0.5">
                    {m.text && (
                      <div className="w-fit max-w-full rounded-[1.25rem] rounded-tl-[3px] bg-card px-4 py-2.5 shadow-soft">
                        <Markdown text={m.text} />
                      </div>
                    )}
                    {m.web_searches && m.web_searches.length > 0 && (
                      <p className="flex items-start gap-1.5 text-2xs text-muted">
                        <Icon name="search" className="mt-px size-3.5 shrink-0" />
                        <span>
                          Searched the web for{" "}
                          {m.web_searches.map((q, i) => (
                            <span key={`${i}-${q}`}>
                              {i > 0 && " and "}
                              <q className="font-semibold text-ink">{q}</q>
                            </span>
                          ))}
                        </span>
                      </p>
                    )}
                    {m.thought_harder && (
                      <Pill tone="plum" icon="bulb">
                        Thought harder · cost more
                      </Pill>
                    )}
                    <Sources
                      citations={m.citations}
                      // Next steps are each record's status now, so only the newest answer lists them.
                      actions={m.id === newestAnswer ? m.actions : undefined}
                      onOpen={onOpen}
                    />
                    {m.document && <Attached label={m.document.label} pages={m.document.pages} />}
                    {proposalsOf(m).map((p) => (
                      <div key={p.id} data-proposal={p.status} data-card={p.id}>
                        <ProposalCard
                          proposal={p}
                          actions={actions}
                          modelLabel={modelLabel}
                          problem={stuck[p.id]}
                          onReviewPlan={onReviewPlan}
                          onOpen={onOpen}
                        />
                      </div>
                    ))}
                  </div>
                </div>
              ),
            )}
            {sending && (sending.text || sending.names.length > 0) && (
              <div className={`${BUBBLE} opacity-70`}>
                {sending.text && <p>{sending.text}</p>}
                {sending.names.map((name, i) => (
                  // biome-ignore lint/suspicious/noArrayIndexKey: two pasted screenshots share a name
                  <Attached key={i} label={name} pages={null} />
                ))}
              </div>
            )}
            {busy && (
              <output className="flex items-center gap-3 text-sm text-muted">
                <Mark pulse />
                {!sending || sending.names.length === 0
                  ? "Reading…"
                  : sending.names.length === 1
                    ? "Reading the document…"
                    : `Reading ${sending.names.length} documents, one at a time…`}
              </output>
            )}
            {needsYou.length > 0 && (
              <Notice tone="honey">
                <span className="font-semibold">
                  {needsYou.length === 1
                    ? "1 expense was not saved and still needs you."
                    : `${needsYou.length} expenses were not saved and still need you.`}
                </span>{" "}
                {needsYou.length === 1 ? "Fill it in" : "Fill each in"} with Edit, or dismiss it.
                <span className="mt-1 flex flex-col items-start gap-1">
                  {needsYou.map((p) => (
                    <button
                      key={p.id}
                      type="button"
                      className="text-left font-semibold underline"
                      onClick={() =>
                        log.current
                          ?.querySelector(`[data-card="${p.id}"]`)
                          ?.scrollIntoView?.({ block: "center", behavior: "smooth" })
                      }
                    >
                      {nameOf(p)}
                    </button>
                  ))}
                </span>
              </Notice>
            )}
            {error && <Notice>{error}</Notice>}
          </div>
        </div>
        <div className="shrink-0 px-3 pt-1 pb-3">
          <div className="mx-auto max-w-2xl">
            {undecided.length > 1 && ready.length > 0 && (
              <div className="mb-2 flex flex-wrap items-center gap-x-3 gap-y-1 rounded-3xl bg-plum-soft py-1.5 pr-1.5 pl-4 text-sm text-plum">
                <p className="min-w-0 flex-1 py-1.5">
                  <span className="font-semibold">{undecided.length} expenses to confirm.</span>
                  {ready.length < undecided.length &&
                    ` ${undecided.length - ready.length} to check first.`}
                </p>
                <Button variant="primary" disabled={busy || confirming} onClick={confirmReady}>
                  {confirming
                    ? "Saving…"
                    : ready.length === undecided.length
                      ? `Confirm all ${ready.length}`
                      : `Confirm the other ${ready.length}`}
                </Button>
              </div>
            )}
            <div className="rounded-3xl bg-card p-1 shadow-soft focus-within:shadow-[0_0_0_1.5px_var(--color-pine)]">
              {/* While they are on their way they show in the conversation instead. */}
              {files.length > 0 && !sending && (
                <ul
                  aria-label="Attached"
                  className="flex max-h-[8.25rem] flex-wrap gap-1.5 overflow-y-auto p-1.5 pb-0.5"
                >
                  {files.map((f) => (
                    <Chip
                      key={`${f.name}:${f.size}:${f.lastModified}`}
                      file={f}
                      onRemove={() => {
                        setFiles(files.filter((other) => other !== f));
                        setProblem("");
                      }}
                    />
                  ))}
                </ul>
              )}
              {files.length > 1 && !sending && (
                <p className="px-3 pt-1.5 text-2xs text-muted">
                  {files.length} files, each read into its own proposal
                </p>
              )}
              {problem && (
                <output className="block px-3 pt-1.5 text-xs text-honey">{problem}</output>
              )}
              {thinkHarderModel && harder !== "off" && (
                <section
                  aria-label="Think harder"
                  className="m-1 space-y-2 rounded-[1.25rem] bg-plum-soft p-2 pl-3 text-plum"
                >
                  <div className="flex items-start gap-2">
                    <Icon name="bulb" className="mt-0.5 size-5 shrink-0" />
                    <p className="min-w-0 flex-1 text-sm">
                      <span className="font-semibold">
                        Thinking harder with {modelName(thinkHarderModel)}.
                      </span>{" "}
                      Answers cost much more on your OpenRouter key and take a little longer.
                      {files.length > 0 && " Documents are still read by the usual model."}
                    </p>
                    <IconButton
                      icon="close"
                      label="Stop thinking harder"
                      className="-my-2 -mr-1 text-plum"
                      onClick={() => setHarder("off")}
                    />
                  </div>
                  <Segmented
                    legend="Think harder for"
                    hideLegend
                    value={harder}
                    options={[
                      ["once", "Next question"],
                      ["chat", "Rest of this chat"],
                    ]}
                    onChange={setHarder}
                  />
                </section>
              )}
              <div className="flex items-end gap-1">
                <input
                  ref={picker}
                  type="file"
                  hidden
                  multiple
                  aria-label="Attach a file"
                  accept={ACCEPT}
                  onChange={(e) => {
                    add([...(e.target.files ?? [])]);
                    e.target.value = "";
                  }}
                />
                <input
                  ref={camera}
                  type="file"
                  hidden
                  aria-label="Take a photo"
                  accept="image/*"
                  capture="environment"
                  onChange={(e) => {
                    add([...(e.target.files ?? [])]);
                    e.target.value = "";
                  }}
                />
                <IconButton
                  icon="attach"
                  label="Attach a bill, receipt, EOB or plan document"
                  onClick={() => picker.current?.click()}
                />
                {thinkHarderModel && (
                  <IconButton
                    icon="bulb"
                    label="Think harder"
                    title="Think harder: a stronger model that costs more"
                    aria-pressed={harder !== "off"}
                    className={`-ml-1 ${harder !== "off" ? "bg-plum-soft text-plum hover:bg-plum-soft hover:text-plum" : ""}`}
                    onClick={() => setHarder(harder === "off" ? "once" : "off")}
                  />
                )}
                <IconButton
                  icon="camera"
                  label="Take a photo of a bill, receipt or EOB"
                  className="-ml-1 hidden [@media(pointer:coarse)]:grid"
                  onClick={() => camera.current?.click()}
                />
                <textarea
                  ref={box}
                  aria-label="Message"
                  rows={1}
                  value={draft}
                  onChange={(e) => setDraft(e.target.value)}
                  onPaste={(e) => {
                    // A screenshot on the clipboard is attached; pasted text is left to the box.
                    const pasted = [...e.clipboardData.files];
                    if (pasted.length === 0) return;
                    e.preventDefault();
                    add(pasted);
                  }}
                  onKeyDown={(e) => sendOnEnter(e, () => void (busy || send(draft)))}
                  placeholder="Ask, or attach a document"
                  className="min-w-0 flex-1 resize-none self-center bg-transparent py-2.5 text-base placeholder:text-faint focus:outline-none focus-visible:outline-none"
                />
                <button
                  type="button"
                  aria-label="Send"
                  disabled={busy || (!draft.trim() && files.length === 0)}
                  onClick={() => send(draft)}
                  className="grid size-11 shrink-0 place-items-center rounded-full bg-pine text-on-pine transition-[background-color,transform,filter] duration-150 active:scale-95 disabled:bg-ground-deep disabled:text-faint hover:brightness-110"
                >
                  <Icon name="send" className="size-5" />
                </button>
              </div>
            </div>
            <p className="pt-1.5 text-center text-2xs text-faint max-md:hidden [@media(pointer:coarse)]:hidden">
              Enter to send · Shift+Enter for a new line · Paste or drop screenshots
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

/** "anthropic/claude-sonnet-5.6" as people say it: "Claude Sonnet 5.6". */
const modelName = (id: string) =>
  (id.split("/").pop() ?? id)
    .split("-")
    .map((word) => word.charAt(0).toUpperCase() + word.slice(1))
    .join(" ");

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
