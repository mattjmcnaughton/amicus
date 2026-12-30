import { Button, Card } from "../../kit";
import type { CheckinWeek } from "./api";

/**
 * The invitation on the Log while this week's check-in is due or overdue;
 * nothing otherwise, or while the check-in is loading (`week` absent).
 */
export function CheckinCard({ week, onOpen }: { week?: CheckinWeek; onOpen: () => void }) {
  if (week?.state !== "due" && week?.state !== "overdue") return null;
  return (
    <Card tone="pine" className="flex h-full items-center gap-3 py-2.5 pr-2.5">
      <div className="min-w-0 flex-1">
        <h2 className="font-semibold">Weekly check-in</h2>
        <p className="text-sm text-muted">
          {week.state === "overdue"
            ? "Last week's check-in is still open."
            : "Did anyone have an appointment or visit this week?"}
        </p>
      </div>
      <Button variant="primary" className="shrink-0" onClick={onOpen}>
        Check in
      </Button>
    </Card>
  );
}
