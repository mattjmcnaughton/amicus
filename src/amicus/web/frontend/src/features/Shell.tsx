import { type ReactNode, useState } from "react";
import { Frame, Soon } from "../ui";
import { localActions } from "./actions";
import { Chat } from "./chat/Chat";
import type { Member, Visit } from "./domain";
import { Log } from "./log/Log";
import { Settings } from "./settings/Settings";

export type Screen = "chat" | "log" | "settings";

const comingSoon = ["Denials & appeals", "Plans", "Find care", "Prices"];

/** Banner, Entity switcher and navigation, shared by the mockup and the live app. */
export function Header({
  banner,
  entities,
  entity,
  onEntity,
  screen,
  onScreen,
  chatSoon = false,
  children,
}: {
  banner: string;
  entities: { id: string; name: string }[];
  entity: string;
  onEntity: (id: string) => void;
  screen: Screen;
  onScreen: (s: Screen) => void;
  /** Chat is not built yet: show it disabled and marked for the next slice. */
  chatSoon?: boolean;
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
          {(["chat", "log", "settings"] as const).map((s) =>
            s === "chat" && chatSoon ? (
              <button key={s} type="button" className="soon-item" disabled title="Next slice">
                Chat <Soon label="next slice" />
              </button>
            ) : (
              <button
                key={s}
                type="button"
                className={screen === s ? "on" : ""}
                onClick={() => onScreen(s)}
              >
                {s[0].toUpperCase() + s.slice(1)}
              </button>
            ),
          )}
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
  visits: Visit[];
  people: string[];
  members: Member[];
  screen?: Screen;
  highlightSoon?: boolean;
}

/** The clickable mockup: confirming the EOB in Chat updates the matching visit in the Log. */
export function Shell({
  entities,
  visits: initialVisits,
  people,
  members: initialMembers,
  screen: s0 = "chat",
  highlightSoon = false,
}: Props) {
  const [screen, setScreen] = useState<Screen>(s0);
  const [hl, setHl] = useState(highlightSoon);
  const [visits, setVisits] = useState(initialVisits);
  const [members, setMembers] = useState(initialMembers);
  const [entity, setEntity] = useState(entities[0]);
  const actions = localActions(setVisits, setMembers);

  const confirmEob = () =>
    setVisits((vs) =>
      vs.map((v) =>
        v.provider === "Harborline Counseling"
          ? {
              ...v,
              insurancePaid: 9000,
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
          <Chat onConfirm={confirmEob} />
        </div>
        <div hidden={screen !== "log"}>
          <Log
            visits={visits}
            people={people}
            actions={actions}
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
          />
        </div>
      </main>
    </Frame>
  );
}
