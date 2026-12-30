import { useQuery, useQueryClient } from "@tanstack/react-query";
import { getRouteApi } from "@tanstack/react-router";
import { type ReactNode, useState } from "react";
import { Button, Empty, Kit, Logo, Notice, Skeleton, screenTitle } from "../kit";
import { AppShell, type Screen } from "./Shell";
import { LiveActivity } from "./activity/Activity";
import { CheckinCard } from "./checkin/CheckinCard";
import { CheckinSettings } from "./checkin/CheckinSettings";
import { CheckinSheet } from "./checkin/CheckinSheet";
import { LiveNotificationSettings } from "./checkin/NotificationSettings";
import { disable as disablePush, usePushRefresh } from "./checkin/push";
import { useCheckin } from "./checkin/useCheckin";
import {
  ApiError,
  apiActions,
  apiChatActions,
  apiPlanActions,
  getAgentWrites,
  getConversation,
  getChatSuggestions,
  getConversations,
  getCoverage,
  getMembers,
  getModelKey,
  getPlans,
  getSession,
  getWaitingProposals,
  signOut,
  getExpenses,
  removeModelKey,
  saveModelKey,
} from "./api";
import { LiveBugReports } from "./bugReport/BugReports";
import { LiveReportBug } from "./bugReport/ReportBug";
import { Chat } from "./chat/Chat";
import { Landing } from "./landing/Landing";
import { Log } from "./log/Log";
import { LiveOnboarding, LiveSetupPrompt } from "./onboarding/LiveOnboarding";
import { LiveChatAccess } from "./settings/ChatAccess";
import { LiveOutsideAgents } from "./settings/OutsideAgents";
import { Settings } from "./settings/Settings";
import { LiveSpending } from "./spending/Spending";

/** One query per Entity, keyed so a write can refetch everything for that Entity. */
function useEntityQuery<T>(name: string, id: string, fn: () => Promise<T>) {
  return useQuery({ queryKey: [name, id], queryFn: fn, enabled: !!id });
}

const home = getRouteApi("/");

/** A page with no shell around it: signing in, and a User with no Entity. */
function Front({ children }: { children: ReactNode }) {
  return (
    <Kit className="grid min-h-dvh place-items-center p-6">
      <main className="w-full max-w-sm space-y-5">{children}</main>
    </Kit>
  );
}

/**
 * A screen whose records are on their way: its title over rows, in the box the
 * screen itself uses (`className`), so nothing moves when the records arrive.
 */
function Arriving({
  title,
  className,
  error,
}: { title: string; className: string; error?: string }) {
  return (
    <div className={className}>
      <h1 className={screenTitle}>{title}</h1>
      {error ? <Notice>{error}</Notice> : <Skeleton rows={5} />}
    </div>
  );
}

/** The app on the API: the Log, Chat, Spending and Settings for the User's Entities. */
export function LiveApp() {
  const queryClient = useQueryClient();
  // The screen is in the address (/?tab=chat), so Back and a reload keep it.
  const search = home.useSearch();
  const screen = search.tab ?? "log";
  const setup = search.setup;
  const navigate = home.useNavigate();
  const setScreen = (s: Screen) => navigate({ search: { tab: s === "log" ? undefined : s } });
  const session = useQuery({ queryKey: ["session"], queryFn: getSession, retry: false });
  const [entityId, setEntityId] = useState<string>();
  const [conversationId, setConversationId] = useState<string>();
  const entities = session.data?.entities ?? [];
  const entity = entities.find((e) => e.id === entityId) ?? entities[0];
  const id = entity?.id ?? "";
  const expenses = useEntityQuery("expenses", id, () => getExpenses(id));
  const members = useEntityQuery("members", id, () => getMembers(id));
  const plans = useEntityQuery("plans", id, () => getPlans(id));
  const coverage = useEntityQuery("coverage", id, () => getCoverage(id));
  const conversations = useEntityQuery("conversations", id, () => getConversations(id));
  // Beside the Log, chat suggests questions about what is on screen.
  const suggestions = useQuery({
    queryKey: ["chat-suggestions", id, screen],
    queryFn: () => getChatSuggestions(id, screen),
    enabled: !!id,
  });
  const waiting = useEntityQuery("proposals", id, () => getWaitingProposals(id));
  // Chat opens empty, so a batch of documents gets its own conversation and not the
  // last one's (the plan read during setup, say). Earlier ones are in the history, and
  // "N to confirm" leads to any that wait.
  const conversation = useQuery({
    queryKey: ["conversation", id, conversationId],
    queryFn: () => getConversation(id, conversationId ?? ""),
    enabled: !!entity && !!conversationId,
  });
  const modelKey = useQuery({ queryKey: ["model-key"], queryFn: getModelKey });
  // Changes outside agents asked for (Ask first); checked now and then.
  const agentWrites = useQuery({
    queryKey: ["agent-writes", id],
    queryFn: () => getAgentWrites(id),
    enabled: !!id,
    refetchInterval: 30_000,
  });
  const agentWaiting = agentWrites.data?.length ?? 0;
  const checkin = useCheckin(id);
  usePushRefresh(session.data?.email);
  const showCheckin = (open: boolean) =>
    navigate({ search: (s) => ({ ...s, checkin: open || undefined }) });

  if (session.isError) {
    if (session.error instanceof ApiError && session.error.status === 401) {
      return <Landing refused={new URLSearchParams(window.location.search).has("refused")} />;
    }
    return (
      <Front>
        <Logo />
        <Notice>Amicus could not be reached.</Notice>
        <Button onClick={() => session.refetch()}>Try again</Button>
      </Front>
    );
  }
  if (!session.data)
    return (
      <Front>
        <Logo />
        <Skeleton rows={2} />
      </Front>
    );
  if (!entity) {
    return (
      <Front>
        <Logo />
        <Empty icon="person" title="You have no Entities yet">
          An Entity is the household whose health expenses you track. Ask its owner to add your
          email.
        </Empty>
      </Front>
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

  const signedIn = !!session.data.csrf_token;
  return (
    <AppShell
      notice={signedIn ? undefined : "Development build · synthetic data only"}
      email={session.data.email}
      entities={entities}
      entity={id}
      onEntity={(e) => {
        setEntityId(e);
        setConversationId(undefined);
      }}
      screen={screen}
      onScreen={setScreen}
      tools={session.data.admin && <LiveReportBug screen={screen} />}
      waiting={waiting.data?.length}
      chat={(place) => (
        <Chat
          conversations={conversations.data ?? []}
          conversation={conversation.data}
          loading={conversation.isLoading}
          waiting={waiting.data}
          onSelect={setConversationId}
          actions={chatActions}
          modelLabel={modelKey.data?.provider ?? "your model"}
          thinkHarderModel={modelKey.data?.think_harder_model}
          onReviewPlan={() => setScreen("settings")}
          suggestions={suggestions.data?.suggestions}
          onOpen={(target) => {
            if (target.kind === "claim") navigate({ search: { claim: target.id } });
            else if (target.kind === "visit") navigate({ search: { visit: target.id } });
            else
              navigate({
                search: { tab: "settings" },
                hash: target.kind === "settings" ? target.id : undefined,
              });
          }}
          place={place}
        />
      )}
    >
      {screen === "spending" && <LiveSpending entityId={id} expenses={expenses.data ?? []} />}
      {setup && (
        <LiveOnboarding
          key={id}
          entityId={id}
          people={entity.people}
          changed={changed}
          onClose={() => navigate({ search: {} })}
        />
      )}
      {screen === "log" && !setup && (
        // Nudges above the Log: side by side where there is room, and gone when done.
        <div className="mx-auto flex max-w-3xl flex-wrap gap-2 px-4 pt-4 md:px-8 md:pt-6 [&:not(:has(*>*))]:hidden [&>*]:min-w-0 [&>*]:flex-[1_1_18rem] empty:[&>*]:hidden">
          <div>
            <LiveSetupPrompt entityId={id} onOpen={() => navigate({ search: { setup: true } })} />
          </div>
          <div>
            <CheckinCard week={checkin.checkin?.current} onOpen={() => showCheckin(true)} />
          </div>
        </div>
      )}
      {search.checkin && (
        <CheckinSheet
          checkin={checkin.checkin}
          error={checkin.error}
          onNoVisits={checkin.noVisits}
          onUndo={checkin.undo}
          onAddVisit={checkin.addVisit}
          onOpenChat={() => setScreen("chat")}
          onClose={() => showCheckin(false)}
        />
      )}
      {(screen === "log" || screen === "chat") && !setup && (
        <>
          {(agentWaiting > 0 || expenses.isError) && (
            <div className="px-4 pt-4 md:px-8 md:pt-6">
              <div className="mx-auto max-w-3xl space-y-2">
                {agentWaiting > 0 && (
                  <Notice tone="sky">
                    <button
                      type="button"
                      className="underline"
                      onClick={() => setScreen("settings")}
                    >
                      {agentWaiting === 1
                        ? "1 change from an agent waits for you in Settings"
                        : `${agentWaiting} changes from agents wait for you in Settings`}
                    </button>
                  </Notice>
                )}
                {expenses.isError && <Notice>The Log could not be loaded. Try again.</Notice>}
              </div>
            </div>
          )}
          {!expenses.data && !expenses.isError && (
            <div className="px-4 py-4 md:px-8 md:py-6">
              <Arriving title="Log" className="mx-auto max-w-3xl space-y-5" />
            </div>
          )}
          {expenses.data && (
            <Log
              expenses={expenses.data}
              people={entity.people}
              actions={actions}
              coverage={coverage.data}
              onAddFromDocument={() => {
                setConversationId(undefined);
                setScreen("chat");
              }}
              exportUrl={`/api/entities/${id}/export`}
              visitId={search.visit}
              claimId={search.claim}
              onOpen={(opened) =>
                navigate({ search: (s) => ({ ...s, visit: opened.visit, claim: opened.claim }) })
              }
            />
          )}
        </>
      )}
      {screen === "settings" && !members.data && (
        <Arriving
          title="Settings"
          className="mx-auto max-w-3xl space-y-10 px-4 pt-5 md:px-8 md:pt-8"
          error={members.isError ? "Settings could not be loaded. Try again." : undefined}
        />
      )}
      {screen === "settings" && members.data && (
        <Settings
          entity={entity.name}
          members={members.data}
          people={entity.people}
          actions={actions}
          me={session.data.email}
          onSignOut={
            signedIn
              ? async () => {
                  await disablePush(session.data.email);
                  await signOut();
                  window.location.assign("/");
                }
              : undefined
          }
          modelKey={modelKey.data}
          onSaveKey={(key) => keyChanged(saveModelKey(key))}
          onRemoveKey={() => keyChanged(removeModelKey())}
          plans={plans.data}
          planActions={planActions}
          agents={
            <LiveOutsideAgents
              entityId={id}
              isOwner={members.data.some(
                (m) => m.role === "owner" && m.email === session.data.email,
              )}
            />
          }
          // More sections, one per feature, each a kit Section.
          extra={
            <>
              <LiveChatAccess
                entityId={id}
                isOwner={members.data.some(
                  (m) => m.role === "owner" && m.email === session.data.email,
                )}
              />
              {session.data.admin && <LiveBugReports />}
              <CheckinSettings
                schedule={entity.checkin_schedule}
                canEdit={entity.role === "owner"}
                onSave={checkin.saveSchedule}
              />
              <LiveNotificationSettings user={session.data.email} />
              <LiveActivity entityId={id} />
            </>
          }
        />
      )}
    </AppShell>
  );
}
