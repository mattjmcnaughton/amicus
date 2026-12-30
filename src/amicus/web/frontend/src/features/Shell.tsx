import { type ReactNode, useState } from "react";
import { Icon, type IconName, Kit, Logo } from "../kit";
import { localActions, localChatActions } from "./actions";
import {
  type Conversation,
  type Coverage,
  type Plan,
  type WaitingProposal,
  proposalsOf,
} from "./chat/types";
import { Chat, type ChatPlace } from "./chat/Chat";
import type { Member, Expense } from "./domain";
import { Log } from "./log/Log";
import { COMING_SOON } from "./roadmap";
import { Settings } from "./settings/Settings";
import { Spending } from "./spending/Spending";
import type { SpendingSummary } from "./spending/types";

/** The app's screens, in the order of the tabs: the Log is home. */
export const SCREENS = ["log", "chat", "spending", "settings"] as const;
export type Screen = (typeof SCREENS)[number];

const TABS: Record<Screen, [label: string, icon: IconName]> = {
  log: ["Log", "log"],
  chat: ["Chat", "chat"],
  spending: ["Spending", "chart"],
  settings: ["Settings", "settings"],
};

/** The Entity's name, or the choice between them when the User has several. */
function EntitySwitch({
  entities,
  entity,
  onEntity,
}: {
  entities: { id: string; name: string }[];
  entity: string;
  onEntity: (id: string) => void;
}) {
  if (entities.length < 2)
    return <p className="truncate text-sm font-semibold">{entities[0]?.name}</p>;
  return (
    <select
      aria-label="Entity"
      value={entity}
      onChange={(e) => onEntity(e.target.value)}
      className="min-h-10 w-full min-w-0 truncate rounded-xl border border-edge bg-card px-2 text-sm font-semibold focus:border-pine"
    >
      {entities.map((e) => (
        <option key={e.id} value={e.id}>
          {e.name}
        </option>
      ))}
    </select>
  );
}

const PANEL_KEY = "amicus.chatPanel";

/**
 * The one navigation for every width (docs/product/design.md, Layout): tabs along
 * the bottom edge on a phone, and from md up a sidebar with the logo, the Entity
 * and the same tabs as rows. The window never scrolls; the screen inside does.
 *
 * Chat is mounted once and shown two ways, so what is typed survives the switch:
 * filling the window on its own tab, and from 1100 px as a panel beside the Log
 * and Settings, where a confirmed proposal visibly changes the screen next to it.
 */
export function AppShell({
  screen,
  onScreen,
  entities,
  entity,
  onEntity,
  notice,
  email,
  waiting = 0,
  tools,
  chat,
  children,
}: {
  screen: Screen;
  onScreen: (s: Screen) => void;
  entities: { id: string; name: string }[];
  entity: string;
  onEntity: (id: string) => void;
  /** A line across the top, such as that this build holds synthetic data only. */
  notice?: string;
  /** Who is signed in, at the sidebar's foot. */
  email?: string;
  /** How many proposals wait for a yes, on the Chat tab. */
  waiting?: number;
  /**
   * Icon buttons for every screen, such as reporting a bug: beside the email at
   * the sidebar's foot, and at the top right of a phone. Mounted once.
   */
  tools?: ReactNode;
  chat: (place: ChatPlace) => ReactNode;
  /** The Log or Settings. It stays mounted, hidden, while Chat fills the window. */
  children: ReactNode;
}) {
  // Open until someone puts it away: every screen is rows that fit a narrow column.
  const [panel, setPanel] = useState(() => localStorage.getItem(PANEL_KEY) !== "hidden");
  const showPanel = (open: boolean) => {
    setPanel(open);
    localStorage.setItem(PANEL_KEY, open ? "shown" : "hidden");
  };
  const full = screen === "chat";
  const switcher = <EntitySwitch entities={entities} entity={entity} onEntity={onEntity} />;
  return (
    <Kit className="flex h-dvh flex-col overflow-hidden">
      {notice && (
        <p className="h-6 shrink-0 truncate bg-honey-soft px-4 text-center text-2xs leading-6 font-semibold text-honey">
          {notice}
        </p>
      )}
      <div className="flex min-h-0 flex-1 flex-col md:flex-row">
        <nav
          aria-label="Main"
          className="order-last shrink-0 border-t border-line bg-card pb-[var(--safe-bottom)] md:order-none md:flex md:w-[13.75rem] md:flex-col md:border-t-0 md:border-r md:px-3 md:pt-6 md:pb-0"
        >
          <div className="hidden space-y-5 px-3 pb-6 md:block">
            <Logo />
            {switcher}
          </div>
          <ul className="mx-auto grid max-w-lg grid-cols-4 px-2 md:mx-0 md:flex md:max-w-none md:flex-col md:gap-1 md:px-0">
            {SCREENS.map((s) => {
              const [label, icon] = TABS[s];
              return (
                <li key={s}>
                  {/* On a phone the current tab is its colour alone; in the sidebar the row is tinted. */}
                  <button
                    type="button"
                    aria-current={screen === s ? "page" : undefined}
                    onClick={() => onScreen(s)}
                    className={`relative flex min-h-14 w-full flex-col items-center justify-center gap-0.5 text-2xs font-semibold transition-colors duration-150 md:min-h-11 md:flex-row md:justify-start md:gap-3 md:rounded-2xl md:px-3 md:text-sm ${
                      screen === s
                        ? "text-pine-strong md:bg-pine-soft"
                        : "text-muted hover:text-ink md:hover:bg-ground-deep"
                    }`}
                  >
                    <Icon name={icon} className="size-[1.375rem] md:size-5" />
                    {label}
                    {s === "chat" && waiting > 0 && (
                      <span className="absolute top-1.5 left-1/2 ml-2 grid h-4 min-w-4 place-items-center rounded-full bg-plum px-1 text-[0.625rem] leading-none font-bold text-card md:static md:ml-auto md:h-5 md:min-w-5 md:text-2xs">
                        {waiting}
                        <span className="sr-only"> to confirm</span>
                      </span>
                    )}
                  </button>
                </li>
              );
            })}
          </ul>
          <a
            href="/glossary"
            className="mt-1 hidden min-h-11 items-center gap-3 rounded-2xl px-3 text-sm font-semibold text-muted transition-colors duration-150 hover:bg-ground-deep hover:text-ink md:flex"
          >
            <Icon name="book" className="size-5" />
            Glossary
          </a>
          <a
            href="/preventive"
            className="mt-1 hidden min-h-11 items-center gap-3 rounded-2xl px-3 text-sm font-semibold text-muted transition-colors duration-150 hover:bg-ground-deep hover:text-ink md:flex"
          >
            <Icon name="shield" className="size-5" />
            Preventive care
          </a>
          <div className="hidden px-3 pt-8 md:block">
            <p className="text-2xs font-semibold text-faint">Coming soon</p>
            <ul className="mt-2 space-y-2 text-sm text-faint">
              {COMING_SOON.map((feature) => (
                <li key={feature}>{feature}</li>
              ))}
            </ul>
          </div>
          <div className="md:mt-auto md:flex md:min-h-14 md:items-center md:gap-1 md:border-t md:border-line md:pl-3">
            <p className="hidden min-w-0 flex-1 truncate text-xs text-muted md:block">{email}</p>
            {tools && (
              // One node at every width: fixed over the phone's top bar, in the row from md.
              <div
                className={`fixed right-2 z-10 flex md:static ${
                  notice ? "top-[1.875rem]" : "top-[max(var(--safe-top),0.375rem)]"
                }`}
              >
                {tools}
              </div>
            )}
          </div>
        </nav>
        <div className="flex min-h-0 min-w-0 flex-1 flex-col">
          <header
            className={`flex shrink-0 items-center justify-between gap-4 pt-[max(var(--safe-top),0.625rem)] pb-2 pl-4 md:hidden ${
              tools ? "pr-14" : "pr-4"
            }`}
          >
            <Logo />
            <div className="min-w-0 max-w-[55%]">{switcher}</div>
          </header>
          <div className="flex min-h-0 flex-1">
            <main
              hidden={full}
              className="min-h-0 min-w-0 flex-1 overflow-y-auto overscroll-contain"
            >
              {children}
            </main>
            <section
              aria-label="Chat"
              className={
                full
                  ? "flex min-w-0 flex-1"
                  : panel
                    ? "hidden w-[26rem] shrink-0 border-l border-line min-[1100px]:flex"
                    : "hidden"
              }
            >
              {chat({
                compact: !full,
                onExpand: () => onScreen("chat"),
                onHide: () => showPanel(false),
                onDock: () => {
                  showPanel(true);
                  onScreen("log");
                },
              })}
            </section>
            {!full && !panel && (
              // A rail, not a floating button: nothing on the screen beside it is covered.
              <div className="hidden w-14 shrink-0 justify-center border-l border-line pt-5 min-[1100px]:flex">
                <button
                  type="button"
                  aria-label="Ask Amicus"
                  title="Ask Amicus"
                  onClick={() => showPanel(true)}
                  className="grid size-11 place-items-center rounded-full bg-card text-plum shadow-dock transition-transform duration-150 active:scale-[0.97]"
                >
                  <Icon name="spark" className="size-5" />
                </button>
              </div>
            )}
          </div>
        </div>
      </div>
    </Kit>
  );
}

/** The proposals still waiting in conversations held in memory, as the API lists them. */
export const waitingIn = (conversations: Conversation[]): WaitingProposal[] =>
  conversations.flatMap((c) =>
    c.messages
      .flatMap(proposalsOf)
      .filter((p) => p.status === "proposed")
      .map((p) => ({ id: p.id, kind: p.kind, conversation_id: c.id })),
  );

/** A screen still on ui/amicus.css, set inside the shell until it moves to the kit. */
export function Legacy({ children }: { children: ReactNode }) {
  return (
    <div className="am !min-h-0 !bg-transparent mx-auto max-w-[77.5rem] p-3 md:p-5">{children}</div>
  );
}

interface Props {
  entities: string[];
  expenses: Expense[];
  people: string[];
  members: Member[];
  conversations: Conversation[];
  plans: Plan[];
  coverage: Coverage[];
  screen?: Screen;
  spending: SpendingSummary;
}

/** The clickable mockup: confirming the EOB in Chat updates the matching expense in the Log. */
export function Shell({
  entities,
  expenses: initialExpenses,
  people,
  members: initialMembers,
  conversations: initialConversations,
  plans,
  coverage,
  screen: s0 = "log",
  spending,
}: Props) {
  const [screen, setScreen] = useState<Screen>(s0);
  const [expenses, setExpenses] = useState(initialExpenses);
  const [members, setMembers] = useState(initialMembers);
  const [entity, setEntity] = useState(entities[0]);
  const actions = localActions(setExpenses, setMembers);
  const [conversations, setConversations] = useState(initialConversations);
  const [current, setCurrent] = useState(initialConversations[0]?.id);
  const conversation = conversations.find((c) => c.id === current);
  const waiting = waitingIn(conversations);

  const confirmEob = () =>
    setExpenses((vs) =>
      vs.map((v) =>
        v.provider === "Harborline Counseling"
          ? {
              ...v,
              planPaid: 9000,
              documents: [...v.documents, { id: "doc-EOB1", type: "EOB" }],
              reimbursements: [
                ...v.reimbursements,
                {
                  id: "r-eob",
                  date: "2026-12-07",
                  source: "Insurance",
                  amount: 9000,
                  pending: true,
                },
              ],
              source: "EOB read in chat, confirmed by Jordan",
            }
          : v,
      ),
    );

  return (
    <AppShell
      notice="Mockup · every name, provider and amount is invented"
      entities={entities.map((name) => ({ id: name, name }))}
      entity={entity}
      onEntity={setEntity}
      screen={screen}
      onScreen={setScreen}
      email={members[0]?.email}
      waiting={waiting.length}
      chat={(place) => (
        <Chat
          conversations={conversations}
          conversation={conversation}
          waiting={waiting}
          onSelect={setCurrent}
          actions={localChatActions(setConversations, confirmEob)}
          modelLabel="openai/gpt-6-luna through OpenRouter, zero data retention, your key"
          thinkHarderModel="anthropic/claude-sonnet-5.6"
          onReviewPlan={() => setScreen("settings")}
          place={place}
        />
      )}
    >
      {/* Keep both mounted so the Log's state survives a visit to Settings. */}
      <div hidden={screen === "settings" || screen === "spending"}>
        <Log
          expenses={expenses}
          people={people}
          actions={actions}
          coverage={coverage}
          onAddFromDocument={() => setScreen("chat")}
        />
      </div>
      <div hidden={screen !== "spending"}>
        <Spending summary={spending} onYear={() => {}} expenses={expenses} />
      </div>
      <div hidden={screen !== "settings"}>
        <Settings
          entity={entity}
          members={members}
          people={people}
          actions={actions}
          me={members[0]?.email ?? ""}
          plans={plans}
          modelKey={{ hint: "a1f9", model: "openai/gpt-6-luna", provider: "OpenRouter" }}
        />
      </div>
    </AppShell>
  );
}
