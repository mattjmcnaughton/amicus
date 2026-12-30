import { type ReactNode, useState } from "react";
import {
  Avatar,
  Button,
  Empty,
  Field,
  Icon,
  Notice,
  Pill,
  Section,
  buttonClass,
  inputClass,
  rowClass,
  rowsClass,
  screenTitle,
} from "../../kit";
import type { Actions } from "../actions";
import type { ModelKey, Plan, PlanActions } from "../chat/types";
import type { Member } from "../domain";
import { PlanReview } from "../plans/PlanReview";
import { COMING_SOON } from "../roadmap";

interface Props {
  entity: string;
  members: Member[];
  people: string[];
  actions: Actions;
  /** The signed-in User's email, to tell owner from member. */
  me: string;
  /** Signs the User out; absent where there is no sign-in, as in a development build. */
  onSignOut?: () => void;
  /** The User's own OpenRouter key: only its last four characters ever come back. */
  modelKey?: ModelKey;
  onSaveKey?: (key: string) => Promise<void>;
  onRemoveKey?: () => Promise<void>;
  plans?: Plan[];
  planActions?: PlanActions;
  /** The outside agents (MCP) section, for this Entity. */
  agents?: ReactNode;
  /** More sections, each a kit Section, after outside agents. */
  extra?: ReactNode;
}

const failure = (e: unknown) =>
  e instanceof Error ? e.message : "Something went wrong. Try again.";

/** Runs a write and keeps the reason it failed, to show under the section it belongs to. */
function useWrite() {
  const [error, setError] = useState("");
  const run = async (write: () => Promise<void>, done: () => void = () => {}) => {
    setError("");
    try {
      await write();
      done();
    } catch (e) {
      setError(failure(e));
    }
  };
  return { error, run };
}

export function Settings({
  entity,
  members,
  people,
  actions,
  me,
  onSignOut,
  modelKey,
  onSaveKey,
  onRemoveKey,
  plans = [],
  planActions,
  agents,
  extra,
}: Props) {
  return (
    <div className="mx-auto max-w-3xl space-y-10 px-4 pt-5 pb-12 md:px-8 md:pt-8">
      <header className="space-y-1">
        <h1 className={screenTitle}>Settings</h1>
        <p className="text-muted">{entity}</p>
      </header>
      <Members entity={entity} members={members} me={me} actions={actions} />
      <People people={people} actions={actions} />
      <Section
        title="Coverage"
        note="The plans Amicus uses for deductibles, out-of-pocket limits and estimates."
      >
        {plans.length === 0 ? (
          <Empty icon="document" title="No plan yet">
            Attach your plan's Summary of Benefits and Coverage in Chat so Amicus knows your
            deductible and what you pay.
          </Empty>
        ) : planActions ? (
          plans.map((p) => <PlanReview key={p.id} plan={p} people={people} actions={planActions} />)
        ) : (
          <ul className={rowsClass}>
            {plans.map((p) => (
              <li key={p.id} className={rowClass}>
                <span className="min-w-0 flex-1">
                  <span className="block font-semibold">
                    {p.payer} {p.name}
                  </span>
                  <span className="block text-sm text-muted">
                    Covers {p.covered_members.join(", ") || "no one yet"}
                  </span>
                </span>
                {p.status === "confirmed" ? (
                  <Pill tone="pine" icon="check">
                    Confirmed
                  </Pill>
                ) : (
                  <Pill tone="plum" dashed>
                    Proposed
                  </Pill>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>
      <Assistant modelKey={modelKey} onSaveKey={onSaveKey} onRemoveKey={onRemoveKey} />
      {agents}
      {extra}
      <Section title="Account" note={`Signed in as ${me}`}>
        {onSignOut && <Button onClick={onSignOut}>Sign out</Button>}
      </Section>
      <Section
        title="Glossary"
        note="The words on bills, EOBs and plans, in plain language, and a walk through an EOB."
      >
        <a href="/glossary" className={buttonClass("secondary")}>
          <Icon name="book" />
          Open the glossary
        </a>
      </Section>
      <Section
        title="Preventive care"
        note="The checkups, screenings and vaccines most plans cover at no cost, and what to do if one is billed."
      >
        <a href="/preventive" className={buttonClass("secondary")}>
          <Icon name="shield" />
          See what is covered
        </a>
      </Section>
      <Section title="Coming soon">
        <ul className="space-y-2 text-sm text-muted">
          <li>
            <span className="font-semibold">Email forwarding.</span> Forward bills and EOBs to a
            private address and they show up in Chat.
          </li>
          {COMING_SOON.map((feature) => (
            // The sidebar lists these from md up.
            <li key={feature} className="font-semibold md:hidden">
              {feature}
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
}

/** Who can sign in and see this Entity. Its owner invites and removes; a member can leave. */
function Members({
  entity,
  members,
  me,
  actions,
}: { entity: string; members: Member[]; me: string; actions: Actions }) {
  const [email, setEmail] = useState("");
  const { error, run } = useWrite();
  const isOwner = members.some((m) => m.role === "owner" && m.email === me);
  const valid = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) && !members.some((m) => m.email === email);
  return (
    <Section title="Members" note={`People who can sign in and see ${entity}.`}>
      <ul className={rowsClass}>
        {members.map((m) => (
          <li key={m.userId} className={rowClass}>
            <span className="min-w-0 flex-1 truncate">{m.email}</span>
            <Pill tone={m.role === "owner" ? "pine" : "stone"}>
              {m.role === "owner" ? "Owner" : "Member"}
            </Pill>
            {m.role === "member" && (isOwner || m.email === me) && (
              <Button variant="danger" onClick={() => run(() => actions.removeMember(m.userId))}>
                {m.email === me ? "Leave" : "Remove"}
              </Button>
            )}
          </li>
        ))}
      </ul>
      {isOwner && (
        // A form, so Enter in the box does what the button does.
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (valid)
              run(
                () => actions.addMember(email),
                () => setEmail(""),
              );
          }}
        >
          <div className="min-w-0 flex-1">
            <Field label="Invite by email">
              {(control) => (
                <input
                  {...control}
                  type="email"
                  autoComplete="off"
                  className={inputClass}
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                />
              )}
            </Field>
          </div>
          <Button type="submit" className="min-h-11" disabled={!valid}>
            Add member
          </Button>
        </form>
      )}
      {error && <Notice>{error}</Notice>}
    </Section>
  );
}

/** The people expenses are for: names on the Entity, not logins. */
export function People({ people, actions }: { people: string[]; actions: Actions }) {
  const [adding, setAdding] = useState("");
  const [editing, setEditing] = useState<string>();
  const [name, setName] = useState("");
  const { error, run } = useWrite();
  const taken = (n: string) => people.some((p) => p.toLowerCase() === n.trim().toLowerCase());

  return (
    <Section
      title="Patients"
      note="The people expenses are for. Renaming changes the name on every expense and plan."
    >
      {people.length === 0 && (
        <p className="text-sm text-muted">No one yet. Add the first person below.</p>
      )}
      <ul className={people.length > 0 ? rowsClass : ""}>
        {people.map((p) =>
          editing === p ? (
            <li key={p}>
              <form
                className={rowClass}
                onSubmit={(e) => {
                  e.preventDefault();
                  if (name.trim() && (name.trim() === p || !taken(name)))
                    run(
                      () => actions.renamePerson(p, name.trim()),
                      () => setEditing(undefined),
                    );
                }}
              >
                <input
                  aria-label="Name"
                  className={`${inputClass} min-w-0 flex-1 basis-40`}
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                />
                <Button variant="ghost" onClick={() => setEditing(undefined)}>
                  Cancel
                </Button>
                <Button
                  type="submit"
                  variant="primary"
                  disabled={!name.trim() || (name.trim() !== p && taken(name))}
                >
                  Save
                </Button>
              </form>
            </li>
          ) : (
            <li key={p} className={rowClass}>
              <Avatar name={p} index={people.indexOf(p)} />
              <span className="min-w-0 flex-1 truncate">{p}</span>
              <Button
                variant="ghost"
                onClick={() => {
                  setEditing(p);
                  setName(p);
                }}
              >
                Rename
              </Button>
              <Button variant="danger" onClick={() => run(() => actions.removePerson(p))}>
                Remove
              </Button>
            </li>
          ),
        )}
      </ul>
      <form
        className="flex items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          if (adding.trim() && !taken(adding))
            run(
              () => actions.addPerson(adding.trim()),
              () => setAdding(""),
            );
        }}
      >
        <div className="min-w-0 flex-1">
          <Field label="New patient">
            {(control) => (
              <input
                {...control}
                className={inputClass}
                value={adding}
                onChange={(e) => setAdding(e.target.value)}
              />
            )}
          </Field>
        </div>
        <Button type="submit" className="min-h-11" disabled={!adding.trim() || taken(adding)}>
          Add patient
        </Button>
      </form>
      {error && <Notice>{error}</Notice>}
    </Section>
  );
}

/** Which model reads what is sent in Chat, on the User's own key. */
export function Assistant({
  modelKey,
  onSaveKey,
  onRemoveKey,
}: Pick<Props, "modelKey" | "onSaveKey" | "onRemoveKey">) {
  const [key, setKey] = useState("");
  const { error, run } = useWrite();
  const facts: [string, ReactNode][] = [
    ["Provider", "OpenRouter, zero-data-retention endpoints only"],
    ["Model", modelKey?.provider ?? "OpenRouter"],
    ["What's sent", "Your chat messages and the files you attach"],
    ["Retention", "None at the provider; files stay in Amicus"],
  ];
  return (
    <Section title="Assistant" note="The model that reads documents and answers in Chat.">
      <dl className={rowsClass}>
        {facts.map(([label, value]) => (
          <div key={label} className={rowClass}>
            <dt className="w-28 shrink-0 text-sm text-muted">{label}</dt>
            <dd className="min-w-0 flex-1 basis-48">{value}</dd>
          </div>
        ))}
        <div className={rowClass}>
          <dt className="w-28 shrink-0 text-sm text-muted">Your key</dt>
          <dd className="min-w-0 flex-1 basis-48">
            {modelKey?.hint ? (
              `OpenRouter key ending ${modelKey.hint}`
            ) : (
              <span className="text-muted">None saved</span>
            )}
          </dd>
          {modelKey?.hint && onRemoveKey && (
            <Button variant="danger" onClick={() => run(onRemoveKey)}>
              Remove
            </Button>
          )}
        </div>
      </dl>
      {onSaveKey && (
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <Field
              label="OpenRouter key"
              hint="Your own key, starting sk-or-. It is checked with OpenRouter, stored encrypted and never shown again."
            >
              {(control) => (
                <input
                  {...control}
                  type="password"
                  autoComplete="off"
                  className={inputClass}
                  value={key}
                  onChange={(e) => setKey(e.target.value)}
                />
              )}
            </Field>
          </div>
          <Button
            className="mt-7 min-h-11"
            disabled={!key.startsWith("sk-or-")}
            onClick={() =>
              run(
                () => onSaveKey(key),
                () => setKey(""),
              )
            }
          >
            Save key
          </Button>
        </div>
      )}
      {error && <Notice>{error}</Notice>}
    </Section>
  );
}
