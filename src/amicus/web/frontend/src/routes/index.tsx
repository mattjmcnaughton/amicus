import { createFileRoute } from "@tanstack/react-router";
import { takeReturnTo } from "../features/connect/Connect";
import { LiveApp } from "../features/LiveApp";
import { SCREENS, type Screen } from "../features/Shell";

export const Route = createFileRoute("/")({
  // ?tab= names the screen; without it the Log, the home screen, shows.
  validateSearch: (search: Record<string, unknown>): { tab?: Screen } => ({
    tab: SCREENS.find((s) => s === search.tab && s !== "log"),
  }),
  component: Home,
});

function Home() {
  // Signing in from the consent page comes back here; go on to it.
  const back = takeReturnTo();
  if (back) {
    window.location.replace(back);
    return null;
  }
  return <LiveApp />;
}
