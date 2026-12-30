// Notifications on this browser, ported from Accanto (lib/push.ts): permission, the
// push subscription and its Device. The browser APIs sit behind PushPlatform and
// the server behind PushApi, so the rules run in tests and stories without either.
import { useEffect } from "react";
import { ApiError, call } from "../api";

/** What to push to the User's devices, for every Entity they reach. */
export interface NotificationPreferences {
  checkin_due: boolean;
  checkin_reminder: boolean;
  deadlines: boolean;
}

export type TestOutcome = "delivered" | "gone" | "error" | "disabled";

export interface PushPlatform {
  supported(): boolean;
  /** An iPhone or iPad Safari tab: push needs the Home Screen app there. */
  needsHomeScreen(): boolean;
  permission(): NotificationPermission;
  requestPermission(): Promise<NotificationPermission>;
  subscribe(publicKey: string): Promise<PushSubscriptionJSON>;
  getSubscription(): Promise<PushSubscriptionJSON | null>;
  unsubscribe(): Promise<void>;
}

/** The server's side of a Device. */
export interface PushApi {
  register(subscription: PushSubscriptionJSON): Promise<string>;
  remove(id: string): Promise<void>;
  test(id: string): Promise<TestOutcome>;
}

export type DeviceState = "unsupported" | "needs_home_screen" | "blocked" | "off" | "on";

export function pushState(input: {
  supported: boolean;
  needsHomeScreen: boolean;
  permission: NotificationPermission;
  hasDevice: boolean;
}): DeviceState {
  if (input.needsHomeScreen) return "needs_home_screen";
  if (!input.supported) return "unsupported";
  if (input.permission === "denied") return "blocked";
  return input.permission === "granted" && input.hasDevice ? "on" : "off";
}

/** The service worker that shows notifications; registering again is a no-op. */
async function registration(): Promise<ServiceWorkerRegistration> {
  await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  let timer: ReturnType<typeof setTimeout> | undefined;
  try {
    return await Promise.race([
      navigator.serviceWorker.ready,
      new Promise<never>((_, reject) => {
        timer = setTimeout(() => reject(new Error("Service worker unavailable")), 10000);
      }),
    ]);
  } finally {
    clearTimeout(timer);
  }
}

function keyBytes(key: string): Uint8Array<ArrayBuffer> {
  const binary = atob(key.replace(/-/g, "+").replace(/_/g, "/"));
  const bytes = new Uint8Array(new ArrayBuffer(binary.length));
  for (let i = 0; i < binary.length; i++) bytes[i] = binary.charCodeAt(i);
  return bytes;
}

export const browserPush: PushPlatform = {
  supported: () =>
    "serviceWorker" in navigator && "PushManager" in window && "Notification" in window,
  needsHomeScreen: () => {
    const apple = /iPhone|iPad|iPod/.test(navigator.userAgent);
    const standalone =
      window.matchMedia?.("(display-mode: standalone)").matches ||
      (navigator as { standalone?: boolean }).standalone === true;
    return apple && !standalone;
  },
  permission: () => ("Notification" in window ? Notification.permission : "denied"),
  requestPermission: () => Notification.requestPermission(),
  async subscribe(publicKey) {
    const reg = await registration();
    const subscription = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: keyBytes(publicKey),
    });
    return subscription.toJSON();
  },
  async getSubscription() {
    return (await (await registration()).pushManager.getSubscription())?.toJSON() ?? null;
  },
  async unsubscribe() {
    const reg = await navigator.serviceWorker.getRegistration();
    await (await reg?.pushManager.getSubscription())?.unsubscribe();
  },
};

const base = "/api/notifications";

export const serverPush: PushApi = {
  register: async (s) =>
    (
      await call<{ id: string }>(`${base}/devices`, {
        method: "POST",
        body: JSON.stringify({ endpoint: s.endpoint, keys: s.keys }),
      })
    ).id,
  remove: (id) => call<void>(`${base}/devices/${id}`, { method: "DELETE" }),
  test: async (id) =>
    (await call<{ outcome: TestOutcome }>(`${base}/devices/${id}/test`, { method: "POST" }))
      .outcome,
};

/** The VAPID key, or null when the server has no push configured (404). */
export async function getPushConfig(): Promise<string | null> {
  try {
    return (await call<{ public_key: string }>(`${base}/config`)).public_key;
  } catch (e) {
    if (e instanceof ApiError && e.status === 404) return null;
    throw e;
  }
}

export const getPreferences = () => call<NotificationPreferences>(`${base}/preferences`);

export const savePreferences = (preferences: NotificationPreferences) =>
  call<NotificationPreferences>(`${base}/preferences`, {
    method: "PUT",
    body: JSON.stringify(preferences),
  });

// This browser's Device id, per signed-in User. Convenience only: the server owns
// which Devices exist.
const deviceKey = (user: string) => `amicus:push-device:${user}`;
export const storedDevice = (user: string) => {
  try {
    return localStorage.getItem(deviceKey(user));
  } catch {
    return null;
  }
};
export function storeDevice(user: string, id: string | null) {
  try {
    if (id) localStorage.setItem(deviceKey(user), id);
    else localStorage.removeItem(deviceKey(user));
  } catch {
    // Storage is optional.
  }
}

/** After permission was granted from a tap: subscribe and register this browser's Device. */
export async function enable(
  user: string,
  publicKey: string,
  platform: PushPlatform = browserPush,
  api: PushApi = serverPush,
) {
  const subscription = (await platform.getSubscription()) ?? (await platform.subscribe(publicKey));
  storeDevice(user, await api.register(subscription));
}

/**
 * iOS can drop a subscription without telling the page. On each start of the app,
 * when this browser had a Device, subscribe again if needed and register it (the
 * server upserts by endpoint).
 */
export async function refresh(
  user: string,
  platform: PushPlatform = browserPush,
  api: PushApi = serverPush,
) {
  if (!storedDevice(user) || !platform.supported()) return;
  if (platform.permission() !== "granted") return;
  const key = await getPushConfig();
  if (key) await enable(user, key, platform, api);
}

/** Turning off and signing out: each step is best effort and none blocks the other. */
export async function disable(
  user: string,
  platform: PushPlatform = browserPush,
  api: PushApi = serverPush,
) {
  const id = storedDevice(user);
  storeDevice(user, null);
  const timeout = new Promise<void>((resolve) => setTimeout(resolve, 3000));
  await Promise.all(
    [
      id ? api.remove(id) : Promise.resolve(),
      platform.supported() ? platform.unsubscribe() : Promise.resolve(),
    ].map((step) => Promise.race([step.catch(() => {}), timeout])),
  );
}

/** Re-registers this browser's Device once a User is signed in. */
export function usePushRefresh(user: string | undefined) {
  useEffect(() => {
    if (user) refresh(user).catch(() => {});
  }, [user]);
}
