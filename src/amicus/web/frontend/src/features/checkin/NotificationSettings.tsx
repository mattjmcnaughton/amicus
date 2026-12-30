import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";
import { Button, Card, Notice, Section, Skeleton, rowClass, rowsClass } from "../../kit";
import {
  type DeviceState,
  type NotificationPreferences,
  type PushApi,
  type PushPlatform,
  browserPush,
  disable,
  enable,
  getPreferences,
  getPushConfig,
  pushState,
  savePreferences,
  serverPush,
  storeDevice,
  storedDevice,
} from "./push";

const KINDS: [keyof NotificationPreferences, string, string][] = [
  ["checkin_due", "Check-in day", "When the weekly check-in opens, at its hour."],
  ["checkin_reminder", "Reminder two days later", "If the check-in is still open."],
  [
    "deadlines",
    "Deadlines (claims, appeals, FSA)",
    "Before a claim filing limit, an appeal deadline or the FSA's last day to file.",
  ],
];

const DEVICE_COPY: Record<DeviceState, string> = {
  on: "This device gets notifications.",
  off: "This device doesn't get notifications yet.",
  blocked:
    "Notifications are blocked for Amicus in this browser. Allow them in the browser's site settings; on an iPhone, in Settings → Notifications → Amicus.",
  needs_home_screen:
    "Add Amicus to your Home Screen first: on an iPhone, tap Share, then Add to Home Screen, open Amicus from its icon and come back here.",
  unsupported: "This browser can't get notifications.",
};

const TEST_COPY = {
  delivered: "Test sent. It should arrive in a few seconds.",
  gone: "This device's subscription has expired. Turn notifications on again.",
  error: "The push service didn't accept the test. Turn notifications off and on again.",
  disabled: "Nothing was sent: notifications are off on the server.",
};

interface Props {
  /** The signed-in User, to remember this browser's Device for them. */
  user: string;
  /** The server's VAPID public key. */
  publicKey: string;
  /** Absent while loading. */
  preferences?: NotificationPreferences;
  preferencesError?: string;
  onSavePreferences: (preferences: NotificationPreferences) => Promise<void>;
  platform?: PushPlatform;
  api?: PushApi;
}

/**
 * Notifications: whether this device gets them, and what to send to every device.
 * Ported from Accanto's Notifications screen onto the kit.
 */
export function NotificationSettings({
  user,
  publicKey,
  preferences,
  preferencesError,
  onSavePreferences,
  platform = browserPush,
  api = serverPush,
}: Props) {
  const [device, setDevice] = useState(() => storedDevice(user));
  const [permission, setPermission] = useState(() =>
    platform.supported() ? platform.permission() : "default",
  );
  const [working, setWorking] = useState(false);
  const [message, setMessage] = useState<{ text: string; failed?: boolean }>();
  const live = useRef(true);
  useEffect(() => {
    live.current = true;
    return () => {
      live.current = false;
    };
  }, []);
  const state = pushState({
    supported: platform.supported(),
    needsHomeScreen: platform.needsHomeScreen(),
    permission,
    hasDevice: !!device,
  });

  async function act(run: () => Promise<string>) {
    setWorking(true);
    setMessage(undefined);
    try {
      const text = await run();
      if (live.current && text) setMessage({ text });
    } catch {
      if (live.current)
        setMessage({
          text: "That didn't work. Check your connection and try again.",
          failed: true,
        });
    } finally {
      if (live.current) {
        setDevice(storedDevice(user));
        setWorking(false);
      }
    }
  }

  const turnOn = () => {
    // Asked inside the tap, before any await: iOS refuses it otherwise.
    const asked =
      platform.permission() === "default"
        ? platform.requestPermission()
        : Promise.resolve(platform.permission());
    act(async () => {
      const result = await asked;
      if (live.current) setPermission(result);
      if (result !== "granted") return "";
      await enable(user, publicKey, platform, api);
      return "Notifications are on for this device.";
    });
  };

  const sendTest = (id: string) =>
    act(async () => {
      const outcome = await api.test(id);
      // The server forgets a Device the push service reports gone.
      if (outcome === "gone") storeDevice(user, null);
      return TEST_COPY[outcome];
    });

  const turnOff = () =>
    act(async () => {
      await disable(user, platform, api);
      return "Notifications are off for this device.";
    });

  return (
    <Section
      title="Notifications"
      note="Notifications show counts only, never names, providers or amounts."
    >
      <Card className="space-y-3">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-3">
          <div className="min-w-0 flex-1 basis-56 space-y-0.5">
            <h3 className="font-semibold">This device</h3>
            <p className="text-sm text-muted">{DEVICE_COPY[state]}</p>
          </div>
          {state === "off" && (
            <Button variant="primary" disabled={working} onClick={turnOn}>
              {working ? "Turning on…" : "Turn on"}
            </Button>
          )}
          {state === "on" && device && (
            <div className="flex flex-wrap gap-2">
              <Button disabled={working} onClick={() => sendTest(device)}>
                Send a test
              </Button>
              <Button variant="ghost" disabled={working} onClick={turnOff}>
                Turn off
              </Button>
            </div>
          )}
        </div>
        {message && (
          <output className="block">
            <Notice tone={message.failed ? "danger" : "sky"}>{message.text}</Notice>
          </output>
        )}
      </Card>
      {preferencesError ? (
        <Notice>Couldn't load what to send. {preferencesError}</Notice>
      ) : preferences ? (
        <PreferencesForm preferences={preferences} onSave={onSavePreferences} />
      ) : (
        <Skeleton rows={3} />
      )}
    </Section>
  );
}

function PreferencesForm({
  preferences,
  onSave,
}: {
  preferences: NotificationPreferences;
  onSave: (preferences: NotificationPreferences) => Promise<void>;
}) {
  const [form, setForm] = useState(preferences);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const changed = KINDS.some(([k]) => form[k] !== preferences[k]);

  return (
    <form
      aria-label="What to send"
      className="space-y-3 pt-2"
      onSubmit={async (event) => {
        event.preventDefault();
        setSaving(true);
        setError("");
        setSaved(false);
        try {
          await onSave(form);
          setSaved(true);
        } catch (e) {
          setError(e instanceof Error ? e.message : "Something went wrong. Try again.");
        } finally {
          setSaving(false);
        }
      }}
    >
      <ul className={rowsClass}>
        {KINDS.map(([kind, label, help]) => (
          <li key={kind}>
            <label className={`${rowClass} cursor-pointer flex-nowrap`}>
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-semibold">{label}</span>
                <span className="block text-xs text-muted">{help}</span>
              </span>
              <input
                type="checkbox"
                checked={form[kind]}
                onChange={(e) => {
                  setForm({ ...form, [kind]: e.target.checked });
                  setSaved(false);
                }}
                className="size-5 shrink-0 cursor-pointer accent-pine"
              />
            </label>
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">These apply to every device where notifications are on.</p>
      {error && <Notice>{error}</Notice>}
      {saved && <Notice tone="pine">Saved.</Notice>}
      <div className="flex justify-end">
        <Button type="submit" variant="primary" disabled={saving || !changed}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </div>
    </form>
  );
}

/** The section on the API: nothing at all when the server has no push configured. */
export function LiveNotificationSettings({ user }: { user: string }) {
  const queryClient = useQueryClient();
  const config = useQuery({ queryKey: ["push-config"], queryFn: getPushConfig });
  const preferences = useQuery({
    queryKey: ["notification-preferences"],
    queryFn: getPreferences,
    enabled: !!config.data,
  });
  if (!config.data) return null;
  return (
    <NotificationSettings
      user={user}
      publicKey={config.data}
      preferences={preferences.data}
      preferencesError={preferences.error?.message}
      onSavePreferences={async (next) => {
        queryClient.setQueryData(["notification-preferences"], await savePreferences(next));
      }}
    />
  );
}
