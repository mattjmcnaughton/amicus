import { useState } from "react";
import { Button, Card, Field, Notice, Section, Skeleton, inputClass } from "../../kit";
import { ApiError } from "../api";
import type { CheckinSchedule } from "./api";

// Monday is 0, as the API counts.
const DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"];

/** 0 → "12 AM", 9 → "9 AM", 13 → "1 PM". */
export const hourLabel = (hour: number) => `${hour % 12 || 12} ${hour < 12 ? "AM" : "PM"}`;

const DEFAULT_ZONE = "America/New_York";
const ZONES: [string, string][] = [
  ["America/New_York", "Eastern"],
  ["America/Chicago", "Central"],
  ["America/Denver", "Mountain"],
  ["America/Phoenix", "Arizona"],
  ["America/Los_Angeles", "Pacific"],
  ["America/Anchorage", "Alaska"],
  ["Pacific/Honolulu", "Hawaii"],
];
const zoneLabel = (zone: string) => {
  const name = ZONES.find(([z]) => z === zone)?.[1];
  return name ? `${name} (${zone})` : zone;
};

/**
 * When Amicus asks the weekly check-in. Only the owner changes it; a member sees
 * the values. `schedule` is absent while the session loads.
 */
export function CheckinSettings({
  schedule,
  canEdit,
  onSave,
}: {
  schedule?: CheckinSchedule;
  canEdit: boolean;
  onSave: (schedule: CheckinSchedule) => Promise<void>;
}) {
  return (
    <Section
      title="Weekly check-in"
      note="When Amicus asks whether anyone had a visit. Notifications show counts only, never names or amounts."
    >
      <Card>
        {!schedule ? (
          <Skeleton rows={2} />
        ) : canEdit ? (
          <ScheduleForm schedule={schedule} onSave={onSave} />
        ) : (
          <ReadOnly schedule={schedule} />
        )}
      </Card>
    </Section>
  );
}

function ReadOnly({ schedule }: { schedule: CheckinSchedule }) {
  const rows: [string, string][] = [
    ["Day", DAYS[schedule.weekday] ?? "—"],
    ["Time", hourLabel(schedule.hour)],
    ["Time zone", zoneLabel(schedule.time_zone || DEFAULT_ZONE)],
  ];
  return (
    <div className="space-y-3">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-2 text-sm">
        {rows.map(([term, value]) => (
          <div key={term} className="contents">
            <dt className="text-muted">{term}</dt>
            <dd className="min-w-0 break-words font-semibold">{value}</dd>
          </div>
        ))}
      </dl>
      <p className="text-xs text-muted">Only the owner can change when the check-in is asked.</p>
    </div>
  );
}

function ScheduleForm({
  schedule,
  onSave,
}: {
  schedule: CheckinSchedule;
  onSave: (schedule: CheckinSchedule) => Promise<void>;
}) {
  const [weekday, setWeekday] = useState(schedule.weekday);
  const [hour, setHour] = useState(schedule.hour);
  const [zone, setZone] = useState(schedule.time_zone || DEFAULT_ZONE);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const zones = ZONES.some(([z]) => z === zone)
    ? ZONES
    : [[zone, zone] as [string, string], ...ZONES];
  const changed =
    weekday !== schedule.weekday || hour !== schedule.hour || zone !== schedule.time_zone;

  const save = async () => {
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      await onSave({ weekday, hour, time_zone: zone });
      setSaved(true);
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 422
          ? e.message
          : "Couldn't save the check-in time. Try again.",
      );
    } finally {
      setSaving(false);
    }
  };
  const edit =
    <T,>(set: (v: T) => void) =>
    (v: T) => {
      set(v);
      setSaved(false);
    };

  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Day">
          {(control) => (
            <select
              {...control}
              value={weekday}
              onChange={(e) => edit(setWeekday)(Number(e.target.value))}
              className={inputClass}
            >
              {DAYS.map((d, i) => (
                <option key={d} value={i}>
                  {d}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Time">
          {(control) => (
            <select
              {...control}
              value={hour}
              onChange={(e) => edit(setHour)(Number(e.target.value))}
              className={inputClass}
            >
              {Array.from({ length: 24 }, (_, h) => (
                <option key={hourLabel(h)} value={h}>
                  {hourLabel(h)}
                </option>
              ))}
            </select>
          )}
        </Field>
        <Field label="Time zone">
          {(control) => (
            <select
              {...control}
              value={zone}
              onChange={(e) => edit(setZone)(e.target.value)}
              className={inputClass}
            >
              {zones.map(([z, name]) => (
                <option key={z} value={z}>
                  {name === z ? z : name}
                </option>
              ))}
            </select>
          )}
        </Field>
      </div>
      {error && <Notice>{error}</Notice>}
      {saved && <Notice tone="pine">Saved.</Notice>}
      <div className="flex justify-end">
        <Button variant="primary" disabled={saving || !changed} onClick={save}>
          {saving ? "Saving…" : "Save"}
        </Button>
      </div>
    </div>
  );
}
