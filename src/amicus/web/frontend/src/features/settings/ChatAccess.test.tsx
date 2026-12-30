import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import type { ChatSettings } from "../api";
import { ChatAccess } from "./ChatAccess";

afterEach(cleanup);

it("keeps web search off with its warning until the owner turns it on", async () => {
  const saved: ChatSettings[] = [];
  render(
    <ChatAccess
      value={{ chat_access: "full", web_search: false }}
      isOwner
      onChange={async (next) => {
        saved.push(next);
      }}
    />,
  );
  expect(screen.getByRole("radio", { name: /^Off/ })).toHaveProperty("checked", true);
  expect(
    screen.getByText(/Exa, the search provider, which may keep what was searched/),
  ).toBeTruthy();
  fireEvent.click(screen.getByRole("radio", { name: /^On/ }));
  // Turning search on keeps what chat may read.
  await waitFor(() => expect(saved).toEqual([{ chat_access: "full", web_search: true }]));
});

it("shows a member the setting without letting them change it", () => {
  render(
    <ChatAccess
      value={{ chat_access: "summaries", web_search: false }}
      isOwner={false}
      onChange={async () => {}}
    />,
  );
  expect(screen.getByRole("group", { name: "Web search" })).toHaveProperty("disabled", true);
});
