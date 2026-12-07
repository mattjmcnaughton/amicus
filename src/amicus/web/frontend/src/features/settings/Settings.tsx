import { useState } from "react";
import { Chip, Soon } from "../../ui";

interface Member {
  email: string;
  role: "owner" | "member";
}

export function Settings({
  entity,
  members: initial,
  people,
}: { entity: string; members: Member[]; people: string[] }) {
  const [members, setMembers] = useState(initial);
  const [email, setEmail] = useState("");
  const valid = /^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(email) && !members.some((m) => m.email === email);

  return (
    <section>
      <h1>Settings</h1>
      <p className="sub">{entity}</p>
      <div className="split">
        <div className="card">
          <h2>Entity members</h2>
          <ul className="clean">
            {members.map((m) => (
              <li key={m.email}>
                <span>{m.email}</span>
                <span className="toolbar">
                  <Chip>{m.role}</Chip>
                  {m.role === "member" && (
                    <button
                      type="button"
                      className="btn ghost"
                      style={{ padding: "1px 8px", fontSize: 12 }}
                      onClick={() => setMembers(members.filter((x) => x !== m))}
                    >
                      Remove
                    </button>
                  )}
                </span>
              </li>
            ))}
          </ul>
          <div className="toolbar" style={{ marginTop: 10 }}>
            <input
              className="grow"
              placeholder="email to invite"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
            <button
              type="button"
              className="btn ghost"
              disabled={!valid}
              onClick={() => {
                setMembers([...members, { email, role: "member" }]);
                setEmail("");
              }}
            >
              Add member
            </button>
          </div>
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
            <div>Model</div>
            <div>openai/gpt-6-luna</div>
            <div>Your key</div>
            <div>•••• saved, encrypted</div>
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
