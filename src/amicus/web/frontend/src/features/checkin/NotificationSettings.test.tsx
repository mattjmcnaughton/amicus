import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import type { ReactNode } from "react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { notificationPreferences } from "../../stories/mocks/checkin";
import { LiveNotificationSettings, NotificationSettings } from "./NotificationSettings";
import { type PushApi, type PushPlatform, storedDevice } from "./push";

// This Node's own global localStorage hides jsdom's and is undefined without a
// file, so each test gets an in-memory one.
beforeEach(() => {
  const items = new Map<string, string>();
  vi.stubGlobal("localStorage", {
    getItem: (k: string) => items.get(k) ?? null,
    setItem: (k: string, v: string) => items.set(k, v),
    removeItem: (k: string) => items.delete(k),
  });
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
});

const withQueries = (ui: ReactNode) => (
  <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
    {ui}
  </QueryClientProvider>
);

/** A browser that records the order of push calls. */
function platform(calls: string[]): PushPlatform {
  let permission: NotificationPermission = "default";
  return {
    supported: () => true,
    needsHomeScreen: () => false,
    permission: () => permission,
    requestPermission: () => {
      calls.push("requestPermission");
      permission = "granted";
      return Promise.resolve(permission);
    },
    subscribe: async () => {
      calls.push("subscribe");
      return { endpoint: "https://push.example.test/SYN-1", keys: { p256dh: "p", auth: "a" } };
    },
    getSubscription: async () => {
      calls.push("getSubscription");
      return null;
    },
    unsubscribe: async () => {},
  };
}

it("renders nothing, and asks for no preferences, when push isn't configured (404)", async () => {
  const fetch = vi.fn(
    async () =>
      new Response(JSON.stringify({ message: "Notifications are off." }), { status: 404 }),
  );
  vi.stubGlobal("fetch", fetch);
  const { container } = render(
    withQueries(<LiveNotificationSettings user="jordan@example.test" />),
  );
  await waitFor(() =>
    expect(fetch).toHaveBeenCalledWith("/api/notifications/config", expect.anything()),
  );
  await new Promise((resolve) => setTimeout(resolve, 20));
  expect(container).toBeEmptyDOMElement();
  expect(fetch).toHaveBeenCalledTimes(1);
});

it("asks for permission within the tap, before subscribing, then remembers the device", async () => {
  const calls: string[] = [];
  const api: PushApi = {
    register: vi.fn(async () => {
      calls.push("register");
      return "SYN-device-1";
    }),
    remove: async () => {},
    test: async () => "delivered",
  };
  render(
    <NotificationSettings
      user="jordan@example.test"
      publicKey="SYN-key"
      preferences={notificationPreferences}
      onSavePreferences={async () => {}}
      platform={platform(calls)}
      api={api}
    />,
  );
  fireEvent.click(screen.getByRole("button", { name: "Turn on" }));
  // Synchronously, inside the click: iOS refuses a request made after an await.
  expect(calls).toEqual(["requestPermission"]);
  expect(await screen.findByText("Notifications are on for this device.")).toBeInTheDocument();
  expect(calls).toEqual(["requestPermission", "getSubscription", "subscribe", "register"]);
  expect(storedDevice("jordan@example.test")).toBe("SYN-device-1");
  expect(screen.getByRole("button", { name: "Send a test" })).toBeInTheDocument();
});

it("saves what to send with a PUT of the three preferences", async () => {
  const fetch = vi.fn(async (path: string, init?: RequestInit) => {
    if (path.endsWith("/config")) return new Response(JSON.stringify({ public_key: "SYN-key" }));
    return new Response(
      init?.method === "PUT" ? (init.body as string) : JSON.stringify(notificationPreferences),
    );
  });
  vi.stubGlobal("fetch", fetch);
  render(withQueries(<LiveNotificationSettings user="jordan@example.test" />));
  const save = await screen.findByRole("button", { name: "Save" });
  expect(save).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: /Reminder two days later/ }));
  fireEvent.click(save);
  expect(await screen.findByText("Saved.")).toBeInTheDocument();
  const put = fetch.mock.calls.find(([, init]) => init?.method === "PUT");
  expect(put?.[0]).toBe("/api/notifications/preferences");
  expect(JSON.parse(put?.[1]?.body as string)).toEqual({
    checkin_due: true,
    checkin_reminder: true,
    deadlines: true,
  });
});
