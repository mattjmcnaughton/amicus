import { type ReactNode, useState } from "react";
import { Frame, Soon } from "../ui";
import { localActions, localChatActions } from "./actions";
import type { Conversation, Coverage, Plan } from "./chat/types";
import { Chat } from "./chat/Chat";
import type { Member, Expense } from "./domain";
import { Log } from "./log/Log";
import { Settings } from "./settings/Settings";

export type Screen = "chat" | "log" | "settings";

const comingSoon = ["Preventive care", "Denials & appeals", "Find care", "Prices"];

/** Banner, Entity switcher and navigation, shared by the mockup and the live app. */
export function Header({
  banner,
  entities,
  entity,
  onEntity,
  screen,
  onScreen,
  children,
}: {
  banner: string;
  entities: { id: string; name: string }[];
  entity: string;
  onEntity: (id: string) => void;
  screen: Screen;
  onScreen: (s: Screen) => void;
  children?: ReactNode;
}) {
  return (
    <>
      <div className="banner">
        <span>{banner}</span>
        {children}
      </div>
      <header>
        <span className="logo">Amicus</span>
        <select aria-label="Entity" value={entity} onChange={(e) => onEntity(e.target.value)}>
          {entities.map((e) => (
            <option key={e.id} value={e.id}>
              {e.name}
            </option>
          ))}
        </select>
        <nav>
          {(["chat", "log", "settings"] as const).map((s) => (
            <button
              key={s}
              type="button"
              className={screen === s ? "on" : ""}
              onClick={() => onScreen(s)}
            >
              {s[0].toUpperCase() + s.slice(1)}
            </button>
          ))}
          <span className="sep" />
          {comingSoon.map((label) => (
            <button key={label} type="button" className="soon-item" disabled title="Coming soon">
              {label} <Soon />
            </button>
          ))}
        </nav>
      </header>
    </>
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
  highlightSoon?: boolean;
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
  screen: s0 = "chat",
  highlightSoon = false,
}: Props) {
  const [screen, setScreen] = useState<Screen>(s0);
  const [hl, setHl] = useState(highlightSoon);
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
    <Frame highlightSoon={hl}>
      <Header
        banner="Mockup only · every name, provider, amount and ID here is invented"
        entities={entities.map((name) => ({ id: name, name }))}
        entity={entity}
        onEntity={setEntity}
        screen={screen}
        onScreen={setScreen}
      >
        <button type="button" onClick={() => setHl(!hl)}>
          {hl ? "Hide" : "Highlight"} “coming soon”
        </button>
      </Header>
      <main>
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
      </main>
    </Frame>
  );
}
