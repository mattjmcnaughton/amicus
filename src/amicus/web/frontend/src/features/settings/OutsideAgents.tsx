import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import {
  Button,
  Card,
  Choice,
  Field,
  Notice,
  Pill,
  Section,
  Segmented,
  inputClass,
  rowClass,
  rowsClass,
} from "../../kit";
import {
  type AgentKey,
  type AgentSettings,
  type AgentWrite,
  type OutsideAccess,
  type OutsideMode,
  answerAgentWrite,
  createAgentKey,
  getAgentKeys,
  getAgentSettings,
  getAgentWrites,
  revokeAgentKey,
  saveAgentSettings,
} from "../api";
import { money } from "../domain";

const ACCESS: [OutsideAccess, string, string][] = [
  ["summaries", "Summaries", "Totals, deductible progress and cost estimates only"],
  ["full", "Full access", "Every expense, plan, document, proposal and chat"],
];

const MODES: [OutsideMode, string, string][] = [
  ["read_only", "Read only", "Agents can't change anything"],
  ["ask_first", "Ask first", "Changes wait here for you to apply or decline"],
  ["apply_directly", "Apply directly", "Changes save at once, as if you made them"],
];

export type Client = "claude" | "claude_code" | "amp" | "other";

const CLIENTS: [Client, string][] = [
  ["claude", "Claude app"],
  ["claude_code", "Claude Code"],
  ["amp", "Amp"],
  ["other", "Other"],
];

/** Stands in for the key in a snippet until one is created. */
export const KEY_PLACEHOLDER = "YOUR_AMICUS_KEY";

/**
 * How to connect one client: the steps, and the text to paste. Apps that sign in
 * (OAuth) need only the address; command-line clients take a key.
 */
export function connectSteps(
  client: Client,
  serverUrl: string,
  key = KEY_PLACEHOLDER,
): { usesKey: boolean; steps: string[]; snippet: string } {
  switch (client) {
    case "claude":
      return {
        usesKey: false,
        steps: [
          "In Claude (claude.ai, desktop or mobile), open Settings › Connectors and choose Add custom connector.",
          "Name it Amicus and paste this address.",
          "Choose Connect. Amicus opens in your browser: pick this Entity and approve.",
        ],
        snippet: serverUrl,
      };
    case "claude_code":
      return {
        usesKey: true,
        steps: ["Create a key below.", "Run this in a terminal, then start Claude Code."],
        snippet: `claude mcp add --transport http amicus ${serverUrl} --header "Authorization: Bearer ${key}"`,
      };
    case "amp":
      return {
        usesKey: true,
        steps: [
          "Create a key below.",
          "Run this in a terminal. Amp stores the key encrypted and offers Amicus in every thread, on your computer and in orbs.",
        ],
        snippet: `printf %s '${key}' | amp mcp remote --personal add Amicus ${serverUrl} --auth bearer --bearer-token-file -`,
      };
    case "other":
      return {
        usesKey: true,
        steps: [
          "Add a remote MCP server (Streamable HTTP) at this address.",
          "Either sign in with OAuth, if the client supports Client ID Metadata Documents, or create a key below and send it as a Bearer token.",
        ],
        snippet: `URL: ${serverUrl}\nAuthorization: Bearer ${key}`,
      };
  }
}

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
  const [client, setClient] = useState<Client>("claude");
  // Until someone types a name, a new key is named after its agent.
  const [name, setName] = useState<string>();
  const [shown, setShown] = useState<string>();
  const [copied, setCopied] = useState<string>();
  const clientLabel = CLIENTS.find(([c]) => c === client)?.[1] ?? "";
  const connect = connectSteps(client, serverUrl, shown);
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
      <h3 className="pt-2 font-semibold">Connect an agent</h3>
      <Segmented
        legend="Your agent"
        value={client}
        options={CLIENTS}
        onChange={(next) => {
          setClient(next);
          setShown(undefined);
        }}
      />
      <ol className="list-decimal space-y-1 pl-5 text-sm">
        {connect.steps.map((step) => (
          <li key={step}>{step}</li>
        ))}
      </ol>
      {connect.usesKey && !shown && (
        <div className="flex items-start gap-2">
          <div className="min-w-0 flex-1">
            <Field label="Key name" hint="So you can tell keys apart, such as Amp on my laptop.">
              {(control) => (
                <input
                  {...control}
                  className={inputClass}
                  maxLength={64}
                  value={name ?? clientLabel}
                  onChange={(e) => setName(e.target.value)}
                />
              )}
            </Field>
          </div>
          <Button
            className="mt-7 min-h-11"
            disabled={!(name ?? clientLabel).trim()}
            onClick={() =>
              run(async () => {
                setShown(await onCreateKey((name ?? clientLabel).trim()));
                setName(undefined);
              })
            }
          >
            Create key
          </Button>
        </div>
      )}
      <Card tone={shown ? "pine" : "plain"} className="space-y-2">
        {shown && (
          <output className="block font-semibold">
            Your new key is in the command below. Copy it now: Amicus won't show it again.
          </output>
        )}
        <pre className="whitespace-pre-wrap [overflow-wrap:anywhere] rounded-xl bg-ground-deep px-3 py-2 font-mono text-xs">
          {connect.snippet}
        </pre>
        <div className="flex gap-2">
          <Button
            variant={shown || !connect.usesKey ? "primary" : "secondary"}
            onClick={async () => {
              await navigator.clipboard?.writeText(connect.snippet);
              setCopied(connect.snippet);
            }}
          >
            {copied === connect.snippet ? "Copied" : "Copy"}
          </Button>
          {shown && (
            <Button variant="ghost" onClick={() => setShown(undefined)}>
              Done
            </Button>
          )}
        </div>
      </Card>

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
