import { type FormEvent, useState } from "react";
import {
  Button,
  Field,
  Icon,
  Notice,
  Pill,
  Sheet,
  Skeleton,
  type Tone,
  inputClass,
  sectionLabel,
} from "../../kit";
import type { Checkin, CheckinPerson, CheckinWeek, PersonStatus, VisitInput } from "./api";

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

/** "Dec 6–12", or "Nov 29–Dec 5" across a month; read from the string, so no time zone shifts it. */
export function weekRange(start: string, end: string) {
  const [, sm, sd] = start.split("-").map(Number);
  const [, em, ed] = end.split("-").map(Number);
  return `${MONTHS[sm - 1]} ${sd}–${sm === em ? "" : `${MONTHS[em - 1]} `}${ed}`;
}

const STATUS: Record<PersonStatus, Tone> = {
  not_answered: "honey",
  no_visits: "stone",
  visits_recorded: "pine",
};

function statusLabel({ status, visit_ids }: CheckinPerson) {
  if (status === "not_answered") return "Not answered";
  if (status === "no_visits") return "No visits";
  const n = Math.max(visit_ids.length, 1);
  return `${n} ${n === 1 ? "visit" : "visits"} recorded`;
}

interface Props {
  /** Absent while loading. */
  checkin?: Checkin;
  /** Why the check-in could not be loaded. */
  error?: string;
  onNoVisits: (checkinOn: string, name: string) => Promise<void>;
  onUndo: (checkinOn: string, name: string) => Promise<void>;
  onAddVisit: (visit: VisitInput) => Promise<void>;
  onOpenChat: () => void;
  onClose: () => void;
}

/**
 * The weekly check-in: did each person have an appointment or visit this week?
 * A person is answered with "No visits" or by recording a visit.
 */
export function CheckinSheet({
  checkin,
  error,
  onNoVisits,
  onUndo,
  onAddVisit,
  onOpenChat,
  onClose,
}: Props) {
  // Rows are keyed "checkin_on/name", as a name repeats across weeks.
  const [busy, setBusy] = useState<string>();
  const [visitFor, setVisitFor] = useState<string>();
  const [failed, setFailed] = useState("");

  const run = async (key: string, write: () => Promise<void>) => {
    setBusy(key);
    setFailed("");
    try {
      await write();
      return true;
    } catch (e) {
      setFailed(e instanceof Error ? e.message : "Something went wrong. Try again.");
      return false;
    } finally {
      setBusy(undefined);
    }
  };

  const rows = (week: CheckinWeek) => (
    <ul className="divide-y divide-line">
      {week.people.map((p) => {
        const key = `${week.checkin_on}/${p.name}`;
        return (
          <PersonRow
            key={key}
            week={week}
            person={p}
            busy={busy === key}
            disabled={!!busy}
            formOpen={visitFor === key}
            onNoVisits={() => run(key, () => onNoVisits(week.checkin_on, p.name))}
            onUndo={() => run(key, () => onUndo(week.checkin_on, p.name))}
            onOpenForm={() => {
              setFailed("");
              setVisitFor(key);
            }}
            onCancelForm={() => setVisitFor(undefined)}
            onSaveVisit={async (visit) => {
              if (await run(key, () => onAddVisit(visit))) setVisitFor(undefined);
            }}
          />
        );
      })}
    </ul>
  );

  const current = checkin?.current;
  const answered = current?.people.filter((p) => p.status !== "not_answered").length ?? 0;
  const late =
    current?.state === "done"
      ? (checkin?.earlier ?? [])
          .filter((w) => w.state === "missed")
          .sort((a, b) => b.checkin_on.localeCompare(a.checkin_on))
      : [];

  return (
    <Sheet
      title="Weekly check-in"
      busy={!!busy}
      onClose={onClose}
      footer={<Button onClick={onClose}>Close</Button>}
    >
      {current ? (
        <>
          <p className="-mt-1 text-sm text-muted">
            Week of {weekRange(current.week_start, current.week_end)} ·{" "}
            {current.state === "done" ? "Done" : `${answered} of ${current.people.length} answered`}
          </p>
          {failed && <Notice>{failed}</Notice>}
          {rows(current)}
          {late.length > 0 && (
            <details className="rounded-2xl bg-ground group">
              <summary className="flex min-h-11 cursor-pointer rounded-2xl list-none items-center gap-2 px-3 text-sm font-semibold [&::-webkit-details-marker]:hidden">
                <span className="flex-1">Earlier weeks not finished ({late.length})</span>
                <Icon
                  name="down"
                  className="size-4 text-muted transition-transform group-open:rotate-180"
                />
              </summary>
              <div className="space-y-4 px-3 pb-2">
                {late.map((w) => (
                  <section
                    key={w.checkin_on}
                    aria-label={`Week of ${weekRange(w.week_start, w.week_end)}`}
                  >
                    <h3 className="pt-2 text-xs font-semibold text-muted">
                      Week of {weekRange(w.week_start, w.week_end)}
                    </h3>
                    {rows(w)}
                  </section>
                ))}
              </div>
            </details>
          )}
          <div className="flex flex-wrap items-center justify-between gap-x-2 border-t border-line pt-3">
            <p className="text-sm text-muted">Got a bill or EOB? Upload it in Chat.</p>
            <Button variant="ghost" icon="chat" className="max-sm:-ml-2.5" onClick={onOpenChat}>
              Open Chat
            </Button>
          </div>
        </>
      ) : error ? (
        <Notice>{error}</Notice>
      ) : (
        <Skeleton rows={3} />
      )}
    </Sheet>
  );
}

function PersonRow({
  week,
  person,
  busy,
  disabled,
  formOpen,
  onNoVisits,
  onUndo,
  onOpenForm,
  onCancelForm,
  onSaveVisit,
}: {
  week: CheckinWeek;
  person: CheckinPerson;
  busy: boolean;
  disabled: boolean;
  formOpen: boolean;
  onNoVisits: () => void;
  onUndo: () => void;
  onOpenForm: () => void;
  onCancelForm: () => void;
  onSaveVisit: (visit: VisitInput) => Promise<void>;
}) {
  return (
    <li aria-label={person.name} className="space-y-3 py-3">
      <div className="flex min-h-10 flex-wrap items-center gap-x-3 gap-y-2">
        <div className="flex min-w-0 flex-1 items-center gap-2">
          <span className="truncate font-semibold">{person.name}</span>
          <Pill tone={STATUS[person.status]}>{statusLabel(person)}</Pill>
        </div>
        {person.status === "not_answered" && !formOpen && (
          <div className="flex gap-2 max-sm:w-full">
            <Button className="max-sm:flex-1" disabled={disabled} onClick={onNoVisits}>
              {busy ? "Saving…" : "No visits"}
            </Button>
            <Button className="max-sm:flex-1" icon="plus" disabled={disabled} onClick={onOpenForm}>
              Had a visit
            </Button>
          </div>
        )}
        {person.status === "no_visits" && (
          <Button variant="ghost" disabled={disabled} onClick={onUndo}>
            {busy ? "Undoing…" : "Undo"}
          </Button>
        )}
      </div>
      {formOpen && (
        <VisitForm
          week={week}
          patient={person.name}
          busy={busy}
          onSave={onSaveVisit}
          onCancel={onCancelForm}
        />
      )}
    </li>
  );
}

/** A visit for one person in one week: when, who (fixed) and what it was. */
function VisitForm({
  week,
  patient,
  busy,
  onSave,
  onCancel,
}: {
  week: CheckinWeek;
  patient: string;
  busy: boolean;
  onSave: (visit: VisitInput) => Promise<void>;
  onCancel: () => void;
}) {
  const { week_start: start, week_end: end } = week;
  const clamp = (d: string) => (d < start ? start : d > end ? end : d);
  const [date, setDate] = useState(clamp(week.checkin_on));
  const [summary, setSummary] = useState("");
  const [tried, setTried] = useState(false);
  const dateError = !date
    ? "Enter the date of service."
    : date < start || date > end
      ? `Pick a day in the week of ${weekRange(start, end)}.`
      : undefined;
  const summaryError = summary.trim() ? undefined : "Say what the visit was.";

  const submit = (event: FormEvent) => {
    event.preventDefault();
    setTried(true);
    if (dateError || summaryError) return;
    onSave({ date, patient, summary: summary.trim() });
  };

  return (
    <form
      noValidate
      onSubmit={submit}
      aria-label={`Visit for ${patient}`}
      className="space-y-4 rounded-2xl bg-ground p-3"
    >
      <h3 className={sectionLabel}>Record a visit</h3>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Date of service" error={tried ? dateError : undefined}>
          {(control) => (
            <input
              {...control}
              type="date"
              min={start}
              max={end}
              value={date}
              onChange={(e) => setDate(e.target.value)}
              className={inputClass}
            />
          )}
        </Field>
        <Field label="Patient">
          {(control) => (
            <input
              {...control}
              readOnly
              value={patient}
              className={`${inputClass} border-line bg-ground-deep text-muted`}
            />
          )}
        </Field>
      </div>
      <Field label="Summary" error={tried ? summaryError : undefined}>
        {(control) => (
          <input
            {...control}
            value={summary}
            onChange={(e) => setSummary(e.target.value)}
            placeholder="Office visit at the pediatrician"
            className={inputClass}
          />
        )}
      </Field>
      <div className="flex justify-end gap-2">
        <Button variant="ghost" disabled={busy} onClick={onCancel}>
          Cancel
        </Button>
        <Button type="submit" variant="primary" disabled={busy}>
          {busy ? "Saving…" : "Save visit"}
        </Button>
      </div>
    </form>
  );
}
