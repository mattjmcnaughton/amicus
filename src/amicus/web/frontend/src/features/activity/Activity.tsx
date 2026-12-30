import { useInfiniteQuery, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { Button, Empty, Pill, Section, Sheet, Skeleton, rowClass, rowsClass } from "../../kit";
import { type ActivityEntry, getActivity, getSession } from "../api";

const PREVIEW = 5;

const NOUNS: Record<string, string> = {
  visit: "a visit",
  expense: "a claim",
  provider: "a provider",
  payment: "a payment",
  reimbursement: "a reimbursement",
  document: "a document",
  plan: "a plan",
  agent_key: "an agent key",
  member: "a member",
};

const VERBS: Record<string, string> = {
  created: "added",
  updated: "changed",
  deleted: "deleted",
  confirmed: "confirmed",
  revoked: "revoked",
  renamed: "renamed",
  added: "added",
  removed: "removed",
};

const lower = (s: string) => s.charAt(0).toLowerCase() + s.slice(1);

/** What the actor did, after their name: "changed a claim", "signed in". */
export function said(e: ActivityEntry): string {
  const [kind, verb] = e.action.split(".");
  const label = e.target.label;
  const agent = e.actor.type === "agent_key";
  switch (e.action) {
    case "user.signed_in":
      return "signed in";
    case "user.signed_out":
      return "signed out";
    case "ai_key.saved":
      return "saved their AI key";
    case "ai_key.removed":
      return "removed their AI key";
    case "entity.updated":
      return "changed settings";
    case "entity.exported":
      return "downloaded everything";
    case "proposal.proposed":
      return `proposed ${label ? lower(label) : "a change"}`;
    case "proposal.confirmed":
      return "confirmed a proposal";
    case "proposal.discarded":
      return "discarded a proposal";
    case "plan.proposed":
      return "proposed a plan";
    case "agent_write.requested":
      return label ? `asked to ${lower(label)}` : "asked for a change";
    case "agent_write.applied":
      return agent ? "applied its change" : "applied an agent's change";
    case "agent_write.declined":
      return "declined an agent's change";
    case "agent_write.reopened":
      return "reopened an agent's change";
    case "agent_write.failed":
      return "couldn't make its change";
    case "checkin_answer.answered":
      return "answered No visits to a check-in";
    case "checkin_answer.cleared":
      return "cleared a check-in answer";
    case "notification_preferences.updated":
      return "changed their notifications";
    case "connection.approved":
      return "connected an app";
    case "connection.denied":
      return "turned down an app";
  }
  return `${VERBS[verb] ?? verb.replace(/_/g, " ")} ${NOUNS[kind] ?? kind.replace(/_/g, " ")}`;
}

const FIELD_NAMES: Record<string, string> = {
  people: "patients",
  outside_access: "what agents read",
  outside_mode: "what agents may change",
  revoked_at: "revoked",
  expense_id: "claim",
  visit_id: "visit",
  provider_id: "provider",
  proof_document_id: "proof",
};

/** Changed fields in words: parts of a record by the part's name, three at most. */
export function fieldsSaid(fields: string[]): string {
  const names = [
    ...new Set(
      fields.map((f) => {
        const [part, column] = f.split(".");
        const name = column && part === "claim" ? `claim ${column}` : part;
        return FIELD_NAMES[name] ?? name.replace(/_/g, " ");
      }),
    ),
  ].filter((n) => n !== "revoked" && n !== "status");
  if (names.length <= 3) return names.join(", ");
  return `${names.slice(0, 3).join(", ")} and ${names.length - 3} more`;
}

function when(iso: string, now = new Date()): string {
  const d = new Date(iso);
  const time = d.toLocaleTimeString(undefined, { hour: "numeric", minute: "2-digit" });
  if (d.toDateString() === now.toDateString()) return time;
  const day = d.toLocaleDateString(undefined, {
    month: "short",
    day: "numeric",
    ...(d.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }),
  });
  return `${day}, ${time}`;
}

// Which entry of a request names the row: a person's decision, then a record
// made or deleted, then other changes, then an agent's own bookkeeping of a
// direct write (asked, applied), each in log order.
function rank(e: ActivityEntry): number {
  const [kind, verb] = e.action.split(".");
  if (kind === "agent_write") return e.actor.type === "agent_key" ? 3 : 0;
  if (kind === "proposal" || kind === "connection") return 0;
  return verb === "updated" ? 2 : 1;
}

/** Entries one request wrote, newest request first; the first names the row. */
export function grouped(entries: ActivityEntry[]): ActivityEntry[][] {
  const out: ActivityEntry[][] = [];
  for (const e of entries) {
    const last = out[out.length - 1];
    if (last && last[0].group_id === e.group_id) last.push(e);
    else out.push([e]);
  }
  return out.map((g) => [...g].sort((a, b) => rank(a) - rank(b)));
}

function Who({ e, me }: { e: ActivityEntry; me?: string }) {
  if (e.actor.type === "chat") return <Pill tone="plum">Chat</Pill>;
  if (e.actor.type === "agent_key") return <Pill tone="sky">{e.actor.name}</Pill>;
  return <span className="font-semibold">{e.actor.name === me ? "You" : e.actor.name}</span>;
}

function Line({ e, me, time = true }: { e: ActivityEntry; me?: string; time?: boolean }) {
  const label =
    e.target.label ?? (e.target.id && !e.action.endsWith(".deleted") ? "Since deleted" : null);
  const fields = fieldsSaid(e.fields);
  const detail = [
    e.action.startsWith("agent_write.") || e.action === "proposal.proposed" ? null : label,
    fields,
    e.actor.type === "chat" && e.actor.on_behalf_of !== me ? `${e.actor.on_behalf_of}'s chat` : "",
    time ? when(e.occurred_at) : "",
  ].filter(Boolean);
  return (
    <div className="min-w-0 flex-1 space-y-0.5">
      <p className="flex flex-wrap items-center gap-x-1.5 text-sm">
        <Who e={e} me={me} />
        <span>{said(e)}</span>
      </p>
      {detail.length > 0 && <p className="text-xs text-muted">{detail.join(" · ")}</p>}
    </div>
  );
}

function Row({ group, me }: { group: ActivityEntry[]; me?: string }) {
  const [open, setOpen] = useState(false);
  const [first, ...rest] = group;
  return (
    <li className={`${rowClass} items-start py-2.5`}>
      <Line e={first} me={me} />
      {rest.length > 0 && (
        <Button
          variant="ghost"
          icon={open ? "down" : "right"}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
          className="min-h-8 px-2 text-xs"
        >
          {rest.length} more
        </Button>
      )}
      {open && (
        <ul className="w-full space-y-2 border-l-2 border-line pb-1 pl-3">
          {rest.map((e) => (
            <li key={e.id}>
              <Line e={e} me={me} time={false} />
            </li>
          ))}
        </ul>
      )}
    </li>
  );
}

export function ActivityList({ entries, me }: { entries: ActivityEntry[]; me?: string }) {
  return (
    <ul className={rowsClass}>
      {grouped(entries).map((g) => (
        <Row key={g[0].id} group={g} me={me} />
      ))}
    </ul>
  );
}

interface Props {
  /** Newest first, as the API lists them; undefined while loading. */
  entries?: ActivityEntry[];
  /** The signed-in person's email, shown as "You". */
  me?: string;
  hasMore?: boolean;
  loadingMore?: boolean;
  onMore?: () => void;
}

/** Settings' audit log: the latest requests, and all of it in a sheet. */
export function Activity({ entries, me, hasMore, loadingMore, onMore }: Props) {
  const [open, setOpen] = useState(false);
  const groups = entries ? grouped(entries) : [];
  return (
    <Section
      title="Activity"
      note="Who changed what, and when: people, Chat and outside agents. The log keeps only IDs; names are the records' names today."
      action={
        groups.length > PREVIEW && (
          <Button variant="ghost" className="whitespace-nowrap" onClick={() => setOpen(true)}>
            Show all
          </Button>
        )
      }
    >
      {!entries ? (
        <Skeleton rows={3} />
      ) : entries.length === 0 ? (
        <Empty icon="history" title="Nothing yet">
          Changes to records, sign-ins and outside agents' work show here.
        </Empty>
      ) : (
        <ActivityList entries={groups.slice(0, PREVIEW).flat()} me={me} />
      )}
      {open && entries && (
        <Sheet title="Activity" onClose={() => setOpen(false)}>
          <ActivityList entries={entries} me={me} />
          {hasMore && (
            <Button disabled={loadingMore} onClick={onMore} className="w-full">
              {loadingMore ? "Loading…" : "Show older"}
            </Button>
          )}
        </Sheet>
      )}
    </Section>
  );
}

export function LiveActivity({ entityId }: { entityId: string }) {
  const session = useQuery({ queryKey: ["session"], queryFn: getSession });
  const pages = useInfiniteQuery({
    queryKey: ["activity", entityId],
    queryFn: ({ pageParam }) => getActivity(entityId, pageParam),
    initialPageParam: null as number | null,
    getNextPageParam: (last) => last.next_before,
  });
  return (
    <Activity
      entries={pages.data?.pages.flatMap((p) => p.entries)}
      me={session.data?.email}
      hasMore={pages.hasNextPage}
      loadingMore={pages.isFetchingNextPage}
      onMore={() => pages.fetchNextPage()}
    />
  );
}
