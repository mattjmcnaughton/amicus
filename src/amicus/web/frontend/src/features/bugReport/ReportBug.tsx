import { useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button, Field, IconButton, inputClass, Notice, Segmented, Sheet } from "../../kit";
import { ApiError, fileReport } from "../api";
import type { Screen } from "../Shell";
import {
  type ReportContext,
  type ReportKind,
  reportContext,
  startDiagnostics,
} from "./diagnostics";

const KINDS: [ReportKind, string][] = [
  ["bug", "Bug"],
  ["idea", "Idea"],
  ["fix", "Wording"],
];

/**
 * Report bug, for admins: the shell's tools slot shows this button, and Ctrl/⌘ + .
 * opens it on every screen. The report stays in Amicus with allowlisted
 * diagnostics; the note is kept as typed, so the sheet says so.
 */
export function ReportBug({
  screen,
  onFile,
  startOpen = false,
}: {
  screen: Screen;
  onFile: (kind: ReportKind, note: string, context: ReportContext) => Promise<unknown>;
  /** Storybook only. */
  startOpen?: boolean;
}) {
  const [open, setOpen] = useState(startOpen);

  useEffect(() => {
    startDiagnostics();
    const onKey = (event: KeyboardEvent) => {
      if ((event.metaKey || event.ctrlKey) && event.key === ".") {
        event.preventDefault();
        setOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <>
      <IconButton
        icon="bug"
        label="Report a bug"
        title="Report a bug (Ctrl .)"
        onClick={() => setOpen(true)}
      />
      {open && <ReportSheet screen={screen} onFile={onFile} onClose={() => setOpen(false)} />}
    </>
  );
}

function ReportSheet({
  screen,
  onFile,
  onClose,
}: {
  screen: Screen;
  onFile: (kind: ReportKind, note: string, context: ReportContext) => Promise<unknown>;
  onClose: () => void;
}) {
  const [kind, setKind] = useState<ReportKind>("bug");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [saved, setSaved] = useState(false);

  const save = async () => {
    if (!note.trim() || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      await onFile(kind, note.trim(), reportContext(screen));
      setNote("");
      setSaved(true);
    } catch (e) {
      // Keep the note so nothing typed is lost.
      setError(e instanceof ApiError ? e.message : "The report wasn't saved. Try again.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <Sheet
      title="Report a bug"
      busy={busy}
      onClose={onClose}
      footer={
        <Button variant="primary" disabled={busy || !note.trim()} onClick={save}>
          {busy ? "Saving…" : "Save report"}
        </Button>
      }
    >
      {saved && <Notice tone="pine">Report saved. Find it in Settings › Bug reports.</Notice>}
      {error && <Notice>{error}</Notice>}
      <Segmented legend="Kind" value={kind} options={KINDS} onChange={setKind} />
      <Field
        label="What happened?"
        hint="Saved with the screen, app build, window size, browser and recent error codes. No page content or screenshots."
      >
        {(control) => (
          <textarea
            {...control}
            value={note}
            maxLength={2000}
            rows={4}
            className={`${inputClass} py-2`}
            onChange={(e) => {
              setNote(e.target.value);
              setSaved(false);
            }}
            onKeyDown={(e) => {
              if ((e.metaKey || e.ctrlKey) && e.key === "Enter") {
                e.preventDefault();
                save();
              }
            }}
          />
        )}
      </Field>
      <Notice tone="sky">
        Reports stay in Amicus, but your note is kept exactly as typed. Leave out amounts, names and
        providers unless the bug needs them.
      </Notice>
    </Sheet>
  );
}

/** ReportBug on the API; filing refreshes Settings › Bug reports. */
export function LiveReportBug({ screen }: { screen: Screen }) {
  const queryClient = useQueryClient();
  return (
    <ReportBug
      screen={screen}
      onFile={async (kind, note, context) => {
        await fileReport(kind, note, context);
        await queryClient.invalidateQueries({ queryKey: ["bug-reports"] });
      }}
    />
  );
}
