import { useState } from "react";
import { Frame, Soon } from "../ui";
import { Chat } from "./chat/Chat";
import type { Visit } from "./domain";
import { Log } from "./log/Log";
import { Settings } from "./settings/Settings";

export type Screen = "chat" | "log" | "settings";

interface Props {
  entities: string[];
  visits: Visit[];
  people: string[];
  members: { email: string; role: "owner" | "member" }[];
  screen?: Screen;
  highlightSoon?: boolean;
}

const comingSoon = ["Denials & appeals", "Plans", "Find care", "Prices"];

/** The whole app: confirming the EOB in Chat updates the matching visit in the Log. */
export function Shell({
  entities,
  visits: initial,
  people,
  members,
  screen: s0 = "chat",
  highlightSoon = false,
}: Props) {
  const [screen, setScreen] = useState<Screen>(s0);
  const [hl, setHl] = useState(highlightSoon);
  const [visits, setVisits] = useState(initial);
  const [entity, setEntity] = useState(entities[0]);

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
      <div className="banner">
        <span>Mockup only · every name, provider, amount and ID here is invented</span>
        <button type="button" onClick={() => setHl(!hl)}>
          {hl ? "Hide" : "Highlight"} “coming soon”
        </button>
      </div>
      <header>
        <span className="logo">Amicus</span>
        <select aria-label="Entity" value={entity} onChange={(e) => setEntity(e.target.value)}>
          {entities.map((e) => (
            <option key={e}>{e}</option>
          ))}
        </select>
        <nav>
          {(["chat", "log", "settings"] as const).map((s) => (
            <button
              key={s}
              type="button"
              className={screen === s ? "on" : ""}
              onClick={() => setScreen(s)}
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
      <main>
        {/* Keep screens mounted so chat and log state survive switching tabs. */}
        <div hidden={screen !== "chat"}>
          <Chat onConfirm={confirmEob} />
        </div>
        <div hidden={screen !== "log"}>
          <Log
            visits={visits}
            people={people}
            onChange={setVisits}
            onAddFromDocument={() => setScreen("chat")}
          />
        </div>
        <div hidden={screen !== "settings"}>
          <Settings entity={entity} members={members} people={people} />
        </div>
      </main>
    </Frame>
  );
}
