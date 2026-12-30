import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Empty, Notice, Pill, Skeleton, sectionLabel, type Tone } from "../../kit";
import { type BugReport, getReports, type ReportStatus, setReportStatus } from "../api";

const KIND: Record<BugReport["kind"], string> = { bug: "Bug", idea: "Idea", fix: "Wording" };
const SCREEN: Record<string, string> = { chat: "Chat", log: "Log", settings: "Settings" };
const STATUS: [ReportStatus, string, Tone][] = [
  ["open", "Open", "honey"],
  ["done", "Done", "pine"],
  ["wont_do", "Won't do", "stone"],
];

const day = (iso: string) =>
  new Date(iso).toLocaleDateString(undefined, { month: "short", day: "numeric", year: "numeric" });

/** Settings › Bug reports: the admin's own reports, newest first, each with its status. */
export function BugReports({
  reports,
  onStatus,
}: {
  reports: BugReport[];
  onStatus: (id: string, status: ReportStatus) => Promise<unknown>;
}) {
  const [error, setError] = useState<string>();
  return (
    <section aria-labelledby="bug-reports" className="space-y-3">
      <h2 id="bug-reports" className={sectionLabel}>
        Bug reports
      </h2>
      {error && <Notice>{error}</Notice>}
      {reports.length === 0 ? (
        <Empty icon="bug" title="No reports yet">
          Press Ctrl . or the bug button on any screen to note a bug, an idea or a wording fix.
        </Empty>
      ) : (
        <ul className="divide-y divide-line">
          {reports.map((r) => {
            const [, label, tone] = STATUS.find(([s]) => s === r.status) ?? STATUS[0];
            return (
              <li key={r.id} className="space-y-2 py-3">
                <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
                  <Pill tone={tone}>{label}</Pill>
                  <span className="font-semibold text-ink">{KIND[r.kind]}</span>
                  <span>
                    {day(r.created_at)} · {SCREEN[r.context.screen] ?? r.context.screen}
                  </span>
                </div>
                <p className="whitespace-pre-wrap break-words text-sm">{r.note}</p>
                <label className="flex items-center gap-2 text-xs text-muted">
                  Status
                  <select
                    value={r.status}
                    onChange={async (e) => {
                      setError(undefined);
                      try {
                        await onStatus(r.id, e.target.value as ReportStatus);
                      } catch {
                        setError("The status wasn't changed. Try again.");
                      }
                    }}
                    className="min-h-9 rounded-xl border border-edge bg-card px-2 text-sm text-ink focus:border-pine"
                  >
                    {STATUS.map(([s, text]) => (
                      <option key={s} value={s}>
                        {text}
                      </option>
                    ))}
                  </select>
                </label>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}

/** Settings › Bug reports on the API. */
export function LiveBugReports() {
  const queryClient = useQueryClient();
  const reports = useQuery({ queryKey: ["bug-reports"], queryFn: getReports });
  if (reports.isError) return <Notice>Bug reports could not be loaded. Try again.</Notice>;
  if (!reports.data) return <Skeleton rows={2} />;
  return (
    <BugReports
      reports={reports.data}
      onStatus={async (id, status) => {
        await setReportStatus(id, status);
        await queryClient.invalidateQueries({ queryKey: ["bug-reports"] });
      }}
    />
  );
}
