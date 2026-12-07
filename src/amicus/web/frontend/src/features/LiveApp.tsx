import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Frame } from "../ui";
import { Header, type Screen } from "./Shell";
import { ApiError, apiActions, getMembers, getSession, getVisits } from "./api";
import { Log } from "./log/Log";
import { Settings } from "./settings/Settings";

/** The app on the API: the Log and Settings for the User's Entities. Chat comes next slice. */
export function LiveApp() {
  const queryClient = useQueryClient();
  const session = useQuery({ queryKey: ["session"], queryFn: getSession, retry: false });
  const [entityId, setEntityId] = useState<string>();
  const [screen, setScreen] = useState<Screen>("log");
  const entities = session.data?.entities ?? [];
  const entity = entities.find((e) => e.id === entityId) ?? entities[0];
  const visits = useQuery({
    queryKey: ["visits", entity?.id],
    queryFn: () => getVisits(entity?.id ?? ""),
    enabled: !!entity,
  });
  const members = useQuery({
    queryKey: ["members", entity?.id],
    queryFn: () => getMembers(entity?.id ?? ""),
    enabled: !!entity,
  });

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

  const actions = apiActions(entity.id, () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: ["visits", entity.id] }),
      queryClient.invalidateQueries({ queryKey: ["members", entity.id] }),
      queryClient.invalidateQueries({ queryKey: ["session"] }),
    ]),
  );

  return (
    <Frame>
      <Header
        banner={`Development build · synthetic data only · acting as ${session.data.email}`}
        entities={entities}
        entity={entity.id}
        onEntity={setEntityId}
        screen={screen}
        onScreen={setScreen}
        chatSoon
      />
      <main>
        {visits.isError && <p className="err">The Log could not be loaded. Try again.</p>}
        {screen === "log" && visits.data && (
          <Log visits={visits.data} people={entity.people} actions={actions} />
        )}
        {screen === "settings" && members.data && (
          <Settings
            entity={entity.name}
            members={members.data}
            people={entity.people}
            actions={actions}
            me={session.data.email}
          />
        )}
      </main>
    </Frame>
  );
}
