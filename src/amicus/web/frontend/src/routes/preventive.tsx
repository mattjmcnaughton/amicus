import { createFileRoute } from "@tanstack/react-router";
import { Preventive } from "../features/preventive/Preventive";

export const Route = createFileRoute("/preventive")({
  component: () => <Preventive />,
});
