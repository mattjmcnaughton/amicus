import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Choice, Notice, Section } from "../../kit";
import {
  type ChatAccess as Access,
  type ChatSettings,
  getChatSettings,
  saveChatSettings,
} from "../api";

const OPTIONS: [Access, string, string][] = [
  [
    "summaries",
    "Summaries",
    "Deductible progress, totals, cost estimates and term definitions only",
  ],
  [
    "full",
    "Full access",
    "Every visit, claim, payment, plan and document, so it can explain a bill and cite it",
  ],
];

const WEB_OPTIONS: ["off" | "on", string, string][] = [
  ["off", "Off", "Chat answers only from what Amicus has"],
  [
    "on",
    "On",
    "Chat may look up general facts, such as a No Surprises Act rule or a drug's cash price, and links the pages it used",
  ],
];

/** What Amicus's own chat may read, and whether it may search the web. Only the Entity's owner changes them. */
export function ChatAccess({
  value,
  isOwner,
  onChange,
}: {
  value: ChatSettings;
  isOwner: boolean;
  onChange: (next: ChatSettings) => Promise<void>;
}) {
  const [error, setError] = useState("");
  const save = async (next: ChatSettings) => {
    setError("");
    try {
      await onChange(next);
    } catch {
      setError("The setting could not be saved. Try again.");
    }
  };
  return (
    <Section
      title="Chat"
      note={
        isOwner
          ? "What Amicus's assistant may read to answer questions here. It uses your own OpenRouter key on zero-data-retention endpoints."
          : "What Amicus's assistant may read here. Only the owner can change this."
      }
    >
      <Choice
        legend="Chat may read"
        options={OPTIONS}
        value={value.chat_access}
        disabled={!isOwner}
        onChange={(chat_access) => save({ ...value, chat_access })}
      />
      <div id="web-search" className="scroll-mt-6 space-y-2">
        <Choice
          legend="Web search"
          options={WEB_OPTIONS}
          value={value.web_search ? "on" : "off"}
          disabled={!isOwner}
          onChange={(next) => save({ ...value, web_search: next === "on" })}
        />
        <Notice tone="honey">
          Searches go to Exa, the search provider, which may keep what was searched. Before anything
          is sent, Amicus refuses a search that holds a name, an amount, a date or an ID number, and
          each answer shows exactly what it searched.
        </Notice>
      </div>
      {error && <Notice>{error}</Notice>}
    </Section>
  );
}

/** `ChatAccess` on the API for one Entity. */
export function LiveChatAccess({ entityId, isOwner }: { entityId: string; isOwner: boolean }) {
  const queryClient = useQueryClient();
  const settings = useQuery({
    queryKey: ["chat-settings", entityId],
    queryFn: () => getChatSettings(entityId),
  });
  const ready = !!settings.data;
  // A next step in chat links here as /?tab=settings#chat-access or #web-search.
  useEffect(() => {
    const id = window.location.hash.slice(1);
    if (ready && (id === "chat-access" || id === "web-search")) {
      document.getElementById(id)?.scrollIntoView({ block: "center" });
    }
  }, [ready]);
  if (!settings.data) return null;
  return (
    <div id="chat-access" className="scroll-mt-6">
      <ChatAccess
        value={settings.data}
        isOwner={isOwner}
        onChange={async (next) => {
          await saveChatSettings(entityId, next);
          await queryClient.invalidateQueries({ queryKey: ["chat-settings", entityId] });
        }}
      />
    </div>
  );
}
