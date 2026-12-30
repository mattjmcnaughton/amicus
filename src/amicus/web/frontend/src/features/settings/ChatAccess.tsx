import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Choice, Notice, Section } from "../../kit";
import { type ChatAccess as Access, getChatSettings, saveChatSettings } from "../api";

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

/** What Amicus's own chat may read. Only the Entity's owner changes it. */
export function ChatAccess({
  value,
  isOwner,
  onChange,
}: {
  value: Access;
  isOwner: boolean;
  onChange: (next: Access) => Promise<void>;
}) {
  const [error, setError] = useState("");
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
        value={value}
        disabled={!isOwner}
        onChange={async (next) => {
          setError("");
          try {
            await onChange(next);
          } catch {
            setError("The setting could not be saved. Try again.");
          }
        }}
      />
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
  // A next step in chat links here as /?tab=settings#chat-access.
  useEffect(() => {
    if (ready && window.location.hash === "#chat-access") {
      document.getElementById("chat-access")?.scrollIntoView({ block: "center" });
    }
  }, [ready]);
  if (!settings.data) return null;
  return (
    <div id="chat-access" className="scroll-mt-6">
      <ChatAccess
        value={settings.data.chat_access}
        isOwner={isOwner}
        onChange={async (next) => {
          await saveChatSettings(entityId, next);
          await queryClient.invalidateQueries({ queryKey: ["chat-settings", entityId] });
        }}
      />
    </div>
  );
}
