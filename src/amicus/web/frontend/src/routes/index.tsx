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
  // chat answer or a notification lands on it. ?checkin opens the weekly
  // check-in over it, and ?setup=true shows onboarding in place of the Log.
  validateSearch: (
    search: Record<string, unknown>,
  ): { tab?: Screen; visit?: string; claim?: string; checkin?: true; setup?: true } => ({
    tab: SCREENS.find((s) => s === search.tab && s !== "log"),
    setup: search.setup === true || undefined,
    visit: record(search.visit),
    claim: record(search.claim),
    checkin: [true, 1, "1"].includes(search.checkin as never) || undefined,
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
