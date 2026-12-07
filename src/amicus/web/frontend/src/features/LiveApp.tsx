import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Frame } from "../ui";
import { Header, type Screen } from "./Shell";
import {
  ApiError,
  apiActions,
  apiChatActions,
  apiPlanActions,
  getConversation,
  getConversations,
  getCoverage,
  getMembers,
  getModelKey,
  getPlans,
  getSession,
  getExpenses,
  removeModelKey,
  saveModelKey,
} from "./api";
import { Chat } from "./chat/Chat";
import { Log } from "./log/Log";
import { Settings } from "./settings/Settings";

/** One query per Entity, keyed so a write can refetch everything for that Entity. */
function useEntityQuery<T>(name: string, id: string, fn: () => Promise<T>) {
  return useQuery({ queryKey: [name, id], queryFn: fn, enabled: !!id });
}

/** The app on the API: Chat, the Log and Settings for the User's Entities. */
export function LiveApp() {
  const queryClient = useQueryClient();
  const session = useQuery({ queryKey: ["session"], queryFn: getSession, retry: false });
  const [entityId, setEntityId] = useState<string>();
  const [conversationId, setConversationId] = useState<string>();
  const [screen, setScreen] = useState<Screen>("chat");
  const entities = session.data?.entities ?? [];
  const entity = entities.find((e) => e.id === entityId) ?? entities[0];
  const id = entity?.id ?? "";
  const expenses = useEntityQuery("expenses", id, () => getExpenses(id));
  const members = useEntityQuery("members", id, () => getMembers(id));
  const plans = useEntityQuery("plans", id, () => getPlans(id));
  const coverage = useEntityQuery("coverage", id, () => getCoverage(id));
  const conversations = useEntityQuery("conversations", id, () => getConversations(id));
  const current = conversationId ?? conversations.data?.[0]?.id;
  const conversation = useQuery({
    queryKey: ["conversation", id, current],
    queryFn: () => getConversation(id, current ?? ""),
    enabled: !!entity && !!current,
  });
  const modelKey = useQuery({ queryKey: ["model-key"], queryFn: getModelKey });

  if (session.isError) {
    const signedOut = session.error instanceof ApiError && session.error.status === 401;
    return (
      <Frame>
        <main>
          <h1>Amicus</h1>
          <p className="sub">
            {signedOut
              ? "Not signed in. Sign-in comes in a later slice; in development, set DEV_USER_EMAIL."
              : "Amicus could not be reached. Try again."}
          </p>
        </main>
      </Frame>
    );
  }
  if (!session.data) return <Frame>{null}</Frame>;
  if (!entity) {
    return (
      <Frame>
        <main>
          <p className="sub">You have no Entities yet.</p>
        </main>
      </Frame>
    );
  }

  // Any write may change the Log, plans, coverage and chat, so refetch them all.
  const changed = () =>
    queryClient.invalidateQueries({
      predicate: (q) => q.queryKey[0] === "session" || q.queryKey[1] === id,
    });
  const actions = apiActions(id, changed);
  const chatActions = apiChatActions(id, changed);
  const planActions = apiPlanActions(id, changed);
  const keyChanged = async (write: Promise<unknown>) => {
    await write;
    await queryClient.invalidateQueries({ queryKey: ["model-key"] });
  };

  return (
    <Frame>
      <Header
        banner={`Development build · synthetic data only · acting as ${session.data.email}`}
        entities={entities}
        entity={id}
        onEntity={(e) => {
          setEntityId(e);
          setConversationId(undefined);
        }}
        screen={screen}
        onScreen={setScreen}
      />
      <main>
        {expenses.isError && <p className="err">The Log could not be loaded. Try again.</p>}
        {screen === "chat" && (
          <Chat
            conversations={conversations.data ?? []}
            conversation={conversation.data}
            onSelect={setConversationId}
            actions={chatActions}
            modelLabel={modelKey.data?.provider ?? "your model"}
            onReviewPlan={() => setScreen("settings")}
          />
        )}
        {screen === "log" && expenses.data && (
          <Log
            expenses={expenses.data}
            people={entity.people}
            actions={actions}
            coverage={coverage.data}
            onAddFromDocument={() => setScreen("chat")}
          />
        )}
        {screen === "settings" && members.data && (
          <Settings
            entity={entity.name}
            members={members.data}
            people={entity.people}
            actions={actions}
            me={session.data.email}
            modelKey={modelKey.data}
            onSaveKey={(key) => keyChanged(saveModelKey(key))}
            onRemoveKey={() => keyChanged(removeModelKey())}
            plans={plans.data}
            planActions={planActions}
          />
        )}
      </main>
    </Frame>
  );
}
