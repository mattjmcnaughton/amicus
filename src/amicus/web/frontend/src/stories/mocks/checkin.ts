// Synthetic data only. Every person, week, visit ID and schedule here is invented.
import type { Checkin, CheckinSchedule, CheckinWeek } from "../../features/checkin/api";
import type { NotificationPreferences } from "../../features/checkin/push";

const week = (
  checkin_on: string,
  week_start: string,
  state: CheckinWeek["state"],
  people: CheckinWeek["people"],
): CheckinWeek => ({ checkin_on, week_start, week_end: checkin_on, state, people });

const notAnswered = (name: string) => ({ name, status: "not_answered" as const, visit_ids: [] });
const noVisits = (name: string) => ({ name, status: "no_visits" as const, visit_ids: [] });

/** This week is due: Robin's visit is recorded, Jordan and Casey are not answered. */
export const checkinDue: Checkin = {
  current: week("2026-12-12", "2026-12-06", "due", [
    notAnswered("Jordan"),
    notAnswered("Casey"),
    { name: "Robin", status: "visits_recorded", visit_ids: ["SYN-visit-0412"] },
  ]),
  earlier: [],
};

/** The same week a few days later, still open. */
export const checkinOverdue: Checkin = {
  ...checkinDue,
  current: { ...checkinDue.current, state: "overdue" },
};

/** This week is finished; two earlier weeks were missed and can be answered late. */
export const checkinDone: Checkin = {
  current: week("2026-12-12", "2026-12-06", "done", [
    noVisits("Jordan"),
    { name: "Casey", status: "visits_recorded", visit_ids: ["SYN-visit-0418", "SYN-visit-0419"] },
    { name: "Robin", status: "visits_recorded", visit_ids: ["SYN-visit-0412"] },
  ]),
  earlier: [
    week("2026-11-28", "2026-11-22", "missed", [
      notAnswered("Jordan"),
      noVisits("Casey"),
      notAnswered("Robin"),
    ]),
    week("2026-12-05", "2026-11-29", "missed", [
      notAnswered("Jordan"),
      notAnswered("Casey"),
      noVisits("Robin"),
    ]),
    week("2026-11-21", "2026-11-15", "done", [
      noVisits("Jordan"),
      noVisits("Casey"),
      noVisits("Robin"),
    ]),
  ],
};

/** Saturdays at 9 AM, Eastern. */
export const checkinSchedule: CheckinSchedule = {
  weekday: 5,
  hour: 9,
  time_zone: "America/New_York",
};

/** What to push: the check-in day and deadlines, no reminder. */
export const notificationPreferences: NotificationPreferences = {
  checkin_due: true,
  checkin_reminder: false,
  deadlines: true,
};
