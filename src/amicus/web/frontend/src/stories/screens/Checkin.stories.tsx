import type { Meta, StoryObj } from "@storybook/react-vite";
import { useState } from "react";
import { userEvent, within } from "storybook/test";
import { Kit } from "../../kit";
import { localActions } from "../../features/actions";
import { ApiError } from "../../features/api";
import type { Checkin, CheckinWeek, PersonStatus } from "../../features/checkin/api";
import { CheckinCard } from "../../features/checkin/CheckinCard";
import { CheckinSettings } from "../../features/checkin/CheckinSettings";
import { CheckinSheet } from "../../features/checkin/CheckinSheet";
import { NotificationSettings } from "../../features/checkin/NotificationSettings";
import { type PushApi, type PushPlatform, storeDevice } from "../../features/checkin/push";
import { Settings as SettingsScreen } from "../../features/settings/Settings";
import { Log } from "../../features/log/Log";
import { AppShell, Legacy } from "../../features/Shell";
import {
  checkinDone,
  checkinDue,
  checkinOverdue,
  checkinSchedule,
  notificationPreferences,
} from "../mocks/checkin";
import { entities, expenses, members, people } from "../mocks/fixtures";

// The weekly check-in, on synthetic data. Writes change only this story's state.

interface Args {
  checkin?: Checkin;
}

const meta = {
  title: "Screens/Check-in",
  decorators: [
    (Story, { parameters }) =>
      parameters.bare ? (
        <Story />
      ) : (
        <Kit theme="light" className="min-h-screen p-4 md:p-8">
          <div className="mx-auto max-w-2xl space-y-6">
            <Story />
          </div>
        </Kit>
      ),
  ],
} satisfies Meta<Args>;
export default meta;
type Story = StoryObj<Args>;

const pause = () => new Promise<void>((resolve) => setTimeout(resolve, 400));

/** The sheet with in-memory answers, so No visits, Undo and Save visit all work. */
function StatefulSheet({ initial }: { initial?: Checkin }) {
  const [checkin, setCheckin] = useState(initial);
  const [open, setOpen] = useState(true);
  const update = (checkinOn: string, name: string, status: PersonStatus, visit?: string) =>
    setCheckin((old) => {
      if (!old) return old;
      const week = (w: CheckinWeek): CheckinWeek =>
        w.checkin_on !== checkinOn
          ? w
          : {
              ...w,
              people: w.people.map((p) =>
                p.name === name
                  ? { ...p, status, visit_ids: visit ? [...p.visit_ids, visit] : p.visit_ids }
                  : p,
              ),
            };
      return { current: week(old.current), earlier: old.earlier.map(week) };
    });
  if (!open)
    return (
      <button type="button" className="underline" onClick={() => setOpen(true)}>
        Open the check-in again
      </button>
    );
  return (
    <CheckinSheet
      checkin={checkin}
      onNoVisits={async (on, name) => {
        await pause();
        update(on, name, "no_visits");
      }}
      onUndo={async (on, name) => {
        await pause();
        update(on, name, "not_answered");
      }}
      onAddVisit={async (visit) => {
        await pause();
        const week = [checkin?.current, ...(checkin?.earlier ?? [])].find(
          (w) => w && visit.date >= w.week_start && visit.date <= w.week_end,
        );
        if (week) update(week.checkin_on, visit.patient, "visits_recorded", "SYN-visit-new");
      }}
      onOpenChat={() => setOpen(false)}
      onClose={() => setOpen(false)}
    />
  );
}

/** Robin's visit is recorded; Jordan and Casey still need an answer. */
export const SheetDue: Story = { render: () => <StatefulSheet initial={checkinDue} /> };

/** "Had a visit" opens the visit form inline, dated within the week. */
export const SheetVisitForm: Story = {
  render: () => <StatefulSheet initial={checkinDue} />,
  play: async ({ canvasElement }) => {
    const row = await within(canvasElement).findByRole("listitem", { name: "Jordan" });
    await userEvent.click(within(row).getByRole("button", { name: "Had a visit" }));
    await userEvent.type(
      within(row).getByLabelText("Summary"),
      "Office visit at Example Parkway Pediatrics",
    );
  },
};

/** Everyone answered; two earlier weeks were missed and wait, collapsed. */
export const SheetDone: Story = { render: () => <StatefulSheet initial={checkinDone} /> };

/** The missed weeks opened, to be answered late. */
export const SheetDoneEarlierOpen: Story = {
  render: () => <StatefulSheet initial={checkinDone} />,
  play: async ({ canvasElement }) => {
    await userEvent.click(await within(canvasElement).findByText(/Earlier weeks not finished/));
  },
};

export const SheetLoading: Story = { render: () => <StatefulSheet /> };

export const CardDue: Story = {
  render: () => <CheckinCard week={checkinDue.current} onOpen={() => {}} />,
};
export const CardOverdue: Story = {
  render: () => <CheckinCard week={checkinOverdue.current} onOpen={() => {}} />,
};

function Settings({ canEdit, reject }: { canEdit: boolean; reject?: boolean }) {
  const [schedule, setSchedule] = useState(checkinSchedule);
  return (
    <CheckinSettings
      schedule={schedule}
      canEdit={canEdit}
      onSave={async (next) => {
        await pause();
        if (reject) throw new ApiError(422, "Choose a day, hour and time zone Amicus supports.");
        setSchedule(next);
      }}
    />
  );
}

export const SettingsOwner: Story = { render: () => <Settings canEdit /> };
/** A member sees when the check-in is asked but can't change it. */
export const SettingsMember: Story = { render: () => <Settings canEdit={false} /> };
/** The server refuses a value: its message is shown. */
export const SettingsRejected: Story = {
  render: () => <Settings canEdit reject />,
  play: async ({ canvasElement }) => {
    const canvas = within(canvasElement);
    await userEvent.selectOptions(canvas.getByLabelText("Day"), "Sunday");
    await userEvent.click(canvas.getByRole("button", { name: "Save" }));
  },
};

/** The card on the Log, as LiveApp places it; Check in opens the sheet over the Log. */
function OnTheLog({ open: startOpen = false }: { open?: boolean }) {
  const [open, setOpen] = useState(startOpen);
  const [rows, setRows] = useState(expenses);
  return (
    <AppShell
      notice="Mockup · every name, provider and amount is invented"
      entities={entities.map((name) => ({ id: name, name }))}
      entity={entities[0]}
      onEntity={() => {}}
      screen="log"
      onScreen={() => {}}
      email={members[0].email}
      chat={() => null}
    >
      <div className="mx-auto max-w-[77.5rem] px-3 pt-3 empty:hidden md:px-5 md:pt-5">
        <CheckinCard week={checkinDue.current} onOpen={() => setOpen(true)} />
      </div>
      {open && (
        <CheckinSheet
          checkin={checkinDue}
          onNoVisits={pause}
          onUndo={pause}
          onAddVisit={pause}
          onOpenChat={() => setOpen(false)}
          onClose={() => setOpen(false)}
        />
      )}
      <Legacy>
        <Log expenses={rows} people={people} actions={localActions(setRows)} />
      </Legacy>
    </AppShell>
  );
}

export const LogWithCard: Story = { parameters: { bare: true }, render: () => <OnTheLog /> };
export const LogWithSheetOpen: Story = {
  parameters: { bare: true },
  render: () => <OnTheLog open />,
};

// --- Notifications: a pretend browser and server, so each device state renders.

function fakePlatform(
  permission: NotificationPermission,
  options: { supported?: boolean; needsHomeScreen?: boolean } = {},
): PushPlatform {
  let current = permission;
  return {
    supported: () => options.supported ?? true,
    needsHomeScreen: () => options.needsHomeScreen ?? false,
    permission: () => current,
    requestPermission: async () => {
      current = "granted";
      return current;
    },
    subscribe: async () => ({ endpoint: "https://push.example.test/SYN-endpoint" }),
    getSubscription: async () => null,
    unsubscribe: async () => {},
  };
}
const fakeServer: PushApi = {
  register: async () => "SYN-device-1",
  remove: async () => {},
  test: async () => "delivered",
};

/** Each story is its own User, so the remembered Device of one never leaks into another. */
function Notifications({
  user,
  platform,
  on = false,
}: { user: string; platform: PushPlatform; on?: boolean }) {
  storeDevice(user, on ? "SYN-device-1" : null);
  return (
    <NotificationSettings
      user={user}
      publicKey="SYN-public-key"
      preferences={notificationPreferences}
      onSavePreferences={pause}
      platform={platform}
      api={fakeServer}
    />
  );
}

export const NotificationsOff: Story = {
  render: () => <Notifications user="off@example.test" platform={fakePlatform("default")} />,
};
export const NotificationsOn: Story = {
  render: () => <Notifications user="on@example.test" platform={fakePlatform("granted")} on />,
};
export const NotificationsBlocked: Story = {
  render: () => <Notifications user="blocked@example.test" platform={fakePlatform("denied")} />,
};
/** An iPhone Safari tab: push needs Amicus opened from the Home Screen. */
export const NotificationsIphoneNotInstalled: Story = {
  render: () => (
    <Notifications
      user="iphone@example.test"
      platform={fakePlatform("default", { supported: false, needsHomeScreen: true })}
    />
  ),
};
export const NotificationsUnsupported: Story = {
  render: () => (
    <Notifications
      user="unsupported@example.test"
      platform={fakePlatform("default", { supported: false })}
    />
  ),
};

/** The Settings screen with both sections in its extra slot, as LiveApp passes them. */
function SettingsWithCheckin() {
  return (
    <AppShell
      notice="Mockup · every name, provider and amount is invented"
      entities={entities.map((name) => ({ id: name, name }))}
      entity={entities[0]}
      onEntity={() => {}}
      screen="settings"
      onScreen={() => {}}
      email={members[0].email}
      chat={() => null}
    >
      <SettingsScreen
        entity={entities[0]}
        members={members}
        people={people}
        actions={localActions(() => {})}
        me={members[0].email}
        extra={
          <>
            <Settings canEdit />
            <Notifications user="settings@example.test" platform={fakePlatform("granted")} on />
          </>
        }
      />
    </AppShell>
  );
}

export const SettingsScreenWithCheckin: Story = {
  parameters: { bare: true },
  render: () => <SettingsWithCheckin />,
};
