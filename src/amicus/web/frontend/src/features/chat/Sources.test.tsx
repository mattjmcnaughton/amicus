import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Sources } from "./Sources";
import type { Citation } from "./types";

afterEach(cleanup);

const CLAIM: Citation = {
  n: 1,
  kind: "claim",
  id: "claim-1",
  label: "Robin · Northgate Diagnostic Lab · Oct 12, 2026",
  href: null,
};

it("opens cited records and links terms to the glossary", () => {
  const onOpen = vi.fn();
  render(
    <Sources
      citations={[
        CLAIM,
        {
          n: 2,
          kind: "term",
          id: "coinsurance",
          label: "Coinsurance",
          href: "/glossary#coinsurance",
        },
        { n: 3, kind: "provider", id: "p-1", label: "Willowbrook Dermatology", href: null },
      ]}
      onOpen={onOpen}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: CLAIM.label }));
  expect(onOpen).toHaveBeenCalledWith({ kind: "claim", id: "claim-1" });
  expect(screen.getByRole("link", { name: "Coinsurance" }).getAttribute("href")).toBe(
    "/glossary#coinsurance",
  );
  // Providers have no address yet: a label, not a link or button.
  expect(screen.queryByRole("button", { name: "Willowbrook Dermatology" })).toBeNull();
  expect(screen.getByText("Willowbrook Dermatology")).toBeTruthy();
});

it("sends a next step to its record and the access step to Settings", () => {
  const onOpen = vi.fn();
  render(
    <Sources
      actions={[
        {
          kind: "next_step",
          label: "Pay the $30.00 balance.",
          due: null,
          record: { kind: "claim", id: "claim-1", label: CLAIM.label },
        },
        { kind: "chat_access", label: "Turn on Full access for chat", owner_only: true },
      ]}
      onOpen={onOpen}
    />,
  );
  // A step is named with the record it is for.
  fireEvent.click(screen.getByRole("button", { name: `Pay the $30.00 balance. ${CLAIM.label}` }));
  fireEvent.click(screen.getByRole("button", { name: "Turn on Full access for chat" }));
  expect(onOpen.mock.calls).toEqual([
    [{ kind: "claim", id: "claim-1" }],
    [{ kind: "settings", id: "chat-access" }],
  ]);
});

it("shows nothing for an answer without sources or steps", () => {
  const { container } = render(<Sources citations={[]} actions={[]} />);
  expect(container.innerHTML).toBe("");
});
