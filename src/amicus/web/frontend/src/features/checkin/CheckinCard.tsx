import { Button, Card, sectionLabel } from "../../kit";
import type { CheckinWeek } from "./api";

/**
 * The invitation on the Log while this week's check-in is due or overdue;
 * nothing otherwise, or while the check-in is loading (`week` absent).
 */
export function CheckinCard({ week, onOpen }: { week?: CheckinWeek; onOpen: () => void }) {
  if (week?.state !== "due" && week?.state !== "overdue") return null;
  return (
    <Card tone="pine" className="flex flex-wrap items-center gap-x-4 gap-y-3">
      <div className="min-w-0 flex-1 basis-52 space-y-0.5">
        <h2 className={sectionLabel}>Weekly check-in</h2>
        <p className="text-sm text-muted">
          {week.state === "overdue"
            ? "Last week's check-in is still open."
            : "Did anyone have an appointment or visit this week?"}
        </p>
      </div>
      <Button variant="primary" onClick={onOpen}>
        Check in
      </Button>
    </Card>
  );
}
