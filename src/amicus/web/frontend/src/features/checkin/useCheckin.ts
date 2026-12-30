import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  type Checkin,
  type CheckinSchedule,
  type CheckinWeek,
  type VisitInput,
  addVisit,
  clearAnswer,
  getCheckin,
  markNoVisits,
  saveCheckinSchedule,
} from "./api";

/** The Entity's check-in and its writes; each write refreshes what it changed. */
export function useCheckin(entityId: string) {
  const queryClient = useQueryClient();
  const queryKey = ["checkin", entityId];
  const query = useQuery({
    queryKey,
    queryFn: () => getCheckin(entityId),
    enabled: !!entityId,
  });
  // A PUT or DELETE answers with the week as it now stands: swap it in.
  const replace = (week: CheckinWeek) =>
    queryClient.setQueryData<Checkin>(queryKey, (old) =>
      old
        ? {
            current: old.current.checkin_on === week.checkin_on ? week : old.current,
            earlier: old.earlier.map((w) => (w.checkin_on === week.checkin_on ? week : w)),
          }
        : old,
    );
  return {
    checkin: query.data,
    loading: query.isPending && !!entityId,
    error: query.error?.message,
    noVisits: async (checkinOn: string, name: string) => {
      replace(await markNoVisits(entityId, checkinOn, name));
    },
    undo: async (checkinOn: string, name: string) => {
      replace(await clearAnswer(entityId, checkinOn, name));
    },
    addVisit: async (visit: VisitInput) => {
      await addVisit(entityId, visit);
      await queryClient.invalidateQueries({ queryKey });
    },
    /** The schedule lives on the session's Entity, so the session is refetched. */
    saveSchedule: async (schedule: CheckinSchedule) => {
      await saveCheckinSchedule(entityId, schedule);
      await queryClient.invalidateQueries({ queryKey: ["session"] });
    },
  };
}
