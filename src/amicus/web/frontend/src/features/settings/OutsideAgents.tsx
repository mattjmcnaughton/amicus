import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Button,
  Card,
  Field,
  Notice,
  Pill,
  Section,
  inputClass,
  rowClass,
  rowsClass,
} from "../../kit";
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
    <fieldset className="min-w-0 space-y-1" disabled={disabled}>
      <legend className="mb-1.5 text-sm font-semibold">{legend}</legend>
      {options.map(([key, label, help]) => (
        <label
          key={key}
          className={`flex items-start gap-3 rounded-2xl px-3 py-2.5 transition-colors duration-150 ${
            value === key ? "bg-pine-soft" : disabled ? "" : "hover:bg-ground-deep"
          } ${disabled ? "" : "cursor-pointer"}`}
        >
          <input
            type="radio"
            name={legend}
            checked={value === key}
            onChange={() => onChange(key)}
            className="mt-1 size-4 shrink-0 accent-[var(--color-pine)]"
          />
          <span className="min-w-0">
            <span className="block font-semibold">{label}</span>
            <span className="block text-sm text-muted">{help}</span>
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
    <Section
      title="Outside agents (MCP)"
      note="Connect an agent you already use, such as Amp or Claude, to this Entity. What it reads goes to that agent's own AI provider, which Amicus doesn't control."
    >
      {writes.length > 0 && (
        // What an agent asked to change waits for a yes, like a proposal in Chat.
        <Card tone="plum" className="space-y-1">
          <h3 className="font-semibold">Waiting for you</h3>
          <ul className="divide-y divide-plum/20">
            {writes.map((w) => (
              <li key={w.id} className={rowClass}>
                <span className="min-w-0 flex-1 basis-48">
                  <span className="block font-semibold">{w.label}</span>
                  <span className="block text-sm text-muted">From {w.agent}</span>
                  <span className="block text-sm [overflow-wrap:anywhere]">
                    {describe(w.arguments)}
                  </span>
                </span>
                <Button variant="primary" onClick={() => run(() => onAnswer(w.id, "apply"))}>
                  Apply
                </Button>
                <Button variant="ghost" onClick={() => run(() => onAnswer(w.id, "decline"))}>
                  Decline
                </Button>
              </li>
            ))}
          </ul>
        </Card>
      )}
      <dl className={rowsClass}>
        <div className={rowClass}>
          <dt className="w-28 shrink-0 text-sm text-muted">Server</dt>
          <dd className="min-w-0 flex-1 basis-48">
            <code className="break-all font-mono text-xs">{serverUrl}</code>
          </dd>
        </div>
      </dl>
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
      {!isOwner && <p className="text-sm text-muted">Only the Entity's owner can change these.</p>}

      <h3 className="pt-2 text-sm font-semibold">Your keys and connected apps</h3>
      {keys.length === 0 ? (
        <p className="text-sm text-muted">None yet.</p>
      ) : (
        <ul className={rowsClass}>
          {keys.map((k) => (
            <li key={k.id} className={rowClass}>
              <span className="min-w-0 flex-1">
                <span className="block font-semibold">{k.name}</span>
                <span className="block text-sm text-muted">
                  {k.kind === "connection" ? `App at ${k.client_host}` : `Key ending ${k.hint}`}
                  {" · "}
                  {k.last_used_at
                    ? `last used ${new Date(k.last_used_at).toLocaleDateString()}`
                    : "never used"}
                </span>
              </span>
              <Pill tone="sky">{k.kind === "connection" ? "App" : "Key"}</Pill>
              <Button variant="danger" onClick={() => run(() => onRevokeKey(k.id))}>
                Revoke
              </Button>
            </li>
          ))}
        </ul>
      )}
      {shown && (
        <Card tone="pine" className="space-y-2">
          <output className="block space-y-2">
            <p className="font-semibold">
              Copy this key into your agent's settings now. It won't be shown again.
            </p>
            <code className="block break-all rounded-xl bg-card px-3 py-2 font-mono text-xs">
              {shown}
            </code>
          </output>
          <div className="flex gap-2">
            <Button variant="primary" onClick={() => navigator.clipboard?.writeText(shown)}>
              Copy
            </Button>
            <Button variant="ghost" onClick={() => setShown(undefined)}>
              Done
            </Button>
          </div>
        </Card>
      )}
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <Field
            label="Key name"
            hint="Such as Amp on my laptop. Apps such as claude.ai connect by signing in instead, and appear here once you approve them."
          >
            {(control) => (
              <input
                {...control}
                className={inputClass}
                maxLength={64}
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            )}
          </Field>
        </div>
        <Button
          className="mt-7 min-h-11"
          disabled={!name.trim()}
          onClick={() =>
            run(async () => {
              setShown(await onCreateKey(name.trim()));
              setName("");
            })
          }
        >
          Create key
        </Button>
      </div>
      {error && <Notice>{error}</Notice>}
    </Section>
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
