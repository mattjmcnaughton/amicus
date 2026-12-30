import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Skeleton } from "../../kit";
import {
  type OnboardingStatus,
  apiActions,
  apiChatActions,
  apiPlanActions,
  getConversation,
  getModelKey,
  getOnboarding,
  getPlans,
  removeModelKey,
  saveModelKey,
} from "../api";
import { type Conversation, type ModelKey, proposalsOf } from "../chat/types";
import { Onboarding, SetupPrompt, type StepId } from "./Onboarding";

// Skipped steps are a per-browser nicety, so they live in localStorage, not the server.
const skippedKey = (entityId: string) => `amicus.setup.skipped.${entityId}`;
const readSkipped = (entityId: string): StepId[] => {
  try {
    return JSON.parse(localStorage.getItem(skippedKey(entityId)) ?? "[]");
  } catch {
    return [];
  }
};

/**
 * An SBC read runs for up to a minute in one request, and the server shows
 * nothing of it until the reply is saved. So the browser remembers which
 * conversation is reading, and after a reload watches it for the reply.
 */
const readingKey = (entityId: string) => `amicus.setup.sbc.${entityId}`;
const reads = new Map<string, Promise<boolean>>();
const READ_TIMEOUT_MS = 5 * 60_000;

/** Whether the conversation's reply proposed a plan; undefined while there is no reply yet. */
const readPlan = (c: Conversation) =>
  c.messages.some((m) => m.role === "assistant")
    ? c.messages.some((m) => proposalsOf(m).some((p) => p.kind === "plan"))
    : undefined;

function track(entityId: string, read: Promise<boolean>) {
  const tracked = read.finally(() => {
    reads.delete(entityId);
    localStorage.removeItem(readingKey(entityId));
  });
  reads.set(entityId, tracked);
  return tracked;
}

/** The read under way for this Entity, picking one up from before a reload. */
function readUnderWay(entityId: string, changed: () => Promise<unknown>) {
  const underWay = reads.get(entityId);
  if (underWay) return underWay;
  let saved: { conversation: string; at: number } | null = null;
  try {
    saved = JSON.parse(localStorage.getItem(readingKey(entityId)) ?? "null");
  } catch {}
  if (!saved?.conversation) return undefined;
  const { conversation, at } = saved;
  return track(
    entityId,
    (async () => {
      while (Date.now() - at < READ_TIMEOUT_MS) {
        const found = readPlan(await getConversation(entityId, conversation));
        if (found !== undefined) {
          await changed();
          return found;
        }
        await new Promise((r) => setTimeout(r, 4000));
      }
      throw new Error("Reading your SBC didn't finish. Upload it again.");
    })(),
  );
}

/** The stub model needs no key, so a development build counts that step as done. */
const effective = (status: OnboardingStatus, key?: ModelKey): OnboardingStatus => ({
  ...status,
  model_key: status.model_key || key?.model === "stub",
});

function useStatus(entityId: string) {
  const status = useQuery({
    queryKey: ["onboarding", entityId],
    queryFn: () => getOnboarding(entityId),
  });
  const modelKey = useQuery({ queryKey: ["model-key"], queryFn: getModelKey });
  return {
    status: status.data && modelKey.data ? effective(status.data, modelKey.data) : undefined,
    modelKey: modelKey.data,
  };
}

/** The Log's setup prompt, until every step is done. */
export function LiveSetupPrompt({ entityId, onOpen }: { entityId: string; onOpen: () => void }) {
  const { status } = useStatus(entityId);
  return status ? <SetupPrompt status={status} onOpen={onOpen} /> : null;
}

/** Setup on the API; every write refetches the Entity's queries, setup status among them. */
export function LiveOnboarding({
  entityId,
  people,
  changed,
  onClose,
}: {
  entityId: string;
  people: string[];
  changed: () => Promise<unknown>;
  onClose: () => void;
}) {
  const queryClient = useQueryClient();
  const { status, modelKey } = useStatus(entityId);
  const plans = useQuery({ queryKey: ["plans", entityId], queryFn: () => getPlans(entityId) });
  const actions = apiActions(entityId, changed);
  const providers = useQuery({
    queryKey: ["providers", entityId],
    queryFn: () => actions.listProviders(),
  });
  const [skipped, setSkipped] = useState(() => readSkipped(entityId));

  if (!status || !plans.data || !providers.data)
    return (
      <div className="mx-auto max-w-2xl px-4 pt-8">
        <Skeleton rows={4} />
      </div>
    );

  const chat = apiChatActions(entityId, changed);
  const sbcReading = readUnderWay(entityId, changed);
  const keyChanged = async (write: Promise<unknown>) => {
    await write;
    await queryClient.invalidateQueries({ queryKey: ["model-key"] });
    await changed();
  };
  return (
    <Onboarding
      status={status}
      skipped={skipped}
      onSkip={(step) => {
        const next = [...new Set([...skipped, step])];
        localStorage.setItem(skippedKey(entityId), JSON.stringify(next));
        setSkipped(next);
      }}
      onClose={onClose}
      plans={plans.data}
      planActions={apiPlanActions(entityId, changed)}
      sbcReading={sbcReading}
      onUploadSbc={(file) =>
        track(
          entityId,
          (async () => {
            // The SBC is read in its own conversation, as if attached in Chat.
            const conversation = await chat.newConversation();
            localStorage.setItem(
              readingKey(entityId),
              JSON.stringify({ conversation, at: Date.now() }),
            );
            await chat.send(conversation, "This is my plan's Summary of Benefits and Coverage.", [
              file,
            ]);
            return readPlan(await getConversation(entityId, conversation)) ?? false;
          })(),
        )
      }
      people={people}
      actions={actions}
      providers={providers.data}
      onAddProvider={(p) => actions.addProvider({ ...p, npi: "", note: "" })}
      onRemoveProvider={(id) => actions.deleteProvider(id)}
      modelKey={modelKey}
      onSaveKey={(key) => keyChanged(saveModelKey(key))}
      onRemoveKey={() => keyChanged(removeModelKey())}
    />
  );
}
