import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Chip } from "../../ui";
import { money } from "../domain";
import {
  type AgentKey,
  type AgentSettings,
  type AgentWrite,
  answerAgentWrite,
  getAgentWrites,
  createAgentKey,
  getAgentKeys,
  getAgentSettings,
  type OutsideAccess,
  type OutsideMode,
  revokeAgentKey,
  saveAgentSettings,
} from "../api";

const ACCESS: [OutsideAccess, string, string][] = [
  ["summaries", "Summaries", "Totals, deductible progress and cost estimates only"],
  ["full", "Full access", "Every expense, plan, document, proposal and chat"],
];

const MODES: [OutsideMode, string, string][] = [
  ["read_only", "Read only", "Agents can't change anything"],
  ["ask_first", "Ask first", "Changes wait here for you to apply or decline"],
  ["apply_directly", "Apply directly", "Changes save at once, as if you made them"],
];

interface Props {
  /** The MCP server's address, for the agent's settings. */
  serverUrl: string;
  settings: AgentSettings;
  keys: AgentKey[];
  /** Changes agents asked for that wait for an answer. */
  writes: AgentWrite[];
  onAnswer: (id: string, answer: "apply" | "decline") => Promise<void>;
  /** Only the Entity's owner changes what agents may do. */
  isOwner: boolean;
  onChangeSettings: (settings: AgentSettings) => Promise<void>;
  /** Returns the new key, shown here once. */
  onCreateKey: (name: string) => Promise<string>;
  onRevokeKey: (id: string) => Promise<void>;
}

const CENTS = /amount|paid|applied|copayment|coinsurance|responsibility/;

/** A change's arguments in words: its fields, amounts in dollars, IDs left out. */
export function describe(args: Record<string, unknown>): string {
  const parts: string[] = [];
  const add = (key: string, value: unknown) => {
    if (value === null || value === "" || key === "id" || key.endsWith("_id")) return;
    if (Array.isArray(value)) parts.push(`${value.length} ${key.replace(/_/g, " ")}`);
    else if (typeof value === "object")
      for (const [k, v] of Object.entries(value as Record<string, unknown>)) add(k, v);
    else if (typeof value === "number" && CENTS.test(key))
      parts.push(`${key.replace(/_/g, " ")} ${money(value)}`);
    else parts.push(`${key.replace(/_/g, " ")} ${String(value)}`);
  };
  for (const [k, v] of Object.entries(args)) add(k, v);
  return parts.join(" · ");
}

function Choice<T extends string>({
  legend,
  options,
  value,
  disabled,
  onChange,
}: {
  legend: string;
  options: [T, string, string][];
  value: T;
  disabled: boolean;
  onChange: (value: T) => void;
}) {
  return (
    <fieldset className="clean" style={{ border: 0, padding: 0, margin: "10px 0 0" }}>
      <legend style={{ fontWeight: 600, marginBottom: 4 }}>{legend}</legend>
      {options.map(([key, label, help]) => (
        <label key={key} className="toolbar" style={{ alignItems: "baseline", padding: "2px 0" }}>
          <input
            type="radio"
            name={legend}
            checked={value === key}
            disabled={disabled}
            onChange={() => onChange(key)}
          />
          <span>
            {label} <span className="muted">· {help}</span>
          </span>
        </label>
      ))}
    </fieldset>
  );
}

/** Settings for agents outside Amicus (Amp, Claude) that connect over MCP. */
export function OutsideAgents({
  serverUrl,
  settings,
  keys,
  writes,
  onAnswer,
  isOwner,
  onChangeSettings,
  onCreateKey,
  onRevokeKey,
}: Props) {
  const [name, setName] = useState("");
  const [shown, setShown] = useState<string>();
  const [error, setError] = useState("");
  const run = async (write: () => Promise<void>) => {
    setError("");
    try {
      await write();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
    }
  };

  return (
    <div className="card" style={{ marginTop: 16 }}>
      <h2>Outside agents (MCP)</h2>
      <p className="muted">
        Connect an agent you already use, such as Amp or Claude, to this Entity. What it reads goes
        to that agent's own AI provider, which Amicus doesn't control.
      </p>
      {writes.length > 0 && (
        <>
          <h2 style={{ marginTop: 12 }}>Waiting for you</h2>
          <ul className="clean">
            {writes.map((w) => (
              <li key={w.id} style={{ alignItems: "flex-start" }}>
                <span>
                  {w.label} <span className="muted">· from {w.agent}</span>
                  <br />
                  <span className="muted" style={{ fontSize: 13 }}>
                    {describe(w.arguments)}
                  </span>
                </span>
                <span className="toolbar">
                  <button
                    type="button"
                    className="btn"
                    style={{ padding: "1px 10px", fontSize: 12 }}
                    onClick={() => run(() => onAnswer(w.id, "apply"))}
                  >
                    Apply
                  </button>
                  <button
                    type="button"
                    className="btn ghost"
                    style={{ padding: "1px 10px", fontSize: 12 }}
                    onClick={() => run(() => onAnswer(w.id, "decline"))}
                  >
                    Decline
                  </button>
                </span>
              </li>
            ))}
          </ul>
        </>
      )}
      <div className="kv" style={{ marginTop: 8 }}>
        <div>Server</div>
        <div>
          <code>{serverUrl}</code>
        </div>
      </div>
      <Choice
        legend="What agents can read"
        options={ACCESS}
        value={settings.outside_access}
        disabled={!isOwner}
        onChange={(outside_access) => run(() => onChangeSettings({ ...settings, outside_access }))}
      />
      <Choice
        legend="What happens when an agent makes a change"
        options={MODES}
        value={settings.outside_mode}
        disabled={!isOwner}
        onChange={(outside_mode) => run(() => onChangeSettings({ ...settings, outside_mode }))}
      />
      {!isOwner && <p className="muted">Only the Entity's owner can change these.</p>}

      <h2 style={{ marginTop: 16 }}>Your keys and connected apps</h2>
      {keys.length === 0 ? (
        <p className="muted">None yet.</p>
      ) : (
        <ul className="clean">
          {keys.map((k) => (
            <li key={k.id}>
              <span>
                {k.name}{" "}
                <span className="muted">
                  · {k.kind === "connection" ? `app at ${k.client_host}` : `key ending ${k.hint}`}
                  {" · "}
                  {k.last_used_at
                    ? `last used ${new Date(k.last_used_at).toLocaleDateString()}`
                    : "never used"}
                </span>
              </span>
              <span className="toolbar">
                <Chip>{k.kind === "connection" ? "app" : "key"}</Chip>
                <button
                  type="button"
                  className="btn ghost"
                  style={{ padding: "1px 8px", fontSize: 12 }}
                  onClick={() => run(() => onRevokeKey(k.id))}
                >
                  Revoke
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {shown && (
        <output className="card" style={{ display: "block", marginTop: 10 }}>
          <p>Copy this key into your agent's settings now. It won't be shown again.</p>
          <div className="toolbar">
            <code className="grow" style={{ wordBreak: "break-all" }}>
              {shown}
            </code>
            <button
              type="button"
              className="btn ghost"
              onClick={() => navigator.clipboard?.writeText(shown)}
            >
              Copy
            </button>
            <button type="button" className="btn ghost" onClick={() => setShown(undefined)}>
              Done
            </button>
          </div>
        </output>
      )}
      <div className="toolbar" style={{ marginTop: 10 }}>
        <input
          className="grow"
          aria-label="Key name"
          placeholder="name, such as Amp on my laptop"
          maxLength={64}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button
          type="button"
          className="btn ghost"
          disabled={!name.trim()}
          onClick={() =>
            run(async () => {
              setShown(await onCreateKey(name.trim()));
              setName("");
            })
          }
        >
          Create key
        </button>
      </div>
      <p className="muted" style={{ fontSize: 12 }}>
        Apps such as claude.ai connect by signing in instead, and appear here once you approve them.
      </p>
      {error && <p className="err">{error}</p>}
    </div>
  );
}

/** `OutsideAgents` on the API for one Entity. */
export function LiveOutsideAgents({ entityId, isOwner }: { entityId: string; isOwner: boolean }) {
  const queryClient = useQueryClient();
  const settings = useQuery({
    queryKey: ["agent-settings", entityId],
    queryFn: () => getAgentSettings(entityId),
  });
  const keys = useQuery({
    queryKey: ["agent-keys", entityId],
    queryFn: () => getAgentKeys(entityId),
  });
  const writes = useQuery({
    queryKey: ["agent-writes", entityId],
    queryFn: () => getAgentWrites(entityId),
  });
  if (!settings.data || !keys.data) return null;
  const refresh = (name: string) => queryClient.invalidateQueries({ queryKey: [name, entityId] });
  return (
    <OutsideAgents
      serverUrl={`${window.location.origin}/mcp`}
      settings={settings.data}
      keys={keys.data}
      writes={writes.data ?? []}
      onAnswer={async (id, answer) => {
        await answerAgentWrite(entityId, id, answer);
        // An applied change may touch any record of the Entity.
        await queryClient.invalidateQueries({ predicate: (q) => q.queryKey[1] === entityId });
      }}
      isOwner={isOwner}
      onChangeSettings={async (next) => {
        await saveAgentSettings(entityId, next);
        await refresh("agent-settings");
      }}
      onCreateKey={async (name) => {
        const created = await createAgentKey(entityId, name);
        await refresh("agent-keys");
        return created.key;
      }}
      onRevokeKey={async (id) => {
        await revokeAgentKey(entityId, id);
        await refresh("agent-keys");
      }}
    />
  );
}
