import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Chat } from "./Chat";
import type { ChatActions } from "./types";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

/** The chat with a send that resolves only when the test says so, to hold it in flight. */
function setup() {
  const sent: string[] = [];
  let finish = () => {};
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: (_id, text) => {
      sent.push(text);
      return new Promise((resolve) => {
        finish = resolve;
      });
    },
    confirm: async () => {},
    discard: async () => {},
  };
  render(
    <Chat
      conversations={[]}
      conversation={{ id: "c1", title: "Costs", messages: [] }}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />,
  );
  return { sent, box: screen.getByRole("textbox", { name: "Message" }), finish: () => finish() };
}

it("sends on Enter with the line breaks typed, once, and leaves Shift+Enter to the box", async () => {
  const { sent, box, finish } = setup();
  fireEvent.change(box, { target: { value: "What will a specialist\nvisit cost me?" } });
  // Not prevented: the textarea starts the new line itself.
  expect(fireEvent.keyDown(box, { key: "Enter", shiftKey: true })).toBe(true);
  expect(sent).toEqual([]);

  fireEvent.keyDown(box, { key: "Enter" });
  await waitFor(() => expect(sent).toEqual(["What will a specialist\nvisit cost me?"]));
  // A second Enter while the first message is on its way sends nothing more.
  fireEvent.keyDown(box, { key: "Enter" });
  finish();
  await waitFor(() => expect((box as HTMLTextAreaElement).value).toBe(""));
  expect(sent).toHaveLength(1);
});

it("sends nothing for a composing Enter or for return on a touch screen", () => {
  const { sent, box } = setup();
  fireEvent.change(box, { target: { value: "控除額" } });
  expect(fireEvent.keyDown(box, { key: "Enter", isComposing: true })).toBe(true);
  expect(fireEvent.keyDown(box, { key: "Enter", keyCode: 229 })).toBe(true);
  vi.stubGlobal("matchMedia", (query: string) => ({ matches: query === "(pointer: coarse)" }));
  expect(fireEvent.keyDown(box, { key: "Enter" })).toBe(true);
  expect(sent).toEqual([]);
});

it("saves a proposal only on Confirm, as it was read, and Dismiss saves nothing", async () => {
  const calls: unknown[][] = [];
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: async () => {},
    confirm: async (...args) => void calls.push(["confirm", ...args]),
    discard: async (...args) => void calls.push(["discard", ...args]),
  };
  const proposal = (id: string) => ({
    id,
    kind: "expense_new" as const,
    status: "proposed" as const,
    expense_id: null,
    plan_id: null,
    document_id: null,
    payload: { provider: "Willowbrook Dermatology", amount_paid: 10500 },
    provenance: {},
  });
  const message = (id: string) => ({
    id: `m-${id}`,
    role: "assistant" as const,
    text: "",
    document: null,
    proposal: proposal(id),
  });
  render(
    <Chat
      conversations={[]}
      conversation={{ id: "c1", title: "Bills", messages: [message("p1"), message("p2")] }}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />,
  );
  // The amount is shown as dollars before anything is saved.
  expect(screen.getAllByText("$105.00")).toHaveLength(2);
  expect(calls).toEqual([]);
  fireEvent.click(screen.getAllByRole("button", { name: "Confirm" })[0]);
  fireEvent.click(screen.getAllByRole("button", { name: "Dismiss" })[1]);
  await waitFor(() =>
    expect(calls).toEqual([
      ["confirm", "p1", {}],
      ["discard", "p2"],
    ]),
  );
});

it("holds the screen's shape while the open conversation loads, and invites only when there is none", () => {
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: async () => {},
    confirm: async () => {},
    discard: async () => {},
  };
  const chat = (conversations: { id: string; title: string }[]) => (
    <Chat
      conversations={conversations}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />
  );
  const { rerender } = render(chat([{ id: "c1", title: "Bills" }]));
  expect(screen.getByText("Loading")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Attach a document" })).toBeNull();
  rerender(chat([]));
  expect(screen.queryByText("Loading")).toBeNull();
  expect(screen.getByRole("button", { name: "Attach a document" })).toBeTruthy();
});
