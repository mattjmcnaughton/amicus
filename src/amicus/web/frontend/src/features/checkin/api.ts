// The weekly check-in API. Writes go through the shared `call`, which sends the
// CSRF token and turns a refusal into an ApiError carrying the server's message.
import { call } from "../api";

export type CheckinState = "upcoming" | "due" | "overdue" | "missed" | "done";
export type PersonStatus = "not_answered" | "no_visits" | "visits_recorded";

export interface CheckinPerson {
  name: string;
  status: PersonStatus;
  visit_ids: string[];
}

/** One week's check-in. Dates are "YYYY-MM-DD". */
export interface CheckinWeek {
  checkin_on: string;
  week_start: string;
  week_end: string;
  state: CheckinState;
  people: CheckinPerson[];
}

export interface Checkin {
  current: CheckinWeek;
  earlier: CheckinWeek[];
}

/** When the check-in is asked: weekday 0 is Monday, hour 0–23 in `time_zone`. */
export interface CheckinSchedule {
  weekday: number;
  hour: number;
  time_zone: string;
}

export interface VisitInput {
  date: string;
  patient: string;
  summary: string;
}

const base = (entityId: string) => `/api/entities/${entityId}`;
const person = (entityId: string, checkinOn: string, name: string) =>
  `${base(entityId)}/checkin/${checkinOn}/people/${encodeURIComponent(name)}`;

export const getCheckin = (entityId: string) => call<Checkin>(`${base(entityId)}/checkin`);

/** Answers "No visits" for one person that week. */
export const markNoVisits = (entityId: string, checkinOn: string, name: string) =>
  call<CheckinWeek>(person(entityId, checkinOn, name), { method: "PUT" });

/** Clears a person's answer, back to not answered. */
export const clearAnswer = (entityId: string, checkinOn: string, name: string) =>
  call<CheckinWeek>(person(entityId, checkinOn, name), { method: "DELETE" });

export const addVisit = (entityId: string, visit: VisitInput) =>
  call<unknown>(`${base(entityId)}/visits`, { method: "POST", body: JSON.stringify(visit) });

/** Owner only: 403 for a member, 422 with a message for a bad value. */
export const saveCheckinSchedule = (entityId: string, schedule: CheckinSchedule) =>
  call<CheckinSchedule>(`${base(entityId)}/checkin-schedule`, {
    method: "PUT",
    body: JSON.stringify(schedule),
  });
