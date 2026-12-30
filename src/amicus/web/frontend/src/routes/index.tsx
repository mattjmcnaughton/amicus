import { createFileRoute } from "@tanstack/react-router";
import { takeReturnTo } from "../features/connect/Connect";
import { LiveApp } from "../features/LiveApp";
import { SCREENS, type Screen } from "../features/Shell";

const RECORD = /^[0-9a-f-]{36}$/;
const record = (value: unknown) =>
  typeof value === "string" && RECORD.test(value) ? value : undefined;

export const Route = createFileRoute("/")({
  // ?tab= names the screen; without it the Log, the home screen, shows.
  // ?visit= or ?claim= names one record for the Log to open, so a link from a
  // chat answer or a notification lands on it.
  validateSearch: (
    search: Record<string, unknown>,
  ): { tab?: Screen; visit?: string; claim?: string } => ({
    tab: SCREENS.find((s) => s === search.tab && s !== "log"),
    visit: record(search.visit),
    claim: record(search.claim),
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
