import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { Landing } from "./Landing";

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

function answer(status: number, body: object) {
  const fetch = vi.fn(async () => new Response(JSON.stringify(body), { status }));
  vi.stubGlobal("fetch", fetch);
  return fetch;
}

function submit(email: string, note = "") {
  const [form] = screen.getAllByRole("button", { name: "Request access" });
  const [emailBox] = screen.getAllByRole("textbox", { name: "Email" });
  const [noteBox] = screen.getAllByRole("textbox", { name: "Note (optional)" });
  fireEvent.change(emailBox, { target: { value: email } });
  fireEvent.change(noteBox, { target: { value: note } });
  fireEvent.click(form);
}

it("sends the email and note, with the empty honeypot, and says it's listed", async () => {
  const fetch = answer(202, { requested: true });
  render(<Landing />);
  submit("robin@example.test", "Tracking our HSA");
  expect(await screen.findByText("You're on the list.")).toBeTruthy();
  expect(fetch).toHaveBeenCalledOnce();
  const [path, init] = fetch.mock.calls[0] as unknown as [string, RequestInit];
  expect(path).toBe("/api/access-requests");
  expect(JSON.parse(String(init.body))).toEqual({
    email: "robin@example.test",
    note: "Tracking our HSA",
    website: "",
  });
});

it("keeps the form and shows the server's reason when refused", async () => {
  answer(429, {
    code: "too_many_requests",
    message: "Too many requests right now. Try again later.",
  });
  render(<Landing />);
  submit("robin@example.test");
  expect(await screen.findByRole("alert")).toHaveProperty(
    "textContent",
    "Too many requests right now. Try again later.",
  );
  await waitFor(() =>
    expect(screen.getAllByRole("button", { name: "Request access" })[0]).toHaveProperty(
      "disabled",
      false,
    ),
  );
});

it("tells a refused sign-in their email isn't listed yet", () => {
  render(<Landing refused />);
  expect(screen.getByRole("heading", { level: 1 }).textContent).toBe(
    "That email isn't on the list yet.",
  );
});
