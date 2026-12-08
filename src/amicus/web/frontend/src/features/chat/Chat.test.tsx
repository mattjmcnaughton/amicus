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
