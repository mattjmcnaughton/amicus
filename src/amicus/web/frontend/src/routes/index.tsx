import { createFileRoute } from "@tanstack/react-router";
import { takeReturnTo } from "../features/connect/Connect";
import { LiveApp } from "../features/LiveApp";

export const Route = createFileRoute("/")({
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
