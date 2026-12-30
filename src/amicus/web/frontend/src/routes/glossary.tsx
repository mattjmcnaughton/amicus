import { createFileRoute } from "@tanstack/react-router";
import { Glossary } from "../features/glossary/Glossary";

export const Route = createFileRoute("/glossary")({
  component: () => <Glossary />,
});
