import { type ReactNode, useState } from "react";
import { Icon, type IconName, Kit, Logo } from "../kit";
import { localActions, localChatActions } from "./actions";
import type { Conversation, Coverage, Plan } from "./chat/types";
import { Chat } from "./chat/Chat";
import type { Member, Expense } from "./domain";
import { Log } from "./log/Log";
import { Settings } from "./settings/Settings";

/** The app's screens, in the order of the tabs: the Log is home, Chat sits in the centre. */
export const SCREENS = ["log", "chat", "settings"] as const;
export type Screen = (typeof SCREENS)[number];

const TABS: Record<Screen, [label: string, icon: IconName]> = {
  log: ["Log", "log"],
  chat: ["Chat", "chat"],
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

/**
 * The one navigation for every width (docs/product/design.md, Layout): tabs along
 * the bottom edge on a phone, and from md up a sidebar with the logo, the Entity
 * and the same tabs as rows. The window never scrolls; the screen inside does.
 */
export function AppShell({
  screen,
  onScreen,
  entities,
  entity,
  onEntity,
  notice,
  email,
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
  children: ReactNode;
}) {
  const switcher = <EntitySwitch entities={entities} entity={entity} onEntity={onEntity} />;
  return (
    // Light until every screen is on the kit: the ones on ui/amicus.css have no dark theme.
    <Kit theme="light" className="flex h-dvh flex-col overflow-hidden md:flex-row">
      <nav
        aria-label="Main"
        className="order-last shrink-0 border-t border-line bg-card pb-[var(--safe-bottom)] md:order-none md:flex md:w-[13.75rem] md:flex-col md:border-t-0 md:border-r md:px-3 md:pt-6 md:pb-0"
      >
        <div className="hidden space-y-5 px-3 pb-6 md:block">
          <Logo />
          {switcher}
        </div>
        <ul className="mx-auto grid max-w-lg grid-cols-3 px-2 md:mx-0 md:flex md:max-w-none md:flex-col md:gap-1 md:px-0">
          {SCREENS.map((s) => {
            const [label, icon] = TABS[s];
            return (
              <li key={s}>
                {/* On a phone the current tab is its colour alone; in the sidebar the row is tinted. */}
                <button
                  type="button"
                  aria-current={screen === s ? "page" : undefined}
                  onClick={() => onScreen(s)}
                  className={`flex min-h-14 w-full flex-col items-center justify-center gap-0.5 text-2xs font-semibold transition-colors duration-150 md:min-h-11 md:flex-row md:justify-start md:gap-3 md:rounded-2xl md:px-3 md:text-sm ${
                    screen === s
                      ? "text-pine-strong md:bg-pine-soft"
                      : "text-muted hover:text-ink md:hover:bg-ground-deep"
                  }`}
                >
                  <Icon name={icon} className="size-[1.375rem] md:size-5" />
                  {label}
                </button>
              </li>
            );
          })}
        </ul>
        {email && (
          <p className="mt-auto hidden truncate border-t border-line px-3 py-4 text-xs text-muted md:block">
            {email}
          </p>
        )}
      </nav>
      <div className="flex min-h-0 min-w-0 flex-1 flex-col">
        {notice && (
          <p className="shrink-0 bg-honey-soft px-4 py-1 text-center text-2xs font-semibold text-honey">
            {notice}
          </p>
        )}
        <header className="flex shrink-0 items-center justify-between gap-4 px-4 pt-[max(var(--safe-top),0.625rem)] pb-2 md:hidden">
          <Logo />
          <div className="min-w-0 max-w-[55%]">{switcher}</div>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto overscroll-contain">{children}</main>
      </div>
    </Kit>
  );
}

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
}: Props) {
  const [screen, setScreen] = useState<Screen>(s0);
  const [expenses, setExpenses] = useState(initialExpenses);
  const [members, setMembers] = useState(initialMembers);
  const [entity, setEntity] = useState(entities[0]);
  const actions = localActions(setExpenses, setMembers);
  const [conversations, setConversations] = useState(initialConversations);
  const [current, setCurrent] = useState(initialConversations[0]?.id);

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
      notice="Mockup only · every name, provider, amount and ID here is invented"
      entities={entities.map((name) => ({ id: name, name }))}
      entity={entity}
      onEntity={setEntity}
      screen={screen}
      onScreen={setScreen}
      email={members[0]?.email}
    >
      <Legacy>
        {/* Keep screens mounted so chat and log state survive switching tabs. */}
        <div hidden={screen !== "chat"}>
          <Chat
            conversations={conversations}
            conversation={conversations.find((c) => c.id === current)}
            onSelect={setCurrent}
            actions={localChatActions(setConversations, confirmEob)}
            modelLabel="openai/gpt-6-luna through OpenRouter, zero data retention, your key"
            onReviewPlan={() => setScreen("settings")}
          />
        </div>
        <div hidden={screen !== "log"}>
          <Log
            expenses={expenses}
            people={people}
            actions={actions}
            coverage={coverage}
            onAddFromDocument={() => setScreen("chat")}
          />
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
      </Legacy>
    </AppShell>
  );
}
