import { type ReactNode, useState } from "react";
import { Chip, Soon } from "../../ui";
import type { Actions } from "../actions";
import type { ModelKey, Plan, PlanActions } from "../chat/types";
import type { Member } from "../domain";
import { PlanReview } from "../plans/PlanReview";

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
}: Props) {
  const [email, setEmail] = useState("");
  const [key, setKey] = useState("");
  const [error, setError] = useState("");
  const isOwner = members.some((m) => m.role === "owner" && m.email === me);
  const valid = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) && !members.some((m) => m.email === email);
  const run = async (write: () => Promise<void>) => {
    setError("");
    try {
      await write();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
  };

  return (
    <section>
      <h1>Settings</h1>
      <p className="sub">{entity}</p>
      <div className="split">
        <div className="card">
          <h2>Entity members</h2>
          <ul className="clean">
            {members.map((m) => (
              <li key={m.userId}>
                <span>{m.email}</span>
                <span className="toolbar">
                  <Chip>{m.role}</Chip>
                  {m.role === "member" && (isOwner || m.email === me) && (
                    <button
                      type="button"
                      className="btn ghost"
                      style={{ padding: "1px 8px", fontSize: 12 }}
                      onClick={() => run(() => actions.removeMember(m.userId))}
                    >
                      {m.email === me ? "Leave" : "Remove"}
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
          {isOwner && (
            <div className="toolbar" style={{ marginTop: 10 }}>
              <input
                className="grow"
                aria-label="Email to invite"
                placeholder="email to invite"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
              />
              <button
                type="button"
                className="btn ghost"
                disabled={!valid}
                onClick={() => run(() => actions.addMember(email)).then(() => setEmail(""))}
              >
                Add member
              </button>
            </div>
          )}
          {error && <p className="err">{error}</p>}
          <h2 style={{ marginTop: 16 }}>Patients</h2>
          <People people={people} actions={actions} />
          <h2 style={{ marginTop: 16 }}>Coverage</h2>
          {plans.length === 0 ? (
            <p className="muted">
              Attach your plan's Summary of Benefits and Coverage in Chat so Amicus knows your
              deductible and what you pay.
            </p>
          ) : (
            <ul className="clean">
              {plans.map((p) => (
                <li key={p.id}>
                  <span>
                    {p.payer} {p.name} · {p.covered_members.join(", ") || "no one yet"}
                  </span>
                  <Chip tone={p.status === "confirmed" ? "ok" : "wait"}>{p.status}</Chip>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="card">
          <h2>AI</h2>
          <div className="kv">
            <div>Provider</div>
            <div>OpenRouter, zero-data-retention endpoints only</div>
            <div>Model</div>
            <div>{modelKey?.provider ?? "OpenRouter"}</div>
            <div>Your key</div>
            <div>
              {modelKey?.hint ? (
                <span className="toolbar">
                  <span className="grow">OpenRouter key ending {modelKey.hint}</span>
                  {onRemoveKey && (
                    <button
                      type="button"
                      className="btn ghost"
                      style={{ padding: "1px 8px", fontSize: 12 }}
                      onClick={() => run(onRemoveKey)}
                    >
                      Remove
                    </button>
                  )}
                </span>
              ) : (
                <span className="muted">None saved</span>
              )}
            </div>
            <div>What's sent</div>
            <div>Your chat messages and the files you attach</div>
            <div>Retention</div>
            <div>None at the provider; files stay in Amicus</div>
          </div>
          {onSaveKey && (
            <div className="toolbar" style={{ marginTop: 10 }}>
              <input
                className="grow"
                type="password"
                autoComplete="off"
                aria-label="OpenRouter key"
                placeholder="sk-or-… your own OpenRouter key"
                value={key}
                onChange={(e) => setKey(e.target.value)}
              />
              <button
                type="button"
                className="btn ghost"
                disabled={!key.startsWith("sk-or-")}
                onClick={() => run(() => onSaveKey(key)).then(() => setKey(""))}
              >
                Save key
              </button>
            </div>
          )}
          <p className="muted" style={{ fontSize: 12 }}>
            Your key is checked with OpenRouter, stored encrypted and never shown again.
          </p>
          <h2 style={{ marginTop: 16 }}>Email forwarding</h2>
          <div className="toolbar soon-item">
            <span className="muted grow">
              Forward bills and EOBs to a private address and they show up in chat.
            </span>
            <Soon label="coming soon" />
          </div>
        </div>
      </div>
      {agents}
      <div className="card toolbar" style={{ marginTop: 16 }}>
        <span className="grow">
          <b>Account</b> <span className="muted">· signed in as {me}</span>
        </span>
        {onSignOut && (
          <button type="button" className="btn ghost" onClick={onSignOut}>
            Sign out
          </button>
        )}
      </div>
      {planActions &&
        plans.map((p) => (
          <div key={p.id} style={{ marginTop: 16 }}>
            <PlanReview plan={p} people={people} actions={planActions} />
          </div>
        ))}
    </section>
  );
}

/** The people expenses are for: names on the Entity, not logins. */
function People({ people, actions }: { people: string[]; actions: Actions }) {
  const [adding, setAdding] = useState("");
  const [editing, setEditing] = useState<string>();
  const [name, setName] = useState("");
  const [error, setError] = useState("");
  const run = async (write: () => Promise<void>, done: () => void) => {
    setError("");
    try {
      await write();
      done();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
  };
  const taken = (n: string) => people.some((p) => p.toLowerCase() === n.trim().toLowerCase());

  return (
    <>
      <ul className="clean">
        {people.map((p) =>
          editing === p ? (
            <li key={p}>
              <input aria-label="Name" value={name} onChange={(e) => setName(e.target.value)} />
              <span className="toolbar">
                <button type="button" className="btn ghost" onClick={() => setEditing(undefined)}>
                  Cancel
                </button>
                <button
                  type="button"
                  className="btn"
                  disabled={!name.trim() || (name.trim() !== p && taken(name))}
                  onClick={() =>
                    run(
                      () => actions.renamePerson(p, name.trim()),
                      () => setEditing(undefined),
                    )
                  }
                >
                  Save
                </button>
              </span>
            </li>
          ) : (
            <li key={p}>
              <span>{p}</span>
              <span className="toolbar">
                <button
                  type="button"
                  className="btn ghost"
                  onClick={() => {
                    setEditing(p);
                    setName(p);
                  }}
                >
                  Rename
                </button>
                <button
                  type="button"
                  className="btn ghost"
                  onClick={() =>
                    run(
                      () => actions.removePerson(p),
                      () => {},
                    )
                  }
                >
                  Remove
                </button>
              </span>
            </li>
          ),
        )}
      </ul>
      <div className="toolbar" style={{ marginTop: 8 }}>
        <input
          aria-label="New patient"
          placeholder="Add a patient"
          value={adding}
          onChange={(e) => setAdding(e.target.value)}
        />
        <button
          type="button"
          className="btn ghost"
          disabled={!adding.trim() || taken(adding)}
          onClick={() =>
            run(
              () => actions.addPerson(adding.trim()),
              () => setAdding(""),
            )
          }
        >
          Add patient
        </button>
      </div>
      <p className="muted">Renaming changes the name on every expense and plan.</p>
      {error && <p className="err">{error}</p>}
    </>
  );
}
