import { createFileRoute } from "@tanstack/react-router";
import { ConnectRefused, LiveConnect } from "../features/connect/Connect";

/** Where /oauth/authorize sends the browser: a request's ID, or "error" with a code. */
export const Route = createFileRoute("/connect/$id")({
  component: ConnectPage,
});

function ConnectPage() {
  const { id } = Route.useParams();
  if (id === "error") {
    return <ConnectRefused code={new URLSearchParams(window.location.search).get("code")} />;
  }
  return <LiveConnect id={id} />;
}
