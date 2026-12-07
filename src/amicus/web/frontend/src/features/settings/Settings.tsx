import { useState } from "react";
import { Chip, Soon } from "../../ui";
import type { Actions } from "../actions";
import type { Member } from "../domain";

interface Props {
  entity: string;
  members: Member[];
  people: string[];
  actions: Actions;
  /** The signed-in User's email, to tell owner from member. */
  me: string;
}

export function Settings({ entity, members, people, actions, me }: Props) {
  const [email, setEmail] = useState("");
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
          <h2 style={{ marginTop: 16 }}>People on visits</h2>
          <p className="muted">{people.join(" · ")}</p>
          <h2 style={{ marginTop: 16 }}>Coverage</h2>
          <div className="toolbar soon-item">
            <span className="muted grow">
              Upload your benefits summary so Amicus knows your deductible and out-of-network rules.
            </span>
            <button type="button" className="btn" disabled>
              Upload plan PDF <Soon />
            </button>
          </div>
        </div>
        <div className="card">
          <h2>AI</h2>
          <div className="kv">
            <div>Provider</div>
            <div>OpenRouter, zero-data-retention endpoints only</div>
            <div>Your key</div>
            <div className="muted">
              Added in the next slice <Soon label="next slice" />
            </div>
            <div>What's sent</div>
            <div>Your chat messages and the files you attach</div>
            <div>Retention</div>
            <div>None at the provider; files stay in Amicus</div>
          </div>
          <h2 style={{ marginTop: 16 }}>Email forwarding</h2>
          <div className="toolbar soon-item">
            <span className="muted grow">
              Forward bills and EOBs to a private address and they show up in chat.
            </span>
            <Soon label="coming soon" />
          </div>
        </div>
      </div>
    </section>
  );
}
