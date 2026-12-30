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

it("holds the screen's shape while the chosen conversation loads, and invites when none is chosen", () => {
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: async () => {},
    confirm: async () => {},
    discard: async () => {},
  };
  const chat = (loading: boolean) => (
    <Chat
      conversations={[{ id: "c1", title: "Bills" }]}
      loading={loading}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />
  );
  const { rerender } = render(chat(true));
  expect(screen.getByText("Loading")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Attach a document" })).toBeNull();
  // Earlier conversations do not keep Chat waiting: with none chosen it is ready for a new one.
  rerender(chat(false));
  expect(screen.queryByText("Loading")).toBeNull();
  expect(screen.getByRole("button", { name: "Attach a document" })).toBeTruthy();
});

const png = (name: string, bytes = 4) =>
  new File([new Uint8Array(bytes)], name, { type: "image/png", lastModified: bytes });

it("takes files by picker, paste and drop, and sends them together in one message", async () => {
  const sent: { text: string; names: string[] }[] = [];
  let finish = () => {};
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: (_id, text, files = []) => {
      sent.push({ text, names: files.map((f) => f.name) });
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
      conversation={{ id: "c1", title: "Bills", messages: [] }}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />,
  );
  const box = screen.getByRole("textbox", { name: "Message" });
  fireEvent.change(screen.getByLabelText("Attach a file"), {
    target: { files: [png("eob.png", 1), png("receipt.png", 2)] },
  });
  // Text on the clipboard is left to the box; a screenshot is attached.
  expect(fireEvent.paste(box, { clipboardData: { files: [] } })).toBe(true);
  expect(fireEvent.paste(box, { clipboardData: { files: [png("image.png", 3)] } })).toBe(false);
  fireEvent.drop(box, { dataTransfer: { types: ["Files"], files: [png("bill.png", 4)] } });
  // The same file picked twice is attached once.
  fireEvent.drop(box, { dataTransfer: { types: ["Files"], files: [png("bill.png", 4)] } });
  expect(screen.getByRole("list", { name: "Attached" }).children).toHaveLength(4);

  fireEvent.click(screen.getByRole("button", { name: "Remove receipt.png" }));
  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  await waitFor(() =>
    expect(sent).toEqual([{ text: "", names: ["eob.png", "image.png", "bill.png"] }]),
  );
  // On their way they show in the conversation, with how many are being read.
  expect(screen.queryByRole("list", { name: "Attached" })).toBeNull();
  expect(screen.getByText("bill.png")).toBeTruthy();
  expect(screen.getByText("Reading 3 documents, one at a time…")).toBeTruthy();
  finish();
  await waitFor(() => expect(screen.queryByText("bill.png")).toBeNull());
});

it("leaves out a file the API would refuse and says which, and keeps the files when a send fails", async () => {
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: async () => {
      throw new Error("That image could not be read.");
    },
    confirm: async () => {},
    discard: async () => {},
  };
  render(
    <Chat
      conversations={[]}
      conversation={{ id: "c1", title: "Bills", messages: [] }}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />,
  );
  const eleven = Array.from({ length: 11 }, (_, i) => png(`page-${i + 1}.png`, i + 1));
  const files = [
    new File(["text"], "notes.docx", { type: "application/msword" }),
    new File([], "blank.pdf", { type: "application/pdf" }),
    // A phone photo the browser gave no type for is told by its extension.
    new File(["photo"], "IMG_0001.HEIC", { type: "" }),
    ...eleven,
  ];
  fireEvent.change(screen.getByLabelText("Attach a file"), { target: { files } });
  const attached = () => [...screen.getByRole("list", { name: "Attached" }).children];
  expect(attached()).toHaveLength(10);
  expect(attached()[0].textContent).toContain("IMG_0001.HEIC");
  expect(screen.getByText(/notes\.docx is not a PDF, screenshot or photo\./)).toBeTruthy();
  expect(screen.getByText(/blank\.pdf is empty\./)).toBeTruthy();
  expect(screen.getByText(/up to 10 files, so 2 were left out/)).toBeTruthy();

  fireEvent.click(screen.getByRole("button", { name: "Send" }));
  expect(await screen.findByText("That image could not be read.")).toBeTruthy();
  expect(attached()).toHaveLength(10);
});

it("shows a card for each claim a document yields, and confirms together only those with nothing to check", async () => {
  const confirmed: string[] = [];
  const actions: ChatActions = {
    newConversation: async () => "c1",
    send: async () => {},
    confirm: async (id) => void confirmed.push(id),
    discard: async () => {},
  };
  const proposal = (id: string, confidence: number) => ({
    id,
    kind: "expense_new" as const,
    status: "proposed" as const,
    expense_id: null,
    plan_id: null,
    document_id: null,
    payload: { provider: "Example Coast Oral Surgery", network_status: "in", plan_paid: 41600 },
    provenance: {
      network_status: {
        document_id: null,
        page: 1,
        quote: "in network",
        confidence,
        status: "proposed" as const,
      },
    },
  });
  const message = (id: string, proposals: ReturnType<typeof proposal>[]) => ({
    id,
    role: "assistant" as const,
    text: "",
    document: null,
    proposal: proposals[0],
    proposals,
  });
  render(
    <Chat
      conversations={[]}
      conversation={{
        id: "c1",
        title: "Bills",
        messages: [
          message("m1", [proposal("p1", 0.95), proposal("p2", 0.6)]),
          message("m2", [proposal("p3", 0.9)]),
        ],
      }}
      onSelect={() => {}}
      actions={actions}
      modelLabel="a synthetic model"
    />,
  );
  expect(screen.getAllByRole("button", { name: "Confirm" })).toHaveLength(3);
  // The unsure value is named on its card, and that card is left for a person.
  expect(screen.getAllByText("Check this")).toHaveLength(1);
  expect(screen.getByText("Network: In-network")).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Confirm the other 2" }));
  await waitFor(() => expect(confirmed).toEqual(["p1", "p3"]));
});
