import { createFileRoute } from "@tanstack/react-router";
import { LiveApp } from "../features/LiveApp";

export const Route = createFileRoute("/")({
  component: LiveApp,
});
